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

"""Changing and deleting a case."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ... import mail
from ...audit import record_audit
from ...auth.roles import has_permission
from ...db import pool
from ...field_errors import field_error
from ...money import read_cents
from ...offers import FineBilling
from ...registry import find_offer
from ...rows import Conn, Row
from ...storage import remove_storage_objects
from . import queries
from .case_view import load_staff_case
from .city_code import section_exists
from .messages import complaint_link
from .models import ComplaintPatchIn
from .schema import VALID_ENFORCEMENT_STAGES, VALID_STATUSES
from .status_emails import complaint_news

_MAX_FINE_CENTS = 100_000_000
_TEXTS = (
    "assigned_to",
    "assisting_agency",
    "investigation_report",
    "internal_notes",
    "ordinance_section",
    "subject_property_address",
    "subject_person_name",
    "council_meeting_date",
    "final_resolution",
    "reinspection_date",
)

Changes = list[tuple[str, Any]]


def _fine_cents(text: str) -> int | None:
    """The cents of a fine typed as "50" or "$1,250.00"; None when the box is empty."""
    try:
        cents = read_cents(text)
    except ValueError:
        cents = -1
    if cents is not None and not 0 <= cents <= _MAX_FINE_CENTS:
        raise field_error("Enter an amount such as $150.00, up to $1,000,000", "citation_amount")
    return cents


def _status_changes(typed: str | None) -> Changes:
    if typed is None:
        return []
    status = typed.strip()
    if status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    changes: Changes = [("status", status)]
    if status in ("resolved", "dismissed"):
        changes.append(("resolved_at", queries.now_unless_set("resolved_at")))
    return changes


def _section_changes(section_id: int | None) -> Changes:
    """Link the case to a section of the City Code, or to none when the ID is 0."""
    if section_id is None:
        return []
    if section_id <= 0:
        return [("code_section_id", None)]
    with pool.connection() as conn:
        if not section_exists(conn, section_id):
            raise HTTPException(status_code=400, detail="Code section not found")
    return [("code_section_id", section_id)]


def _stage_changes(typed: str | None) -> Changes:
    if typed is None:
        return []
    stage = typed.strip().lower()
    if stage not in VALID_ENFORCEMENT_STAGES:
        raise HTTPException(status_code=400, detail="Invalid enforcement stage")
    changes: Changes = [("enforcement_stage", stage)]
    if stage == "citation":
        changes.append(("citation_issued_at", queries.now_unless_set("citation_issued_at")))
    return changes


def _stage_after(status: str, stage: str) -> str:
    """The enforcement stage that goes with a new status: the two never say different things."""
    if status in ("resolved", "dismissed"):
        return "closed"
    if status == "notice_of_violation" and stage in ("intake", "courtesy_warning", "closed"):
        return "formal_nov"
    return "intake" if stage == "closed" else stage


def _fine_changes(typed: str | None) -> tuple[Changes, int | None]:
    """The changes, and the fine to bill."""
    if typed is None:
        return [], None
    fine = _fine_cents(typed)
    changes: Changes = [("citation_amount_cents", fine)]
    if fine is not None:
        changes.append(("citation_issued_at", queries.now_unless_set("citation_issued_at")))
    return changes, fine


def _hearing_changes(body: ComplaintPatchIn) -> Changes:
    if not body.hearing_requested:
        return []
    changes: Changes = [("hearing_requested_at", queries.now_unless_set("hearing_requested_at"))]
    if body.status is None:
        changes.append(("status", "hearing_requested"))
    return changes


def reopening_changes(prev: Row, status: str) -> Changes:
    """What to clear when a closed case is opened again: how it ended is no longer true, and the public log shows it.

    The history keeps the old resolution; see ``reopening_note``.
    """
    if prev["status"] not in ("resolved", "dismissed") or status in ("resolved", "dismissed"):
        return []
    return [("final_resolution", ""), ("resolved_at", None)]


def reopening_note(prev: Row) -> str:
    """For the public history, which showed the resolution while the case was closed."""
    was = (prev["final_resolution"] or "").strip()
    return f"Case reopened. It was {prev['status']} before" + (f": {was}" if was else "")


def _observed_changes(typed: str | None, prev: Row) -> Changes:
    """What the city observed, for a notice issued without it. A notice that says it already may have been delivered."""
    observed = (typed or "").strip()
    if not observed or observed == prev["nov_observed_violation"]:
        return []
    if not prev["nov_issued_at"] or prev["nov_observed_violation"]:
        raise field_error("Issue a new notice to change what it says", "nov_observed_violation", status_code=409)
    return [("nov_observed_violation", observed)]


def _check_explained(row: Row, prev: Row) -> None:
    """A case is not closed, nor its explanation removed, without saying how it ended: the public log shows both."""
    if row["status"] not in ("resolved", "dismissed") or (row["final_resolution"] or "").strip():
        return
    if row["status"] != prev["status"] or (prev["final_resolution"] or "").strip():
        raise field_error(
            f"Say in Final Resolution how the case ended before marking it {row['status']}", "final_resolution"
        )


def _bill_fine(conn: Conn, row: Row, fine_cents: int, actor: str) -> None:
    """Bill the fine, even while citations are off. In an app without them, the case still keeps the fine.

    A failure here fails the whole save: a fine that was saved without its bill would never be billed.
    """
    fines = find_offer(FineBilling, even_if_off=True)
    if not fines:
        return
    fines.bill(
        conn,
        complaint_number=row["complaint_number"],
        property_address=row["subject_property_address"] or "",
        ordinance_section=row["ordinance_section"] or "",
        fine_cents=fine_cents,
        violator_name=row["subject_person_name"] or "",
        due_date=row["nov_compliance_deadline"] or "",
        actor_username=actor,
    )


def _what_changed(prev: Row, row: Row, *, status_changed: bool, hearing_requested: bool) -> str:
    """What the history says of the edit; empty when nothing the public should hear of changed."""
    parts = []
    if status_changed:
        parts.append(f"Status set to {row['status']}")
    if row["final_resolution"] and row["final_resolution"] != prev["final_resolution"]:
        parts.append("Final resolution updated")
    if row["investigation_report"] != prev["investigation_report"]:
        parts.append("Investigation report updated")
    if hearing_requested:
        parts.append("Public hearing requested")
    return "; ".join(parts)


def tell_of_status(conn: Conn, row: Row) -> None:
    """Email the person who complained, if they gave an address, what the case's status is now."""
    if not row["complainant_email"]:
        return
    headline, text = complaint_news(row["status"], row["complaint_number"], row["final_resolution"] or "")
    mail.send_direct_email(
        [row["complainant_email"]],
        f"[DocketHall] Code Complaint {row['complaint_number']}: {headline}",
        text,
        link_path=complaint_link(row),
        conn=conn,
    )


def edit_complaint(
    complaint_id: int,
    body: ComplaintPatchIn,
    user: dict) -> dict:
    """Change a case, keep its history and citation bill in step, and tell the complainant of a new status."""
    changes = _status_changes(body.status)
    changes += [(field, getattr(body, field).strip()) for field in _TEXTS if getattr(body, field) is not None]
    changes += _section_changes(body.code_section_id)
    changes += _stage_changes(body.enforcement_stage)
    fine_changes, fine = _fine_changes(body.citation_amount)
    changes += fine_changes + _hearing_changes(body)

    with pool.connection() as conn, conn.transaction():
        prev = queries.lock_before_change(conn, complaint_id)
        if not prev:
            raise HTTPException(status_code=404, detail="Complaint not found")
        changes += _observed_changes(body.nov_observed_violation, prev)
        reopened = reopening_changes(prev, dict(changes).get("status", prev["status"]))
        # The form sends the old resolution back with the rest. New words typed with the change are kept.
        typed = (body.final_resolution or "").strip()
        if typed != (prev["final_resolution"] or "").strip():
            changes = reopened + changes
        else:
            changes += reopened
        # The stage and the fine both set when the citation was issued, and SQL takes a column only once.
        row = queries.update_case(conn, complaint_id, list(dict(changes).items()))
        _check_explained(row, prev)  # refusing here undoes the change just made
        # A new status moves the stage with it, unless the stage was changed by hand in the same save.
        if row["status"] != prev["status"] and row["enforcement_stage"] == prev["enforcement_stage"]:
            stage = _stage_after(row["status"], row["enforcement_stage"])
            if stage != row["enforcement_stage"]:
                row = queries.update_case(conn, complaint_id, [("enforcement_stage", stage)])
        # Re-saving the same fine must not reset a bill that has since gained a late fee.
        if fine_changes and (fine or 0) != (prev["citation_amount_cents"] or 0):
            _bill_fine(conn, row, fine or 0, user["username"])
        status_changed = row["status"] != prev["status"]  # asking for a hearing changes it too
        note = _what_changed(prev, row, status_changed=status_changed, hearing_requested=bool(body.hearing_requested))
        if reopened:
            queries.add_activity(conn, complaint_id, "updated", user["username"], reopening_note(prev))
        if note:
            queries.add_activity(conn, complaint_id, "updated", user["username"], note)
        record_audit(
            user["username"],
            "complaint.updated",
            "complaints",
            str(complaint_id),
            f"Updated complaint {row['complaint_number']}" + (f": {note}" if note else ""),
            conn=conn,
        )
        result = load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"), row=row)
        if status_changed:
            tell_of_status(conn, row)
    return result


def delete_case(complaint_id: int, user: dict) -> str:
    """Delete the case with its files, and return its number."""
    with pool.connection() as conn, conn.transaction():
        number = queries.lock_case_number(conn, complaint_id)
        if number is None:
            raise HTTPException(status_code=404, detail="Complaint not found")
        files = queries.lock_files(conn, complaint_id)
        if any(f["is_confidential"] or f["pending_review"] for f in files) and not has_permission(user, "complaints.view_private"):
            raise HTTPException(
                status_code=403,
                detail="This complaint has confidential attachments, or some nobody has reviewed. Ask someone who may view confidential complainant data to delete it.",
            )
        queries.delete_case(conn, complaint_id)
    remove_storage_objects([f["object_key"] for f in files])
    return number
