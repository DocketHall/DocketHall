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

"""Staff's decision on a council member's proposed agenda item: put it on an agenda, or decline it."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ...registry.file_use import remove_unused_files
from ...values.dates import long_date
from ...audit import record_audit
from ...values.bounded_types import TypedDay
from ...db import pool
from ...values.field_errors import field_error
from ...db.rows import Conn, Row, returned_row
from ...storage import remove_storage_objects
from .finality import require_agenda_not_finalized, require_minutes_editable
from .services import ask_about_meeting_day
from .helpers import get_staff_user, load_preferences, log_agenda_event, next_item_position, touch_agenda
from .scheduled import require_ready_if_scheduled
from .member_names import account_name
from .queries import section_end, submitter_name
from .submission_rules import (
    DeclineSubmissionIn,
    attach_submission_doc_to_item,
    copy_submission_doc_object,
    email_submitter,
)
from .staff_answers import SubmissionAcceptedOut, SubmissionDeclinedOut


router = APIRouter()


class AcceptSubmissionIn(BaseModel):
    agenda_id: int | None = None
    new_agenda_title: str | None = Field(default=None, max_length=500)
    new_agenda_date: TypedDay | None = None


def _files_to_copy(sub_id: int) -> list[Row]:
    """The pending submission's attachments, read before they are copied outside a transaction."""
    with pool.connection() as conn:
        sub_pre = conn.execute(
            "SELECT status FROM council_submissions WHERE id = %s",
            (sub_id,),
        ).fetchone()
        if not sub_pre:
            raise HTTPException(status_code=404, detail="Submission not found")
        if sub_pre["status"] != "pending":
            raise HTTPException(status_code=400, detail="Submission has already been reviewed")
        return conn.execute(
            "SELECT id, filename, object_key "
            "FROM council_submission_documents "
            "WHERE submission_id = %s AND approval_status != 'declined' ORDER BY id ASC",
            (sub_id,),
        ).fetchall()


def _lock_pending_submission(conn: Conn, sub_id: int) -> Row:
    sub = conn.execute(
        "SELECT id, title, description, section, recommended_motion, fiscal_impact, "
        "       target_agenda_id, target_date, status, submitted_by "
        "FROM council_submissions WHERE id = %s FOR UPDATE",
        (sub_id,),
    ).fetchone()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")
    if sub["status"] != "pending":
        raise HTTPException(status_code=400, detail="Submission has already been reviewed")
    return sub


def _agenda_for_submission(conn: Conn, body: AcceptSubmissionIn, sub: Row, user: dict) -> int:
    """The chosen agenda, or a new one made for this proposal."""
    agenda_id = body.agenda_id
    if agenda_id is not None:
        require_agenda_not_finalized(conn, agenda_id, "Target agenda not found")
        require_minutes_editable(conn, agenda_id, user)
        return agenda_id
    new_title = (body.new_agenda_title or "").strip()
    if not new_title:
        raise HTTPException(
            status_code=400,
            detail="Select an existing agenda or provide a title for a new agenda",
        )
    prefs = load_preferences(conn)
    asked_for = conn.execute("SELECT body FROM agendas WHERE id = %s", (sub["target_agenda_id"],)).fetchone()
    meeting_body = asked_for["body"] if asked_for else (prefs["proposal_bodies"] or prefs["bodies"])[0]
    default_status = (
        prefs["categories"][0]["name"] if prefs.get("categories") else "In-Progress Agendas"
    )
    mdate = body.new_agenda_date or sub["target_date"]
    if not mdate:
        raise field_error("Choose the day of the new meeting", "new_agenda_date")
    ask_about_meeting_day(conn, mdate)
    arow = returned_row(conn.execute(
        "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (new_title, meeting_body, mdate, prefs["meeting_time"], default_status, user["id"]),
    ))
    log_agenda_event(conn, arow["id"], "created", user["username"], "From council submission")
    return arow["id"]


def _add_item_from_submission(conn: Conn, agenda_id: int, sub: Row) -> int:
    # Under the heading that is there, whatever its capitals.
    there = section_end(conn, agenda_id, sub["section"])
    section = there["section"] if there else sub["section"]
    pos = next_item_position(conn, agenda_id, section, sub["title"])
    submitter = submitter_name(conn, sub["submitted_by"])
    presenter = account_name(submitter["first_name"], submitter["last_name"]) if submitter else ""
    irow = returned_row(conn.execute(
        "INSERT INTO agenda_items "
        "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (agenda_id, pos, sub["title"], sub["description"], section, presenter, sub["recommended_motion"], sub["fiscal_impact"]),
    ))
    return irow["id"]


def _attach_files(conn: Conn, sub_id: int, item_id: int, copied_keys: dict[int, str], user: dict) -> None:
    """Put the copied attachments on the new item and mark them approved."""
    sub_docs = conn.execute(
        "SELECT id, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by "
        "FROM council_submission_documents "
        "WHERE submission_id = %s AND approval_status != 'declined' ORDER BY id ASC",
        (sub_id,),
    ).fetchall()
    for sd in sub_docs:
        dst_key = copied_keys.get(sd["id"])
        if not dst_key:
            raise HTTPException(status_code=409, detail="Submission attachments changed concurrently; please retry")
        attach_submission_doc_to_item(
            conn, sd["id"], sd["title"], sd["filename"], sd["content_type"], sd["size_bytes"], sd["sha256"], dst_key,
            item_id, sd["uploaded_by"],
        )
        conn.execute(
            "UPDATE council_submission_documents "
            "SET approval_status = 'approved', reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
            "WHERE id = %s",
            (user["id"], user["username"], sd["id"]),
        )


def _mark_accepted(
    conn: Conn, sub_id: int, sub: Row, agenda_id: int, item_id: int, user: dict
) -> str:
    conn.execute(
        "UPDATE council_submissions "
        "SET status = 'accepted', accepted_agenda_id = %s, accepted_item_id = %s, "
        "    reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
        "WHERE id = %s",
        (agenda_id, item_id, user["id"], user["username"], sub_id),
    )
    record_audit(
        user["username"],
        "council_submission.accepted",
        "council_submissions",
        sub_id,
        f"Accepted submission '{sub['title']}' onto agenda #{agenda_id} (item #{item_id})",
        conn=conn,
    )
    return email_submitter(
        conn, sub["submitted_by"],
        f"Agenda Item Proposal Accepted: {sub['title']}",
        f"Your proposed agenda item '{sub['title']}' has been accepted by {user['username']} "
        f"onto the agenda for {_meeting_named(conn, agenda_id)}. "
        "You do not need to do anything more. To add a file to it, open it under My Submissions.",
        # The agenda itself is a staff screen; My Submissions is one its author can open.
        link_path="/app#council",
    )


def _meeting_named(conn: Conn, agenda_id: int) -> str:
    """The meeting as its author would know it: its name, the board and the day."""
    row = returned_row(conn.execute("SELECT title, body, meeting_date FROM agendas WHERE id = %s", (agenda_id,)))
    day = row["meeting_date"]
    when = f", {long_date(day)}" if day else ", date to be set"
    return f"{row['title']} ({row['body']}{when})"


def accept_submission(
    sub_id: int,
    body: AcceptSubmissionIn,
    user: dict) -> dict:
    """Put a pending submission on an agenda."""
    sub_docs_pre = _files_to_copy(sub_id)
    copied_keys: dict[int, str] = {}
    try:
        for sd in sub_docs_pre:
            copied_keys[sd["id"]] = copy_submission_doc_object(
                sd["object_key"], f"agendas/submissions/{sub_id}", sd["filename"]
            )

        with pool.connection() as conn, conn.transaction():
            sub = _lock_pending_submission(conn, sub_id)
            agenda_id = _agenda_for_submission(conn, body, sub, user)
            item_id = _add_item_from_submission(conn, agenda_id, sub)
            _attach_files(conn, sub_id, item_id, copied_keys, user)
            require_ready_if_scheduled(conn, agenda_id, user, [item_id])
            touch_agenda(conn, agenda_id)
            told = _mark_accepted(conn, sub_id, sub, agenda_id, item_id, user)
    except Exception:
        if copied_keys:
            remove_storage_objects(list(copied_keys.values()))
        raise
    # The owner may have removed a file while the copies were made, and then nothing names its copy.
    remove_unused_files(list(copied_keys.values()))
    return {"status": "accepted", "agenda_id": agenda_id, "item_id": item_id, "told": told}


@router.post(
    "/council/submissions/{sub_id}/accept",
    response_model=SubmissionAcceptedOut, response_model_exclude_unset=True,
)
def accept_council_submission(
    sub_id: int, body: AcceptSubmissionIn, user: dict = Depends(get_staff_user)
):
    """Accept a pending council submission onto an existing or newly created agenda."""
    return accept_submission(sub_id, body, user)


def decline_submission(sub_id: int, body: DeclineSubmissionIn, user: dict) -> dict:
    """Decline a pending submission and tell its author why."""
    note = body.review_note.strip()
    with pool.connection() as conn, conn.transaction():
        sub = conn.execute(
            "SELECT status, title, submitted_by FROM council_submissions WHERE id = %s FOR UPDATE", (sub_id,)
        ).fetchone()
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found")
        if sub["status"] != "pending":
            raise HTTPException(status_code=400, detail="Submission has already been reviewed")
        if not note:
            raise field_error("Give a short reason. It is sent to the person who proposed the item.", "review_note")
        conn.execute(
            "UPDATE council_submissions "
            "SET status = 'declined', review_note = %s, reviewed_by = %s, "
            "    reviewed_username = %s, reviewed_at = now() "
            "WHERE id = %s",
            (note, user["id"], user["username"], sub_id),
        )
        record_audit(
            user["username"],
            "council_submission.declined",
            "council_submissions",
            sub_id,
            f"Declined submission '{sub['title']}'",
            conn=conn,
        )
        msg = f"Your proposed agenda item '{sub['title']}' was declined by {user['username']}."
        msg += f"\n\nReason: {note}"
        msg += "\n\nYou can send in a new proposal, or ask the clerk if you have questions."
        told = email_submitter(
            conn, sub["submitted_by"], f"Agenda Item Proposal Declined: {sub['title']}", msg,
            link_path="/app#council",
        )
    return {"status": "declined", "told": told}


@router.post(
    "/council/submissions/{sub_id}/decline", response_model=SubmissionDeclinedOut, response_model_exclude_unset=True,
)
def decline_council_submission(
    sub_id: int, body: DeclineSubmissionIn, user: dict = Depends(get_staff_user)
):
    """Decline a pending council submission."""
    return decline_submission(sub_id, body, user)
