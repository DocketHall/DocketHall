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

from fastapi import HTTPException

from ...values.dates import parse_optional_date
from ...messages import mail
from ...registry.file_use import remove_unused_files
from ...messages.told import was_told
from ...saving.ask_first import ask_first, ask_to_delete
from ...audit import record_audit
from ...db import pool
from ...values.field_errors import field_error
from ...values.money import format_cents, read_cents
from ...registry.offers import FineBilling
from ...registry import find_offer
from ...db.rows import Conn, Row
from . import queries
from .case_status import CLOSED, Changes, reopening_note, reopens, status_changes
from .case_view import load_staff_case, may_handle_file
from .city_code import section_exists
from .messages import complaint_link
from .models import ComplaintPatchIn
from .schema import VALID_ENFORCEMENT_STAGES, VALID_STATUSES
from .status_emails import complaint_news
from ...text.words import in_sentence

_MAX_FINE_CENTS = 100_000_000
_TEXTS = (
    "assigned_to",
    "assisting_agency",
    "investigation_report",
    "internal_notes",
    "ordinance_section",
    "subject_property_address",
    "subject_person_name",
    "final_resolution",
)
_DATES = ("council_meeting_date", "reinspection_date")

def _fine_cents(text: str) -> int | None:
    """The cents of a fine typed as "50" or "$1,250.00"; None when the box is empty."""
    try:
        cents = read_cents(text)
    except ValueError:
        cents = -1
    if cents is not None and not 0 <= cents <= _MAX_FINE_CENTS:
        raise field_error("Enter an amount such as $150.00, up to $1,000,000", "citation_amount")
    return cents


def _section_changes(section_id: int | None) -> Changes:
    """Link the case to a section of the City Code, or to none when the ID is 0."""
    if section_id is None:
        return {}
    if section_id <= 0:
        return {"code_section_id": None}
    with pool.connection() as conn:
        if not section_exists(conn, section_id):
            raise HTTPException(status_code=400, detail="Code section not found")
    return {"code_section_id": section_id}


def _stage_changes(typed: str | None) -> Changes:
    if typed is None:
        return {}
    stage = typed.strip().lower()
    if stage not in VALID_ENFORCEMENT_STAGES:
        raise HTTPException(status_code=400, detail="Invalid enforcement stage")
    changes: Changes = {"enforcement_stage": stage}
    if stage == "citation":
        changes["citation_issued_at"] = queries.now_unless_set("citation_issued_at")
    return changes


def _fine_changes(typed: str | None) -> tuple[Changes, int | None]:
    """The changes, and the fine to bill."""
    if typed is None:
        return {}, None
    fine = _fine_cents(typed)
    changes: Changes = {"citation_amount_cents": fine}
    if fine is not None:
        changes["citation_issued_at"] = queries.now_unless_set("citation_issued_at")
    return changes, fine


def _observed_changes(typed: str | None, prev: Row) -> Changes:
    """What the city observed, for a notice issued without it. A notice that says it already may have been delivered."""
    observed = (typed or "").strip()
    if not observed or observed == prev["nov_observed_violation"]:
        return {}
    if not prev["nov_issued_at"] or prev["nov_observed_violation"]:
        raise field_error("Issue a new notice to change what it says", "nov_observed_violation", status_code=409)
    return {"nov_observed_violation": observed}


def _next_status(body: ComplaintPatchIn) -> str | None:
    if body.status is None:
        return "hearing_requested" if body.hearing_requested else None
    status = body.status.strip()
    if status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    return status


def _text_changes(body: ComplaintPatchIn, prev: Row, *, reopened: bool) -> Changes:
    texts = {field: getattr(body, field).strip() for field in _TEXTS if getattr(body, field) is not None}
    # The form sends the old resolution back with the rest, and reopening clears it. New words are kept.
    if reopened and texts.get("final_resolution") == (prev["final_resolution"] or "").strip():
        del texts["final_resolution"]
    return texts


def _date_changes(body: ComplaintPatchIn) -> Changes:
    """The dates that were sent. An empty one takes the date away."""
    return {field: parse_optional_date(getattr(body, field), field=field) for field in _DATES if getattr(body, field) is not None}


def _check_stage(row: Row) -> None:
    """A stage chosen by hand may not say that an open case is closed, or that a closed one is still being worked on."""
    if (row["enforcement_stage"] == "closed") != (row["status"] in CLOSED):
        raise field_error("Change the status to close or reopen a case. Its stage follows", "enforcement_stage")


def _check_explained(row: Row, prev: Row) -> None:
    """A case is not closed, nor its explanation removed, without saying how it ended: the public log shows both."""
    if row["status"] not in CLOSED or (row["final_resolution"] or "").strip():
        return
    if row["status"] != prev["status"] or (prev["final_resolution"] or "").strip():
        raise field_error(
            f"Say in Final Resolution how the case ended before marking it {in_sentence('complaint_status', row['status'])}", "final_resolution"
        )


def _ask_to_remove_fine(number: str, fine_cents: int, said_of_bill: list[str]) -> None:
    ask_first(
        "waive_fine", f"Remove the fine of {format_cents(fine_cents)} from complaint {number}?", button="Remove Fine", danger=True,
        because=said_of_bill or "Nobody has to pay a bill for it.",
    )


def _bill_fine(conn: Conn, row: Row, fine_cents: int, actor: str) -> list[str]:
    """Bill the fine, even while citations are off. In an app without them, the case still keeps the fine.

    Answers what becomes of a bill whose fine is removed.

    A failure here fails the whole save: a fine that was saved without its bill would never be billed.
    """
    fines = find_offer(FineBilling, even_if_off=True)
    if not fines:
        return []
    return fines.bill(
        conn,
        complaint_number=row["complaint_number"],
        property_address=row["subject_property_address"] or "",
        ordinance_section=row["ordinance_section"] or "",
        fine_cents=fine_cents,
        violator_name=row["subject_person_name"] or "",
        due_date=row["nov_compliance_deadline"],
        actor_username=actor,
    )


def _what_changed(prev: Row, row: Row, *, status_changed: bool, hearing_requested: bool) -> str:
    """What the history says of the edit; empty when nothing the public should hear of changed."""
    parts = []
    if status_changed:
        parts.append(f"Status set to {in_sentence('complaint_status', row['status'])}")
    if row["final_resolution"] and row["final_resolution"] != prev["final_resolution"]:
        parts.append("Final resolution updated")
    if row["investigation_report"] != prev["investigation_report"]:
        parts.append("Investigation report updated")
    if hearing_requested:
        parts.append("Public hearing requested")
    return "; ".join(parts)


# Not every member of staff may see who complained.
COMPLAINANT = "The person who complained"


def tell_of_status(conn: Conn, row: Row) -> str:
    """Email the person who complained, if they gave an address, what the case's status is now. Says whether it was sent."""
    if not row["complainant_email"]:
        return "The person who complained gave no email address, so nobody was emailed."
    headline, text = complaint_news(row["status"], row["complaint_number"], row["final_resolution"] or "")
    sent = mail.send_direct_email(
        [row["complainant_email"]],
        f"Code Complaint {row['complaint_number']}: {headline}",
        text,
        link_path=complaint_link(row),
        conn=conn,
    )
    return was_told(row["complainant_email"], sent, who=COMPLAINANT)


def edit_complaint(
    complaint_id: int,
    body: ComplaintPatchIn,
    user: dict) -> dict:
    """Change a case, keep its history and citation bill in step, and tell the complainant of a new status."""
    status = _next_status(body)
    fine_changes, fine = _fine_changes(body.citation_amount)
    changes = _section_changes(body.code_section_id) | _stage_changes(body.enforcement_stage) | fine_changes
    if body.hearing_requested:
        changes["hearing_requested_at"] = queries.now_unless_set("hearing_requested_at")

    with pool.connection() as conn, conn.transaction():
        prev = queries.lock_before_change(conn, complaint_id)
        if not prev:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if changes.get("enforcement_stage") == prev["enforcement_stage"]:
            del changes["enforcement_stage"]  # Sent back unchanged with a new status, it follows the status.
        reopened = status is not None and reopens(prev, status)
        saved = {
            **(status_changes(prev, status) if status is not None else {}),
            **_text_changes(body, prev, reopened=reopened),
            **_date_changes(body),
            **_observed_changes(body.nov_observed_violation, prev),
            **changes,
        }
        row = queries.update_case(conn, complaint_id, saved)
        # Refusing here undoes the change just made.
        _check_explained(row, prev)
        if "enforcement_stage" in changes:
            _check_stage(row)
        # Re-saving the same fine must not reset a bill that has since gained a late fee.
        if fine_changes and (fine or 0) != (prev["citation_amount_cents"] or 0):
            said_of_bill = _bill_fine(conn, row, fine or 0, user["username"])
            if not fine:
                _ask_to_remove_fine(row["complaint_number"], prev["citation_amount_cents"], said_of_bill)
        status_changed = row["status"] != prev["status"]  # asking for a hearing changes it too
        note = _what_changed(prev, row, status_changed=status_changed, hearing_requested=bool(body.hearing_requested))
        if reopened:
            queries.add_activity(conn, complaint_id, "updated", user["username"], reopening_note(prev))
        if note:
            queries.add_activity(conn, complaint_id, "updated", user["username"], note)
        record_audit(
            user["username"],
            "complaints.updated",
            "complaints",
            str(complaint_id),
            f"Updated complaint {row['complaint_number']}" + (f": {note}" if note else ""),
            conn=conn,
        )
        result = load_staff_case(conn, complaint_id, user, row=row)
        told = tell_of_status(conn, row) if status_changed else ""
    return {**result, "told": told}


def delete_case(complaint_id: int, user: dict) -> None:
    """Delete the case with its files."""
    with pool.connection() as conn, conn.transaction():
        number = queries.lock_case_number(conn, complaint_id)
        if number is None:
            raise HTTPException(status_code=404, detail="Complaint not found")
        files = queries.lock_files(conn, complaint_id)
        if not all(may_handle_file(f, user) for f in files):
            raise HTTPException(
                status_code=403,
                detail="This complaint has confidential attachments, or some nobody has reviewed. Ask someone who may view confidential complainant data to delete it.",
            )
        count = "1 file" if len(files) == 1 else f"{len(files)} files"
        ask_to_delete(f"complaint {number}", because=[
            f"Its history, messages and reinspections{f' and {count}' if files else ''} are deleted too. The person who complained is not told.",
        ])
        queries.delete_case(conn, complaint_id)
        record_audit(user["username"], "complaints.deleted", "complaints", number, f"Deleted complaint {number}", conn=conn)
    remove_unused_files([f["object_key"] for f in files])
