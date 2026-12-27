# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Visits to check whether a violation was put right, and the dates open cases wait for."""
from __future__ import annotations


from fastapi import HTTPException

from ...ask_first import ask_to_delete
from ...audit import record_audit
from ...auth.roles import has_permission
from ...civic_time import city_today
from ...dates import in_words, date_text, parse_date
from ...db import pool
from ...field_errors import field_error
from ...rows import Conn, require_row
from . import queries
from .case_status import CLOSED, status_changes
from .case_view import load_staff_case
from .casework import tell_of_status
from .models import ReinspectionIn
from .schema import VALID_REINSPECTION_OUTCOMES
from ...words import in_sentence


def waiting_cases(limit: int, offset: int) -> list[dict]:
    """Open enforcement cases with a scheduled reinspection date or NOV compliance deadline."""
    with pool.connection() as conn:
        rows = queries.cases_with_a_date(conn, limit, offset)
        today = city_today(conn).isoformat()
    return [
        {
            "id": r["id"],
            "complaint_number": r["complaint_number"],
            "subject_property_address": r["subject_property_address"],
            "ordinance_section": r["ordinance_section"],
            "enforcement_stage": r["enforcement_stage"] or "intake",
            "reinspection_date": r["reinspection_date"] or "",
            "nov_compliance_deadline": r["nov_compliance_deadline"] or "",
            "assigned_to": r["assigned_to"] or "",
            "status": r["status"],
            "is_overdue": any(due and due < today for due in (r["reinspection_date"], r["nov_compliance_deadline"])),
        }
        for r in rows
    ]


def _check_extension(new_deadline: str, today: str, nov_deadline: str, reinspection_date: str) -> str:
    """Validate and normalize the new date for a "Deadline Extended" entry."""
    parsed = parse_date(new_deadline, "Enter the new deadline (YYYY-MM-DD) to extend it").isoformat()
    current = nov_deadline or reinspection_date
    if not current:
        raise HTTPException(status_code=400, detail="This case has no deadline or reinspection date to extend")
    if parsed < today or parsed <= current:
        raise HTTPException(status_code=400, detail=f"The new deadline must be after the current one ({in_words(current)})")
    return parsed


def _check_visited(typed: str, today: str) -> str:
    """The day of a visit that was made. Without one, it was today."""
    visited = date_text(typed, "Enter the date of the visit", field="inspect_date") or today
    if visited > today:
        raise field_error("The result of a visit cannot be dated in the future", "inspect_date")
    return visited


def _move_case_on(conn: Conn, complaint_id: int, outcome: str, visit_date: str, *, resolve: bool) -> None:
    if outcome == "scheduled":
        queries.schedule_visit(conn, complaint_id, visit_date)
    elif outcome == "extended":
        queries.extend_dates(conn, complaint_id, visit_date)
    elif outcome == "in_compliance" and resolve:
        prev = require_row(queries.lock_before_change(conn, complaint_id))
        # A resolution already written is kept; without one, this is what the public log says.
        how = prev["final_resolution"] or f"Found in compliance at the reinspection on {in_words(visit_date)}."
        queries.update_case(conn, complaint_id, {**status_changes(prev, "resolved"), "final_resolution": how})
    elif outcome == "non_compliant":
        queries.return_to_reinspection(conn, complaint_id)


def add_visit(complaint_id: int, body: ReinspectionIn, user: dict) -> dict:
    """Record a visit, or a later deadline, and move the case on."""
    outcome = body.outcome.strip().lower()
    if outcome not in VALID_REINSPECTION_OUTCOMES:
        raise HTTPException(status_code=400, detail="Invalid reinspection outcome")
    visit_date = body.inspect_date.strip()
    with pool.connection() as conn, conn.transaction():
        today = city_today(conn).isoformat()
        dates = queries.lock_dates(conn, complaint_id)
        if not dates:
            raise HTTPException(status_code=404, detail="Complaint not found")
        closed = dates["status"] in CLOSED
        if closed and outcome in ("scheduled", "extended"):
            raise HTTPException(status_code=409, detail="This case is closed. Reopen it to plan a visit or move its deadline.")
        if outcome == "extended":
            visit_date = _check_extension(visit_date, today, dates["nov_compliance_deadline"], dates["reinspection_date"])
        elif outcome != "scheduled":
            visit_date = _check_visited(visit_date, today)
        visit_date = visit_date or today
        queries.insert_reinspection(
            conn, complaint_id, inspect_date=visit_date, inspector=body.inspector.strip() or user["username"],
            outcome=outcome, notes=body.notes.strip(),
        )
        # The result of a visit is kept with a closed case, which stays as it ended.
        if not closed:
            _move_case_on(conn, complaint_id, outcome, visit_date, resolve=body.resolve_if_compliant)
        queries.add_activity(
            conn, complaint_id, "reinspection", user["username"], f"Reinspection ({in_words(visit_date)}): {in_sentence('reinspection_outcome', outcome)}"
        )
        record_audit(
            user["username"],
            "complaints.reinspection_added",
            "complaints",
            str(complaint_id),
            f"Added reinspection ({in_sentence('reinspection_outcome', outcome)}) on {in_words(visit_date)}",
            conn=conn,
        )
        row = queries.case_row(conn, complaint_id)
        told = tell_of_status(conn, row) if row and row["status"] != dates["status"] else ""
        case = load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"), row=row)
        return {**case, "told": told}


def delete_visit(complaint_id: int, reinspection_id: int, user: dict) -> dict:
    with pool.connection() as conn:
        inspect_date = queries.delete_reinspection(conn, complaint_id, reinspection_id)
        if inspect_date is not None:
            ask_to_delete(f"the reinspection on {in_words(inspect_date)}")
            record_audit(
                user["username"],
                "complaints.reinspection_deleted",
                "complaint_reinspections",
                reinspection_id,
                f"Deleted reinspection #{reinspection_id} from complaint #{complaint_id}",
                conn=conn,
            )
        return load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"))
