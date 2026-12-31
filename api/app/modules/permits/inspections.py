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

"""Permit inspections and the inspection queue."""
import json
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from psycopg import sql

from ...env import settings as env_settings
from ...saving.ask_first import ask_first, ask_to_delete
from ...audit import record_audit
from ...values.civic_time import city_today, is_business_day
from ...values.dates import add_months, day_text, in_words, long_date, parse_optional_date
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...messages.mail import send_direct_email
from ...registry import is_feature_enabled
from ...db.rows import Conn, Row
from .activity import log_activity
from ...messages.told import was_told, who_is_told
from . import queries
from .notices import notify_permit_staff
from .whose_permit import resolve_applicant_email
from .holder_rules import why_not_cancel
from .loading import check_permit_access, get_permit_or_404
from .workflow import maybe_trigger_as_built_pending
from .inspection_checklists import clean_checklist, default_checklist_for
from .models import InspectionIn, InspectionPatch
from .schema import INSPECTION_RESULTS
from .visit_rules import (
    APPLICANT_NOTE, STATES_TO_COME, ask_about_open_items, inspector_words, open_items, require_issued_for_pass,
    require_reason, state_words, visit_state,
)
from ...answers.paging import PAGE_SIZE, Limit, Offset, cut_page
from ...saving.two_editors import ask_before_overwriting
from .links import own_permit_link
from ...text.words import in_sentence, words_for
from .staff_answers import PermitDetailOut, PermitInspectionOut

router = APIRouter()


# ------------------------------------------------------------------ inspections
def require_inspections_enabled() -> None:
    if not is_feature_enabled("permits", "inspections"):
        raise HTTPException(status_code=403, detail="Permit inspections are disabled in Modules -> City Permitting.")


@router.get("/inspections/queue", response_model=list[PermitInspectionOut], response_model_exclude_unset=True)
def list_inspection_queue(
    response: Response,
    result: Annotated[str, Query(max_length=64)] = "scheduled",
    inspector: Annotated[str, Query(max_length=200)] = "",
    _: dict = Depends(require_permission("permits.manage")),
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
):
    if not (is_feature_enabled("permits", "inspections") or is_feature_enabled("permits", "field_inspector")):
        raise HTTPException(status_code=403, detail="Permit inspections are disabled in Modules -> City Permitting.")
    res_filter = result.strip().lower()
    with pool.connection() as conn:
        rows = queries.inspection_queue(conn, res_filter, inspector.strip(), limit=limit + 1, offset=offset)
        rows = cut_page(response, rows, limit, offset)
    return [
        {
            "id": r["id"],
            "permit_id": r["permit_id"],
            "permit_number": r["permit_number"],
            "property_address": r["property_address"],
            "permit_type_name": r["permit_type_name"],
            "inspection_type": r["inspection_type"],
            "scheduled_date": day_text(r["scheduled_date"]),
            "requested_window": r["requested_window"] or "",
            "inspector": r["inspector"],
            "result": r["result"],
            "state": visit_state(r),
            "state_words": state_words(r),
            "notes": r["notes"],
            "checklist": r["checklist"] if isinstance(r["checklist"], list) else [],
            "signature_data": r["signature_data"] or "",
            "signed_by": r["signed_by"] or "",
            "completed_at": r["completed_at"].isoformat() if r["completed_at"] else None,
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


_MAX_INSPECTIONS_PER_PERMIT = env_settings.max_inspections_per_permit


def _withdraw_certificate_override(conn: Conn, permit_id: int) -> None:
    """A certificate issued without passing does not cover a later bad result: staff decide again."""
    conn.execute("UPDATE permits SET certificate_override_at = NULL WHERE id = %s", (permit_id,))


def _require_visit_day(conn: Conn, day: date | None) -> None:
    """An applicant may leave the day to staff, or ask for a working day that has not passed."""
    _require_day_to_come(conn, day)
    if day and not is_business_day(day):
        raise HTTPException(
            status_code=400, detail="Inspections are not made on weekends or federal holidays. Choose another date.",
        )


def _refuse_second_final(conn: Conn, permit_id: int, inspection_type: str, by_staff: bool) -> None:
    """An applicant asks for a final inspection once: not while one is waiting, nor after it has passed."""
    if by_staff or "final" not in inspection_type.lower():
        return
    row = conn.execute(
        "SELECT result FROM permit_inspections WHERE permit_id = %s AND lower(inspection_type) = lower(%s) "
        "AND result IN ('scheduled', 'passed') LIMIT 1",
        (permit_id, inspection_type),
    ).fetchone()
    if row:
        state = "has already passed" if row["result"] == "passed" else "is already waiting. To change its date, contact the city"
        raise HTTPException(status_code=409, detail=f"The {inspection_type} for this permit {state}.")


def _read_day(typed: str) -> date | None:
    return parse_optional_date(typed, "Choose the date as YYYY-MM-DD.")


def _require_day_to_come(conn: Conn, day: date | None) -> None:
    """A visit still to be made is on a day to come, within a year: a later one is a slip. One already made is recorded with its result."""
    today = city_today(conn)
    if day and not today <= day <= add_months(today, 12):
        raise HTTPException(status_code=400, detail=f"Choose a date for the inspection from today to {long_date(add_months(today, 12))}.")


_VISIT_MADE = ("passed", "failed", "partial")


def _require_visit_made(conn: Conn, result: str, day: date | None) -> None:
    """A visit cannot have a result before the day it is set for."""
    if day and result in _VISIT_MADE and day > city_today(conn):
        raise HTTPException(
            status_code=400,
            detail=f"This inspection is set for {long_date(day)}, so it cannot have a result yet. "
            "If the visit was made sooner, change its date to that day first.",
        )


def _open_items(result: str, checklist: list[dict]) -> str:
    """What the history says when a visit passes with items that were not marked Pass or N/A."""
    unmarked = open_items(checklist)
    return f" ({unmarked} of {len(checklist)} checklist items not passed)" if result == "passed" and unmarked else ""


def _check_change(conn: Conn, body: InspectionPatch, before: Row, permit: dict) -> None:
    """The day and result an inspection would have after this change."""
    result = body.result or before["result"]
    checklist = before["checklist"] if body.checklist is None else clean_checklist(body.checklist)
    if result != before["result"]:
        require_issued_for_pass(permit, before["inspection_type"], result)
        require_reason(result, checklist, before["notes"] if body.notes is None else body.notes)
    day = before["scheduled_date"] if body.scheduled_date is None else _read_day(body.scheduled_date)
    moved = day != before["scheduled_date"]
    if body.accept_request:
        if not day:
            raise HTTPException(status_code=400, detail="Choose the date of the visit before you confirm it.")
        _require_day_to_come(conn, day)
    if moved and day and result == "scheduled":
        _require_day_to_come(conn, day)
    if moved or result != before["result"]:
        _require_visit_made(conn, result, day)
    if result != before["result"]:
        ask_about_open_items(before["inspection_type"], result, checklist)


# result: (what happened to the inspection, what to do next). `_corrections` says what to do after a failed one.
_RESULT_NEWS = {
    "scheduled": ("is scheduled", "If the day does not suit you, send the city a message on the permit."),
    "passed": ("passed", "You do not need to do anything more for this inspection."),
    "failed": ("did not pass", ""),
    "partial": ("passed only in part", ""),
    "cancelled": ("was cancelled", "If you still need it, ask for a new inspection of this permit under My Permits."),
}


_NO_DAY_YET = ("is planned, but its day is not set yet", "We will email you when it is. To ask for a day, send the city a message on the permit.")


def _result_text(name: str, result: str, when: str, checklist: list[dict], notes: str) -> str:
    happened, next_step = _NO_DAY_YET if result == "scheduled" and not when else _RESULT_NEWS[result]
    return f"{name} {happened}{when}." + _corrections(result, checklist, notes) + (f"\n\n{next_step}" if next_step else "")


def _named(permit: dict, visit: Row) -> str:
    return f"Inspection '{visit['inspection_type']}' for permit {permit['permit_number']} ({permit['property_address']})"


def _change_notice(permit: dict, before: Row, row: Row, *, confirmed: bool) -> str:
    """What the applicant is told of a change, or "". Checklist ticks, notes and the inspector's name are not news."""
    if not confirmed and all(before[k] == row[k] for k in ("result", "scheduled_date", "requested_window")):
        return ""
    name = _named(permit, row)
    when = ""
    if row["result"] == "scheduled" and row["scheduled_date"]:
        when = f" for {in_words(row['scheduled_date'])}" + (f" ({row['requested_window']})" if row["requested_window"] else "")
    if visit_state(row) == "requested":
        return f"{name} is now asked{when}. City staff have not confirmed it yet. We will email you when they do."
    if confirmed:
        return f"{name} is confirmed{when}.\n\n{_RESULT_NEWS['scheduled'][1]}"
    return _result_text(name, row["result"], when, row["checklist"], row["notes"])


def _corrections(result: str, checklist: list[dict], notes: str) -> str:
    """What the applicant has to put right after a visit that did not pass, and what to do next."""
    if result not in ("failed", "partial"):
        return ""
    lines = [f"- {c['item']}" + (f": {c['note']}" if c.get("note") else "") for c in checklist if c.get("status") == "fail"]
    if own := inspector_words(notes):
        lines.append(own)
    reason = (
        "Corrections needed:\n" + "\n".join(lines) if lines
        else "The inspector has not written down the reason. Contact the city to ask what must be put right."
    )
    return f"\n\n{reason}\n\nWhat to do next: make the corrections, then ask for a new inspection of this permit under My Permits."


def _check_asked_day(conn: Conn, by_staff: bool, result: str, day: date | None) -> None:
    """The day of a new inspection: an applicant asks for a working day, and staff do not set a visit in the past."""
    if not by_staff:
        _require_visit_day(conn, day)
    elif result == "scheduled":
        _require_day_to_come(conn, day)


def _refuse_visit_to_revoked(permit: dict, result: str | None) -> None:
    """A past visit may still be recorded. No new one is scheduled, nor a cancelled one brought back."""
    if permit["status"] == "revoked" and result == "scheduled":
        raise HTTPException(status_code=409, detail="This permit is revoked, so no inspection can be scheduled on it.")


def schedule_inspection(permit_id: int, body: InspectionIn, user: dict, *, request: Request | None = None) -> dict:
    """Add an inspection. An applicant may only ask for one on their own approved or issued permit."""
    require_inspections_enabled()
    is_mgr = has_permission(user, "permits.manage")
    result = body.result if (is_mgr and body.result in INSPECTION_RESULTS) else "scheduled"
    checklist = clean_checklist(body.checklist)
    if not is_mgr:  # results are for the inspector to enter
        checklist = [{"item": c["item"], "status": "pending", "note": ""} for c in checklist]
    given = checklist
    day = _read_day(body.scheduled_date)
    if not checklist:
        checklist = default_checklist_for(body.inspection_type)
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        permit = get_permit_or_404(conn, permit_id)
        check_permit_access(permit, user)
        _refuse_visit_to_revoked(permit, result)
        if not is_mgr and permit["status"] not in ("approved", "issued"):
            raise HTTPException(
                status_code=400,
                detail="Self-service inspection scheduling is available once a permit is Approved or Issued.",
            )
        if not is_mgr:
            insp_row = conn.execute(
                "SELECT COUNT(*) FROM permit_inspections WHERE permit_id = %s",
                (permit_id,),
            ).fetchone()
            insp_count = insp_row[0] if insp_row else 0
            if isinstance(insp_count, int) and insp_count >= _MAX_INSPECTIONS_PER_PERMIT:
                raise HTTPException(
                    status_code=429,
                    detail=f"Maximum number of inspections per permit reached ({_MAX_INSPECTIONS_PER_PERMIT})",
                )
        _refuse_second_final(conn, permit_id, body.inspection_type, is_mgr)
        _check_asked_day(conn, is_mgr, result, day)
        _require_visit_made(conn, result, day)
        require_issued_for_pass(permit, body.inspection_type, result)
        require_reason(result, checklist, body.notes)
        ask_about_open_items(body.inspection_type.strip(), result, given)  # nobody has seen the usual items yet
        applicant_email = resolve_applicant_email(conn, permit)
        notes = body.notes.strip()
        if notes and not is_mgr:
            notes = f"{APPLICANT_NOTE}{notes}"
        comp_val = sql.SQL("now()") if result in ("passed", "failed", "partial") else sql.SQL("NULL")
        conn.execute(
            sql.SQL(
                "INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date, requested_window, inspector, result, notes, checklist, "
                "awaiting_confirmation, completed_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, {})"
            ).format(comp_val),
            (
                permit_id,
                body.inspection_type,
                day,
                body.requested_window.strip(),
                body.inspector.strip() if is_mgr else "",
                result,
                notes,
                json.dumps(checklist),
                not is_mgr,
            ),
        )
        if result in ("failed", "partial"):
            _withdraw_certificate_override(conn, permit_id)
        state = visit_state({"result": result, "awaiting_confirmation": not is_mgr, "scheduled_date": day})
        happened = f"Inspection {words_for('inspection_result', state)}"
        log_activity(conn, permit_id, happened, user["username"], body.inspection_type + _open_items(result, checklist))
        record_audit(user["username"], "permits.inspection_added", "permits", str(permit_id), f"{body.inspection_type} ({in_sentence('inspection_result', result)})", conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        notify_permit_staff(
            "permits_activity",
            updated,
            happened,
            f"Type: {body.inspection_type}" + (f" ({long_date(day)})" if day else ""),
            user["username"],
            request=request,
            conn=conn,
        )
        if is_mgr:
            sent = bool(applicant_email) and send_direct_email(
                [applicant_email],
                f"{happened} — Permit {permit['permit_number']}",
                _result_text(
                    f"An inspection ({body.inspection_type}) for permit {permit['permit_number']} ({permit['property_address']})",
                    result,
                    f"{' for' if result == 'scheduled' else ' on'} {long_date(day)}" if day else "",
                    checklist, notes,
                ),
                link_path=f"/app{own_permit_link(permit_id)}",
                conn=conn,
            )
            updated["told"] = was_told(applicant_email, sent)
    return updated


@router.post(
    "/{permit_id}/inspections", status_code=201, response_model=PermitDetailOut, response_model_exclude_unset=True,
)
def add_inspection(
    permit_id: int,
    body: InspectionIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    return schedule_inspection(permit_id, body, user, request=request)


def _refuse_cancelling_late(conn: Conn, user: dict, visit: Row) -> None:
    """Staff may cancel at any time. The applicant may until the day of the visit has come."""
    if has_permission(user, "permits.manage"):
        return
    if refusal := why_not_cancel(visit_state(visit), visit["scheduled_date"], city_today(conn)):
        raise HTTPException(status_code=409, detail=refusal)


def edit_inspection(
    permit_id: int, insp_id: int, body: InspectionPatch, user: dict, *, request: Request | None = None
) -> dict:
    """Change an inspection, and tell the applicant when its outcome or time changes. Applicants may only cancel."""
    require_inspections_enabled()
    if body.result is not None and body.result not in INSPECTION_RESULTS:
        raise HTTPException(status_code=400, detail="Invalid inspection result")
    with pool.connection() as conn, conn.transaction():
        permit = get_permit_or_404(conn, permit_id)
        check_permit_access(permit, user, "You can only cancel inspections of your own permits")
        _refuse_visit_to_revoked(permit, body.result)
        before = conn.execute(
            "SELECT inspection_type, result, scheduled_date, requested_window, awaiting_confirmation, checklist, notes FROM permit_inspections WHERE id = %s AND permit_id = %s FOR UPDATE",
            (insp_id, permit_id),
        ).fetchone()
        if before:
            _refuse_cancelling_late(conn, user, before)
            # A line of the checklist that somebody else answered in the meantime counts too.
            body = body.model_copy(update=ask_before_overwriting(conn, "permit_inspections", body.model_dump(exclude_none=True), {"id": insp_id}))
            _check_change(conn, body, before, permit)
            if body.result == "cancelled" and before["result"] != "cancelled":
                _ask_before_cancelling(conn, permit, before, user)
        answered = body.accept_request or body.result in (*_VISIT_MADE, "cancelled")
        applicant_email = resolve_applicant_email(conn, permit)
        comp_clause = sql.SQL("")
        if body.result in ("passed", "failed", "partial"):
            comp_clause = sql.SQL(", completed_at = COALESCE(completed_at, now())")
        elif body.result in ("scheduled", "cancelled"):
            comp_clause = sql.SQL(", completed_at = NULL")
        row = conn.execute(
            sql.SQL(
                "UPDATE permit_inspections SET "
                "scheduled_date = CASE WHEN %s THEN %s::date ELSE scheduled_date END, "
                "requested_window = COALESCE(%s, requested_window), "
                "inspector = COALESCE(%s, inspector), "
                "result = COALESCE(%s, result), "
                "notes = COALESCE(%s, notes), "
                "checklist = COALESCE(%s::jsonb, checklist), "
                "signature_data = COALESCE(%s, signature_data), "
                "signed_by = COALESCE(%s, signed_by), "
                "awaiting_confirmation = awaiting_confirmation AND NOT %s{} "
                "WHERE id = %s AND permit_id = %s RETURNING inspection_type, result, scheduled_date, requested_window, inspector, checklist, notes, "
                "awaiting_confirmation"
            ).format(comp_clause),
            (
                body.scheduled_date is not None,
                _read_day(body.scheduled_date or ""),
                body.requested_window.strip() if body.requested_window is not None else None,
                body.inspector.strip() if body.inspector is not None else None,
                body.result,
                body.notes.strip() if body.notes is not None else None,
                json.dumps(clean_checklist(body.checklist)) if body.checklist is not None else None,
                body.signature_data if body.signature_data is not None else None,
                body.signed_by.strip() if body.signed_by is not None else None,
                answered,
                insp_id,
                permit_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Inspection not found")
        confirmed = bool(before and before["awaiting_confirmation"] and body.accept_request)
        newly_passed = row["result"] == "passed" and before is not None and before["result"] != "passed"
        by = "" if has_permission(user, "permits.manage") else " (by the applicant)"
        log_activity(
            conn, permit_id, "Inspection Confirmed" if confirmed else "Inspection Updated", user["username"],
            f"{row['inspection_type']} -> {in_sentence('inspection_result', row['result'])}" + (_open_items("passed", row["checklist"]) if newly_passed else "") + by,
        )
        record_audit(user["username"], "permits.inspection_updated", "permits", str(permit_id), f"{row['inspection_type']} -> {in_sentence('inspection_result', row['result'])}{by}", conn=conn)
        if row["result"] in ("failed", "partial") and before and before["result"] != row["result"]:
            _withdraw_certificate_override(conn, permit_id)
        if row["result"] == "passed":
            maybe_trigger_as_built_pending(conn, permit_id)
        updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        notify_permit_staff(
            "permits_activity",
            updated,
            f"Inspection Updated ({words_for('inspection_result', visit_state(row))})",
            f"{row['inspection_type']}: {state_words(row)}{by}",
            user["username"],
            request=request,
            conn=conn,
        )
        # Checklist ticks and notes are saved many times per visit; email only when the outcome or time changes, or staff
        # confirm a request.
        notice = _change_notice(permit, before, row, confirmed=confirmed) if before else ""
        if notice:
            sent = bool(applicant_email) and send_direct_email(
                [applicant_email],
                f"Inspection {'Confirmed' if confirmed else 'Updated (' + words_for('inspection_result', visit_state(row)) + ')'} — Permit {permit['permit_number']}",
                notice,
                link_path=f"/app{own_permit_link(permit_id)}",
                conn=conn,
            )
            updated["told"] = was_told(applicant_email, sent)
    return updated


@router.patch("/{permit_id}/inspections/{insp_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def update_inspection(
    permit_id: int,
    insp_id: int,
    body: InspectionPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    return edit_inspection(permit_id, insp_id, body, user, request=request)


@router.post(
    "/{permit_id}/inspections/{insp_id}/cancel", response_model=PermitDetailOut, response_model_exclude_unset=True,
)
def cancel_own_inspection(permit_id: int, insp_id: int, request: Request, user: dict = Depends(require_permission("permits.submit"))):
    # audit-exempt: edit_inspection calls record_audit()
    return edit_inspection(permit_id, insp_id, InspectionPatch(result="cancelled"), user, request=request)


def _visit_name(visit: Row) -> str:
    """Many types say it already, such as "Final Inspection"."""
    kind = visit["inspection_type"]
    return kind if kind.lower().endswith("inspection") else f"{kind} inspection"


def _when(visit: Row) -> str:
    return f" on {in_words(visit['scheduled_date'])}" if visit["scheduled_date"] else ""


def _ask_before_cancelling(conn: Conn, permit: dict, visit: Row, user: dict) -> None:
    by_staff = has_permission(user, "permits.manage")
    ask_first(
        "permits.cancel_inspection",
        f"Cancel the {_visit_name(visit)}{_when(visit)} for permit {permit['permit_number']}?",
        because=[
            who_is_told(conn, [resolve_applicant_email(conn, permit)], "that it is cancelled"),
            "" if by_staff else "You cannot undo this, but you can ask for a new inspection.",
        ],
        button="Cancel Inspection", danger=True,
    )


def _ask_before_removing(conn: Conn, permit: dict, visit: Row) -> None:
    waiting = [resolve_applicant_email(conn, permit)] if visit_state(visit) in STATES_TO_COME else []
    ask_to_delete(
        f"the {_visit_name(visit)}{_when(visit)} from permit {permit['permit_number']}",
        because=["Its result, notes and checklist are deleted too.", who_is_told(conn, waiting, "that it is cancelled")],
    )


def _tell_applicant_of_removal(conn: Conn, permit: dict, visit: Row) -> str:
    """Somebody may be waiting for the inspector. To them, a visit taken off the permit is a cancelled one."""
    address = resolve_applicant_email(conn, permit)
    sent = bool(address) and send_direct_email(
        [address],
        f"Inspection Cancelled — Permit {permit['permit_number']}",
        _result_text(_named(permit, visit), "cancelled", "", [], ""),
        link_path=f"/app{own_permit_link(permit['id'])}",
        conn=conn,
    )
    return was_told(address, sent)


@router.delete("/{permit_id}/inspections/{insp_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def delete_inspection(
    permit_id: int,
    insp_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting permit inspections")
    require_inspections_enabled()
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM permit_inspections WHERE id = %s AND permit_id = %s RETURNING inspection_type, result, scheduled_date, awaiting_confirmation",
            (insp_id, permit_id),
        ).fetchone()
        if row:
            # A no, or no answer yet, takes the delete back.
            _ask_before_removing(conn, get_permit_or_404(conn, permit_id), row)
            record_audit(
                user["username"],
                "permits.inspection_deleted",
                "permit_inspections",
                insp_id,
                f"Deleted inspection '{row['inspection_type']}' from permit #{permit_id}",
                conn=conn,
            )
        updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        if row:
            notify_permit_staff(
                "permits_activity",
                updated,
                "Inspection Removed",
                f"Type: {row['inspection_type']} ({state_words(row)})",
                user["username"],
                request=request,
                conn=conn,
            )
            if visit_state(row) in STATES_TO_COME:
                updated["told"] = _tell_applicant_of_removal(conn, updated, row)
    return updated
