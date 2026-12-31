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

"""Council members' proposed agenda items: the agendas they can go to, listing, making, editing and deleting them.

Their attachments are in ``submission_documents``, and accepting or declining them is in ``submission_review``.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ...registry.file_use import remove_unused_files
from ...values.bounded_types import RequiredText, TypedDay
from ...saving.ask_first import ask_to_delete, goes_too
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import db_user_id
from ...values.civic_time import city_today
from ...db import pool
from ...values.field_errors import field_error
from ...messages.mail import send_direct_email, send_notification_email
from ...answers.paging import Limit, Offset, cut_page
from ...db.rows import Conn, returned_row
from .helpers import get_council_or_staff_user
from .member_names import account_name
from .queries import insert_submission, own_submissions, submissions_to_review, update_submission
from .submission_rules import agendas_open_to_proposals, require_target_agenda_available
from ...text.words import counted
from .staff_answers import CouncilSubmissionOut, CouncilSubmissionDetailOut, CouncilTargetAgendaOut, SubmissionStatusOut


router = APIRouter()


class CouncilSubmissionIn(BaseModel):
    title: RequiredText = Field(..., max_length=500)
    description: str = Field(default="", max_length=20000)
    section: str = Field(default="", max_length=120)
    recommended_motion: str = Field(default="", max_length=20000)
    fiscal_impact: str = Field(default="", max_length=500)
    target_agenda_id: int | None = None
    target_date: TypedDay | None = None
    target_note: str = Field(default="", max_length=1000)


class CouncilSubmissionPatch(BaseModel):
    title: RequiredText | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    section: str | None = Field(default=None, max_length=120)
    recommended_motion: str | None = Field(default=None, max_length=20000)
    fiscal_impact: str | None = Field(default=None, max_length=500)
    target_agenda_id: int | None = None
    target_date: TypedDay | None = None
    target_note: str | None = Field(default=None, max_length=1000)


@router.get("/council/targets", response_model=list[CouncilTargetAgendaOut], response_model_exclude_unset=True)
def list_council_target_agendas(_: dict = Depends(get_council_or_staff_user)):
    """Return minimal info (id, title, body, meeting_date) for the agendas that a proposal may ask for."""
    with pool.connection() as conn:
        rows = agendas_open_to_proposals(conn)
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "body": r["body"],
            "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else None,
        }
        for r in rows
    ]


@router.get("/council/submissions", response_model=list[CouncilSubmissionDetailOut], response_model_exclude_unset=True)
def list_council_submissions(
    response: Response, limit: Limit = 200, offset: Offset = 0, mine: bool = False,
    user: dict = Depends(get_council_or_staff_user),
):
    """List council item submissions (pending/recent for staff; with `mine`, and for council, only their own)."""
    with pool.connection() as conn:
        if has_permission(user, "agendas.manage") and not mine:
            found = submissions_to_review(conn, limit + 1, offset)
        else:
            found = own_submissions(conn, db_user_id(user), limit + 1, offset)
        rows = cut_page(response, found, limit, offset)
        sub_ids = [r["id"] for r in rows]
        docs_by_sub: dict[int, list[dict]] = {sid: [] for sid in sub_ids}
        if sub_ids:
            doc_rows = conn.execute(
                "SELECT id, submission_id, title, filename, size_bytes, approval_status, review_note, "
                "       uploaded_username, created_at "
                "FROM council_submission_documents "
                "WHERE submission_id = ANY(%s) ORDER BY id ASC",
                (sub_ids,),
            ).fetchall()
            for dr in doc_rows:
                docs_by_sub[dr["submission_id"]].append({
                    "id": dr["id"],
                    "title": dr["title"],
                    "filename": dr["filename"],
                    "size_bytes": dr["size_bytes"],
                    "approval_status": dr["approval_status"],
                    "review_note": dr["review_note"],
                    "uploaded_username": dr["uploaded_username"],
                    "created_at": dr["created_at"].isoformat() if dr["created_at"] else None,
                })
    return [
        {
            "id": r["id"],
            "submitted_username": r["submitted_username"],
            "submitted_name": account_name(r["first_name"], r["last_name"]),
            "title": r["title"],
            "description": r["description"],
            "section": r["section"],
            "recommended_motion": r["recommended_motion"],
            "fiscal_impact": r["fiscal_impact"],
            "target_date": r["target_date"].isoformat() if r["target_date"] else None,
            "target_note": r["target_note"],
            "status": r["status"],
            "accepted_agenda_id": r["accepted_agenda_id"],
            "item_removed": r["status"] == "accepted" and r["accepted_item_id"] is None,
            "accepted_agenda_title": r["accepted_agenda_title"],
            "accepted_agenda_date": r["accepted_agenda_date"].isoformat() if r["accepted_agenda_date"] else None,
            "reviewed_username": r["reviewed_username"],
            "review_note": r["review_note"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "reviewed_at": r["reviewed_at"].isoformat() if r["reviewed_at"] else None,
            "target_agenda_id": r["target_agenda_id"],
            "target_agenda_title": r["target_agenda_title"],
            "target_agenda_date": r["target_agenda_date"].isoformat() if r["target_agenda_date"] else None,
            "documents": docs_by_sub.get(r["id"], []),
        }
        for r in rows
    ]


_MAX_PENDING_SUBMISSIONS_PER_USER = 25


def _require_coming_date(conn: Conn, day: date | None) -> None:
    if day and day < city_today(conn):
        raise field_error("The requested meeting date has passed. Choose today or a later day.", "target_date")


@router.post(
    "/council/submissions", status_code=201, response_model=CouncilSubmissionOut, response_model_exclude_unset=True,
)
def create_council_submission(
    body: CouncilSubmissionIn,
    user: dict = Depends(get_council_or_staff_user),
):
    """Submit a pending agenda item from a council member."""
    title = body.title.strip()
    with pool.connection() as conn, conn.transaction():
        pending_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM council_submissions WHERE submitted_by = %s AND status = 'pending'",
            (user["id"],),
        ))[0]
        if int(pending_cnt or 0) >= _MAX_PENDING_SUBMISSIONS_PER_USER:
            raise HTTPException(status_code=429, detail="Pending council submission limit reached")
        if body.target_agenda_id is not None:
            require_target_agenda_available(conn, body.target_agenda_id)
        _require_coming_date(conn, body.target_date)
        row = insert_submission(conn, {
            "submitted_by": db_user_id(user),
            "submitted_username": user["username"],
            "title": title,
            "description": body.description.strip(),
            "section": body.section.strip(),
            "recommended_motion": body.recommended_motion.strip(),
            "fiscal_impact": body.fiscal_impact.strip(),
            "target_agenda_id": body.target_agenda_id,
            "target_date": body.target_date,
            "target_note": body.target_note.strip(),
            "status": "pending",
        }, "id, created_at")
        proposer_email = (user.get("email") or "").strip()
        if not proposer_email and user.get("id"):
            erow = conn.execute("SELECT email FROM users WHERE id = %s", (user["id"],)).fetchone()
            proposer_email = (erow["email"] or "").strip() if erow else ""
        send_notification_email(
            "agendas_council_submission",
            f"New Council Submission: {title}",
            f"{user['username']} submitted a proposed agenda item: {title}.",
            link_path="/app#agendas/queue",
            conn=conn,
            actor=user["username"],
        )
        if proposer_email:
            send_direct_email(
                [proposer_email],
                f"Agenda Item Proposal Received: {title}",
                f"Your proposed agenda item '{title}' has been submitted and is waiting for the clerk's review. "
                "You do not need to do anything now. We will email you when it is decided.",
                link_path="/app#council",
                conn=conn,
            )
    return {
        "id": row["id"],
        "submitted_username": user["username"],
        "title": title,
        "description": body.description.strip(),
        "section": body.section.strip(),
        "recommended_motion": body.recommended_motion.strip(),
        "fiscal_impact": body.fiscal_impact.strip(),
        "target_agenda_id": body.target_agenda_id,
        "target_date": body.target_date.isoformat() if body.target_date else None,
        "target_note": body.target_note.strip(),
        "status": "pending",
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


@router.patch("/council/submissions/{sub_id}", response_model=CouncilSubmissionOut, response_model_exclude_unset=True)
def update_council_submission(
    sub_id: int,
    body: CouncilSubmissionPatch,
    user: dict = Depends(get_council_or_staff_user),
):
    """Edit a pending council submission before it is accepted onto an agenda. Omitted fields are kept."""
    sent = body.model_fields_set if body.title is not None else body.model_fields_set - {"title"}
    with pool.connection() as conn, conn.transaction():
        sub = conn.execute(
            "SELECT submitted_by, status, title, description, section, recommended_motion, fiscal_impact, "
            "       target_agenda_id, target_date, target_note "
            "FROM council_submissions WHERE id = %s FOR UPDATE",
            (sub_id,),
        ).fetchone()
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found")
        if not has_permission(user, "agendas.manage") and sub["submitted_by"] != user["id"]:
            raise HTTPException(status_code=403, detail="You may only edit your own submissions")
        if sub["status"] != "pending":
            raise HTTPException(status_code=400, detail="Only pending submissions can be edited")
        fields = (
            "title", "description", "section", "recommended_motion", "fiscal_impact",
            "target_agenda_id", "target_date", "target_note",
        )
        values = {name: sub[name] for name in fields}
        for name in fields:
            if name in sent:
                new = getattr(body, name)
                values[name] = new if name in ("target_agenda_id", "target_date") else (new or "").strip()
        if values["target_agenda_id"] is not None and values["target_agenda_id"] != sub["target_agenda_id"]:
            require_target_agenda_available(conn, values["target_agenda_id"])
        # A date that has passed since it was asked for does not stop other corrections.
        if values["target_date"] != sub["target_date"]:
            _require_coming_date(conn, values["target_date"])
        update_submission(conn, sub_id, {name: values[name] for name in fields})
    return {
        "id": sub_id,
        **values,
        "target_date": values["target_date"].isoformat() if values["target_date"] else None,
        "status": "pending",
    }


@router.delete("/council/submissions/{sub_id}", response_model=SubmissionStatusOut, response_model_exclude_unset=True)
def delete_council_submission(sub_id: int, user: dict = Depends(get_council_or_staff_user)):
    """Delete a pending council submission and its object storage attachments."""
    require_not_demo_mode("Deleting council submissions")
    with pool.connection() as conn, conn.transaction():
        sub = conn.execute(
            "SELECT submitted_by, status, title FROM council_submissions WHERE id = %s FOR UPDATE",
            (sub_id,),
        ).fetchone()
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found")
        if not has_permission(user, "agendas.manage") and sub["submitted_by"] != user["id"]:
            raise HTTPException(status_code=403, detail="You may only delete your own submissions")
        if sub["status"] != "pending":
            raise HTTPException(status_code=400, detail="Only pending submissions can be deleted")
        keys = [
            r["object_key"]
            for r in conn.execute(
                "SELECT object_key FROM council_submission_documents WHERE submission_id = %s",
                (sub_id,),
            ).fetchall()
        ]
        ask_to_delete(f"the proposal “{sub['title']}”", because=[goes_too((len(keys), "file"))])
        conn.execute("DELETE FROM council_submissions WHERE id = %s", (sub_id,))
        record_audit(
            user["username"],
            "council_submission.deleted",
            "council_submissions",
            sub_id,
            f"Deleted pending council submission #{sub_id} ({counted(len(keys), 'attachment')})",
            conn=conn,
        )
    remove_unused_files(keys)
    return {"status": "deleted"}
