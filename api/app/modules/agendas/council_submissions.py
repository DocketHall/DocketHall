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

"""Staff agenda management and supporting document object storage."""
"""Agendas sub-router module."""
import hashlib
import io
import logging
import os
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ...paging import Limit, Offset, cut_page
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...pdf_accessibility import companions as pdf_companions
from ...mail import send_direct_email, send_notification_email
from ...storage import (
    document_bucket,
    document_storage,
    read_upload_limited,
    remove_storage_objects,
    safe_inline_media_type,
    staged_object,
)
from ...tenancy import tenant_object_key
from ...rows import Conn, Row, returned_row
from .member_names import account_name
from .queries import (
    delete_submission_document,
    insert_submission,
    lock_submission,
    own_submissions,
    submission_document,
    submissions_to_review,
    submitter_name,
    update_submission,
)
from .helpers import (
    final_category_names,
    load_preferences,
    log_agenda_event,
    next_item_position,
    require_agenda_not_finalized,
    require_minutes_editable,
    touch_agenda,
    validate_doc,
    get_council_or_staff_user,
    get_staff_user,
)
from .schema import CopySource, MAX_DOC_BYTES, _SAFE_NAME_RE

router = APIRouter()
logger = logging.getLogger(__name__)



class CouncilSubmissionIn(BaseModel):
    title: str = Field(..., max_length=500)
    description: str = Field(default="", max_length=20000)
    section: str = Field(default="", max_length=120)
    recommended_motion: str = Field(default="", max_length=20000)
    fiscal_impact: str = Field(default="", max_length=500)
    target_agenda_id: int | None = None
    target_date: date | None = None
    target_note: str = Field(default="", max_length=1000)


class CouncilSubmissionPatch(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    section: str | None = Field(default=None, max_length=120)
    recommended_motion: str | None = Field(default=None, max_length=20000)
    fiscal_impact: str | None = Field(default=None, max_length=500)
    target_agenda_id: int | None = None
    target_date: date | None = None
    target_note: str | None = Field(default=None, max_length=1000)


class AcceptSubmissionIn(BaseModel):
    agenda_id: int | None = None
    new_agenda_title: str | None = Field(default=None, max_length=500)
    new_agenda_date: date | None = None


class DeclineSubmissionIn(BaseModel):
    review_note: str = Field(default="", max_length=1000)


_OPEN_COUNCIL_AGENDA_WHERE = (
    "STRPOS(LOWER(body), 'council') > 0 AND finalized_at IS NULL "
    "AND LOWER(status) NOT LIKE 'finalized%%' AND status <> ALL(%s::text[])"
)


def _require_target_agenda_available(conn: Conn, agenda_id: int) -> None:
    """Raise 400 unless the agenda is a council agenda that is still open for new items."""
    row = conn.execute(
        f"SELECT 1 FROM agendas WHERE id = %s AND {_OPEN_COUNCIL_AGENDA_WHERE}",
        (agenda_id, final_category_names(conn)),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Selected target agenda is not available")


def _lock_accepted_item(conn: Conn, item_id: int | None) -> int | None:
    """Lock an accepted submission's item and return the agenda it is on now (None: backlog).

    Items can move after acceptance, so the finalized check applies to the current agenda.
    """
    row = conn.execute("SELECT agenda_id FROM agenda_items WHERE id = %s", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Submission is not linked to an agenda item")
    if row["agenda_id"] is not None:
        require_agenda_not_finalized(conn, row["agenda_id"], "Target agenda not found")
    locked = conn.execute("SELECT agenda_id FROM agenda_items WHERE id = %s FOR UPDATE", (item_id,)).fetchone()
    if not locked or locked["agenda_id"] != row["agenda_id"]:
        raise HTTPException(status_code=409, detail="The agenda item was moved; please retry")
    return row["agenda_id"]


def _require_open_for_files(sub: Row) -> None:
    """Refuse a new file for a proposal that was declined, or whose agenda item was removed since."""
    if sub["status"] == "declined":
        raise HTTPException(status_code=400, detail="Cannot attach files to a declined submission")
    if sub["status"] == "accepted" and sub["accepted_item_id"] is None:
        raise HTTPException(
            status_code=400,
            detail="The agenda item made from this proposal was removed, so it cannot take more files. Submit a new proposal.",
        )


def _email_submitter(
    conn: Conn, submitted_by: int | None, subject: str, body: str, *, link_path: str, request: Request | None
) -> None:
    """Tell the person who made a proposal, if their account still exists and has an address."""
    row = conn.execute("SELECT email FROM users WHERE id = %s", (submitted_by,)).fetchone()
    if row and (row["email"] or "").strip():
        send_direct_email([row["email"]], subject, body, link_path=link_path, request=request, conn=conn)


@router.get("/council/targets")
def list_council_target_agendas(_: dict = Depends(get_council_or_staff_user)):
    """Return minimal info (id, title, meeting_date) for open council agendas as submission targets."""
    sql = (
        "SELECT id, title, body, meeting_date "
        "FROM agendas "
        f"WHERE {_OPEN_COUNCIL_AGENDA_WHERE} "
        "ORDER BY meeting_date ASC NULLS LAST, id DESC"
    )
    with pool.connection() as conn:
        rows = conn.execute(sql, (final_category_names(conn),)).fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "body": r["body"],
            "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else None,
        }
        for r in rows
    ]


@router.get("/council/submissions")
def list_council_submissions(
    response: Response, limit: Limit = 200, offset: Offset = 0,
    user: dict = Depends(get_council_or_staff_user),
):
    """List council item submissions (own submissions for council, pending/recent for staff)."""
    with pool.connection() as conn:
        if has_permission(user, "agendas.manage"):
            found = submissions_to_review(conn, limit + 1, offset)
        else:
            found = own_submissions(conn, user["id"], limit + 1, offset)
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
_MAX_DOCS_PER_SUBMISSION = 10


@router.post("/council/submissions", status_code=201)
def create_council_submission(
    body: CouncilSubmissionIn,
    request: Request,
    user: dict = Depends(get_council_or_staff_user),
):
    """Submit a pending agenda item from a council member."""
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Item title is required")
    with pool.connection() as conn, conn.transaction():
        pending_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM council_submissions WHERE submitted_by = %s AND status = 'pending'",
            (user["id"],),
        ))[0]
        if int(pending_cnt or 0) >= _MAX_PENDING_SUBMISSIONS_PER_USER:
            raise HTTPException(status_code=429, detail="Pending council submission limit reached")
        if body.target_agenda_id is not None:
            _require_target_agenda_available(conn, body.target_agenda_id)
        row = insert_submission(conn, {
            "submitted_by": user["id"],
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
            f"[DocketHall] New Council Submission: {title}",
            f"{user['username']} submitted a proposed agenda item: {title}.",
            link_path="/app#council",
            request=request,
            conn=conn,
        )
        if proposer_email:
            send_direct_email(
                [proposer_email],
                f"[DocketHall] Agenda Item Proposal Received: {title}",
                f"Your proposed agenda item '{title}' has been submitted and is pending clerk review.",
                link_path="/app#council",
                request=request,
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


def _copy_submission_doc_object(src_key: str, prefix: str, filename: str) -> str:
    """Copy a submission attachment in object storage outside a DB transaction."""
    bucket = document_bucket()
    dst_key = tenant_object_key(f"{prefix}/{uuid.uuid4().hex[:12]}_{filename}")
    document_storage().copy_object(bucket, dst_key, CopySource(bucket, src_key))
    return dst_key


def _attach_submission_doc_to_item(
    conn: Conn,
    sub_doc_id: int,
    title: str,
    filename: str,
    content_type: str,
    size_bytes: int,
    sha256: str,
    dst_key: str,
    item_id: int,
    uploaded_by: int | None,
) -> int:
    """Insert an agenda_documents row for a pre-copied submission attachment and link agenda_doc_id."""
    doc_pos = returned_row(conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
        (item_id,),
    ))[0]
    drow = returned_row(conn.execute(
        "INSERT INTO agenda_documents "
        "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (item_id, doc_pos, title, filename, content_type, size_bytes, sha256, dst_key, uploaded_by),
    ))
    agenda_doc_id = drow["id"]
    conn.execute(
        "UPDATE council_submission_documents SET agenda_doc_id = %s WHERE id = %s",
        (agenda_doc_id, sub_doc_id),
    )
    return agenda_doc_id


@router.post("/council/submissions/{sub_id}/documents", status_code=201)
async def upload_council_submission_document(  # noqa: C901, PLR0915
    sub_id: int,
    request: Request,
    file: UploadFile = File(...),
    title: str = Form("", max_length=300),
    override_reason: str = Form("", max_length=500),
    user: dict = Depends(get_council_or_staff_user),
):
    """Attach a document to a council submission (requires staff approval if already accepted)."""
    require_not_demo_mode("Uploading council submission documents")
    data = await read_upload_limited(file, MAX_DOC_BYTES, "100 MB")
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    safe_name, content_type = validate_doc(file.filename or "document", data)
    doc_title = title.strip() or os.path.splitext(safe_name)[0].replace("_", " ").strip() or safe_name
    sha = hashlib.sha256(data).hexdigest()

    def _store() -> dict:  # noqa: C901, PLR0912
        with pool.connection() as conn:
            sub = conn.execute(
                "SELECT submitted_by, status, accepted_item_id FROM council_submissions WHERE id = %s",
                (sub_id,),
            ).fetchone()
            if not sub:
                raise HTTPException(status_code=404, detail="Submission not found")
            if not has_permission(user, "agendas.manage") and sub["submitted_by"] != user["id"]:
                raise HTTPException(status_code=403, detail="You may only attach files to your own submissions")
            _require_open_for_files(sub)
            approval_status = "pending" if (sub["status"] == "accepted" and not has_permission(user, "agendas.manage")) else "approved"
            attach_now = sub["status"] == "accepted" and approval_status == "approved" and bool(sub["accepted_item_id"])
            if attach_now:
                _lock_accepted_item(conn, sub["accepted_item_id"])
            is_pdf = content_type == "application/pdf"
            enforce = pdf_companions.enforce_pdf_upload_policy if is_pdf else pdf_companions.enforce_document_upload_policy
            check = enforce(conn, user, "agenda_document", 0, data, filename=safe_name, override_reason=override_reason)

        obj_key = tenant_object_key(f"submissions/{sub_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        with staged_object(
            document_storage(), document_bucket(), obj_key, io.BytesIO(data), length=len(data), content_type=content_type
        ):
            copied_dst_key: str | None = None
            if attach_now:
                copied_dst_key = _copy_submission_doc_object(obj_key, f"agendas/submissions/{sub_id}", safe_name)
            try:
                with pool.connection() as conn, conn.transaction():
                    sub_locked = lock_submission(conn, sub_id)
                    if not sub_locked:
                        raise HTTPException(status_code=404, detail="Submission not found")
                    _require_open_for_files(sub_locked)
                    doc_cnt = returned_row(conn.execute(
                        "SELECT COUNT(*) FROM council_submission_documents WHERE submission_id = %s",
                        (sub_id,),
                    ))[0]
                    if int(doc_cnt or 0) >= _MAX_DOCS_PER_SUBMISSION:
                        raise HTTPException(status_code=429, detail="Attachment limit reached for this submission")
                    attach_locked = sub_locked["status"] == "accepted" and approval_status == "approved" and bool(sub_locked["accepted_item_id"])
                    current_agenda_id = _lock_accepted_item(conn, sub_locked["accepted_item_id"]) if attach_locked else None
                    row = returned_row(conn.execute(
                        "INSERT INTO council_submission_documents "
                        "(submission_id, title, filename, content_type, size_bytes, sha256, object_key, "
                        " uploaded_by, uploaded_username, approval_status) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, created_at",
                        (
                            sub_id, doc_title, safe_name, content_type, len(data), sha, obj_key,
                            user["id"], user["username"], approval_status,
                        ),
                    ))

                    if attach_locked:
                        if not copied_dst_key:
                            raise HTTPException(status_code=409, detail="Submission state changed concurrently; please retry")
                        _attach_submission_doc_to_item(
                            conn, row["id"], doc_title, safe_name, content_type,
                            len(data), sha, copied_dst_key, sub_locked["accepted_item_id"], user["id"],
                        )
                        if current_agenda_id is not None:
                            touch_agenda(conn, current_agenda_id)
                    if approval_status == "pending":
                        send_notification_email(
                            "agendas_council_submission",
                            f"[DocketHall] File Waiting for Approval: {sub_locked['title']}",
                            f"{user['username']} added the file '{safe_name}' to the accepted proposal '{sub_locked['title']}'. "
                            "It is not on the agenda until staff approve it.",
                            link_path="/app#agendas/queue",
                            request=request,
                            conn=conn,
                        )

                    return {
                        "id": row["id"],
                        "title": doc_title,
                        "filename": safe_name,
                        "size_bytes": len(data),
                        "approval_status": approval_status,
                        "uploaded_username": user["username"],
                        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                        "upload_check": check,
                    }
            except Exception:
                if copied_dst_key:
                    remove_storage_objects([copied_dst_key])
                raise

    return await run_in_threadpool(_store)


@router.get("/council/submissions/{sub_id}/documents/{doc_id}/download")
def download_council_submission_document(sub_id: int, doc_id: int, user: dict = Depends(get_council_or_staff_user)):
    """The stored file, for agenda staff and the member who made the proposal."""
    with pool.connection() as conn:
        row = submission_document(conn, sub_id, doc_id)
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    if not has_permission(user, "agendas.manage") and row["submitted_by"] != user["id"]:
        raise HTTPException(status_code=403, detail="You may only open files on your own submissions")
    try:
        obj = document_storage().get_object(document_bucket(), row["object_key"])
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Document file not found") from exc

    head = obj.read(4096)
    declared = "text/plain" if row["content_type"].lower().startswith("text/markdown") else row["content_type"]
    media_type, disposition = safe_inline_media_type(head, declared)

    def stream():
        try:
            yield head
            yield from obj.stream(65536)
        finally:
            obj.close()
            obj.release_conn()

    safe_name = _SAFE_NAME_RE.sub("_", os.path.basename(row["filename"])).strip("._") or "document"
    return StreamingResponse(
        stream(),
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/council/submissions/{sub_id}/documents/{doc_id}")
def remove_council_submission_document(sub_id: int, doc_id: int, user: dict = Depends(get_council_or_staff_user)):
    """Take one file off a proposal that staff have not decided on yet."""
    require_not_demo_mode("Removing council submission documents")
    with pool.connection() as conn, conn.transaction():
        sub = lock_submission(conn, sub_id)
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found")
        if not has_permission(user, "agendas.manage") and sub["submitted_by"] != user["id"]:
            raise HTTPException(status_code=403, detail="You may only remove files from your own submissions")
        if sub["status"] != "pending":
            raise HTTPException(status_code=400, detail="Files can only be removed before staff decide on the proposal")
        removed = delete_submission_document(conn, sub_id, doc_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Document not found")
        record_audit(
            user["username"],
            "council_submission.document_removed",
            "council_submission_documents",
            doc_id,
            f"Removed '{removed['filename']}' from council submission #{sub_id}",
            conn=conn,
        )
    remove_storage_objects([removed["object_key"]])
    return {"status": "deleted"}


@router.post("/council/submissions/{sub_id}/documents/{doc_id}/approve")
def approve_council_submission_document(
    sub_id: int, doc_id: int, request: Request, user: dict = Depends(get_staff_user)
):
    """Approve a pending post-acceptance attachment and add it to the agenda item."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT sd.id, sd.title, sd.filename, sd.content_type, sd.size_bytes, sd.sha256, "
            "       sd.object_key, sd.uploaded_by, sd.approval_status, "
            "       s.accepted_item_id "
            "FROM council_submission_documents sd "
            "JOIN council_submissions s ON s.id = sd.submission_id "
            "WHERE sd.id = %s AND sd.submission_id = %s",
            (doc_id, sub_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Submission document not found")
        if row["approval_status"] != "pending":
            raise HTTPException(status_code=400, detail="Document is not pending approval")
        _lock_accepted_item(conn, row["accepted_item_id"])

    dst_key = _copy_submission_doc_object(row["object_key"], f"agendas/submissions/{sub_id}", row["filename"])
    try:
        with pool.connection() as conn, conn.transaction():
            locked = conn.execute(
                "SELECT sd.id, sd.title, sd.filename, sd.content_type, sd.size_bytes, sd.sha256, "
                "       sd.object_key, sd.uploaded_by, sd.approval_status, "
                "       s.accepted_item_id, s.submitted_by, s.title AS proposal "
                "FROM council_submission_documents sd "
                "JOIN council_submissions s ON s.id = sd.submission_id "
                "WHERE sd.id = %s AND sd.submission_id = %s FOR UPDATE OF sd",
                (doc_id, sub_id),
            ).fetchone()
            if not locked:
                raise HTTPException(status_code=404, detail="Submission document not found")
            if locked["approval_status"] != "pending":
                raise HTTPException(status_code=400, detail="Document is not pending approval")
            current_agenda_id = _lock_accepted_item(conn, locked["accepted_item_id"])
            agenda_doc_id = _attach_submission_doc_to_item(
                conn, locked["id"], locked["title"], locked["filename"], locked["content_type"], locked["size_bytes"], locked["sha256"], dst_key,
                locked["accepted_item_id"], locked["uploaded_by"],
            )
            conn.execute(
                "UPDATE council_submission_documents "
                "SET approval_status = 'approved', reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
                "WHERE id = %s",
                (user["id"], user["username"], doc_id),
            )
            if current_agenda_id is not None:
                touch_agenda(conn, current_agenda_id)
            destination = f"agenda #{current_agenda_id}" if current_agenda_id is not None else "a backlog item"
            record_audit(
                user["username"],
                "council_submission.document_approved",
                "council_submission_documents",
                doc_id,
                f"Approved submission document #{doc_id} onto {destination}",
                conn=conn,
            )
            _email_submitter(
                conn, locked["submitted_by"],
                f"[DocketHall] File Approved: {locked['proposal']}",
                f"The file '{locked['filename']}' was approved and added to your agenda item '{locked['proposal']}'.",
                link_path="/app#council", request=request,
            )
    except Exception:
        remove_storage_objects([dst_key])
        raise
    return {"status": "approved", "agenda_doc_id": agenda_doc_id}


@router.post("/council/submissions/{sub_id}/documents/{doc_id}/decline")
def decline_council_submission_document(
    sub_id: int, doc_id: int, request: Request, body: DeclineSubmissionIn | None = None, user: dict = Depends(get_staff_user)
):
    """Decline a pending post-acceptance attachment on a council submission."""
    note = body.review_note.strip() if body else ""
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT sd.approval_status, sd.filename, s.submitted_by, s.title AS proposal "
            "FROM council_submission_documents sd JOIN council_submissions s ON s.id = sd.submission_id "
            "WHERE sd.id = %s AND sd.submission_id = %s FOR UPDATE OF sd",
            (doc_id, sub_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Submission document not found")
        if row["approval_status"] != "pending":
            raise HTTPException(status_code=400, detail="Document is not pending approval")
        conn.execute(
            "UPDATE council_submission_documents "
            "SET approval_status = 'declined', review_note = %s, reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
            "WHERE id = %s",
            (note, user["id"], user["username"], doc_id),
        )
        record_audit(
            user["username"],
            "council_submission.document_declined",
            "council_submission_documents",
            doc_id,
            f"Declined submission document #{doc_id} (submission #{sub_id})",
            conn=conn,
        )
        _email_submitter(
            conn, row["submitted_by"],
            f"[DocketHall] File Declined: {row['proposal']}",
            f"The file '{row['filename']}' was not added to your agenda item '{row['proposal']}'."
            + (f"\n\nReason: {note}" if note else " Ask the clerk if you need to know why."),
            link_path="/app#council", request=request,
        )
    return {"status": "declined"}


def accept_submission(  # noqa: C901, PLR0912, PLR0915
    sub_id: int,
    body: AcceptSubmissionIn,
    user: dict,
    *,
    request: Request | None = None,
) -> dict:
    """Put a pending submission on an agenda."""
    with pool.connection() as conn:
        sub_pre = conn.execute(
            "SELECT status FROM council_submissions WHERE id = %s",
            (sub_id,),
        ).fetchone()
        if not sub_pre:
            raise HTTPException(status_code=404, detail="Submission not found")
        if sub_pre["status"] != "pending":
            raise HTTPException(status_code=400, detail="Submission has already been reviewed")
        sub_docs_pre = conn.execute(
            "SELECT id, filename, object_key "
            "FROM council_submission_documents "
            "WHERE submission_id = %s AND approval_status != 'declined' ORDER BY id ASC",
            (sub_id,),
        ).fetchall()

    copied_keys: dict[int, str] = {}
    try:
        for sd in sub_docs_pre:
            copied_keys[sd["id"]] = _copy_submission_doc_object(
                sd["object_key"], f"agendas/submissions/{sub_id}", sd["filename"]
            )

        with pool.connection() as conn, conn.transaction():
            sub = conn.execute(
                "SELECT id, title, description, section, recommended_motion, fiscal_impact, "
                "       target_date, status, submitted_by "
                "FROM council_submissions WHERE id = %s FOR UPDATE",
                (sub_id,),
            ).fetchone()
            if not sub:
                raise HTTPException(status_code=404, detail="Submission not found")
            if sub["status"] != "pending":
                raise HTTPException(status_code=400, detail="Submission has already been reviewed")

            agenda_id = body.agenda_id
            if agenda_id is None:
                new_title = (body.new_agenda_title or "").strip()
                if not new_title:
                    raise HTTPException(
                        status_code=400,
                        detail="Select an existing agenda or provide a title for a new agenda",
                    )
                prefs = load_preferences(conn)
                council_body = next(
                    (b for b in prefs["bodies"] if "council" in b.lower()),
                    prefs["bodies"][0] if prefs["bodies"] else "City Council",
                )
                default_status = (
                    prefs["categories"][0]["name"] if prefs.get("categories") else "In-Progress Agendas"
                )
                mdate = body.new_agenda_date or sub["target_date"]
                arow = returned_row(conn.execute(
                    "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, created_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                    (new_title, council_body, mdate, prefs["meeting_time"], default_status, user["id"]),
                ))
                agenda_id = arow["id"]
                log_agenda_event(conn, agenda_id, "created", user["username"], "From council submission")
            else:
                require_agenda_not_finalized(conn, agenda_id, "Target agenda not found")
                require_minutes_editable(conn, agenda_id, user)

            pos = next_item_position(conn, agenda_id, sub["section"])
            submitter = submitter_name(conn, sub["submitted_by"])
            presenter = account_name(submitter["first_name"], submitter["last_name"]) if submitter else ""
            irow = returned_row(conn.execute(
                "INSERT INTO agenda_items "
                "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (agenda_id, pos, sub["title"], sub["description"], sub["section"], presenter, sub["recommended_motion"], sub["fiscal_impact"]),
            ))
            item_id = irow["id"]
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
                _attach_submission_doc_to_item(
                    conn, sd["id"], sd["title"], sd["filename"], sd["content_type"], sd["size_bytes"], sd["sha256"], dst_key,
                    item_id, sd["uploaded_by"],
                )
                conn.execute(
                    "UPDATE council_submission_documents "
                    "SET approval_status = 'approved', reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
                    "WHERE id = %s",
                    (user["id"], user["username"], sd["id"]),
                )
            touch_agenda(conn, agenda_id)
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
            _email_submitter(
                conn, sub["submitted_by"],
                f"[DocketHall] Agenda Item Proposal Accepted: {sub['title']}",
                f"Your proposed agenda item '{sub['title']}' has been accepted onto an agenda by {user['username']}.",
                link_path=f"/app#agendas/{agenda_id}", request=request,
            )
    except Exception:
        if copied_keys:
            remove_storage_objects(list(copied_keys.values()))
        raise
    # A file that its owner removed while the copies were made
    remove_storage_objects([key for doc_id, key in copied_keys.items() if doc_id not in {sd["id"] for sd in sub_docs}])
    return {"status": "accepted", "agenda_id": agenda_id, "item_id": item_id}


@router.post("/council/submissions/{sub_id}/accept")
def accept_council_submission(
    sub_id: int, body: AcceptSubmissionIn, request: Request, user: dict = Depends(get_staff_user)
):
    """Accept a pending council submission onto an existing or newly created agenda."""
    return accept_submission(sub_id, body, user, request=request)


def decline_submission(sub_id: int, body: DeclineSubmissionIn, user: dict, *, request: Request | None = None) -> dict:
    """Decline a pending submission and tell its author."""
    with pool.connection() as conn, conn.transaction():
        sub = conn.execute(
            "SELECT status, title, submitted_by FROM council_submissions WHERE id = %s FOR UPDATE", (sub_id,)
        ).fetchone()
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found")
        if sub["status"] != "pending":
            raise HTTPException(status_code=400, detail="Submission has already been reviewed")
        note = body.review_note.strip()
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
        if note:
            msg += f"\n\nReview note: {note}"
        _email_submitter(
            conn, sub["submitted_by"], f"[DocketHall] Agenda Item Proposal Declined: {sub['title']}", msg,
            link_path="/app#council", request=request,
        )
    return {"status": "declined"}


@router.post("/council/submissions/{sub_id}/decline")
def decline_council_submission(
    sub_id: int, body: DeclineSubmissionIn, request: Request, user: dict = Depends(get_staff_user)
):
    """Decline a pending council submission."""
    return decline_submission(sub_id, body, user, request=request)


@router.patch("/council/submissions/{sub_id}")
def update_council_submission(
    sub_id: int,
    body: CouncilSubmissionPatch,
    user: dict = Depends(get_council_or_staff_user),
):
    """Edit a pending council submission before it is accepted onto an agenda. Omitted fields are kept."""
    sent = body.model_fields_set
    if "title" in sent and not (body.title or "").strip():
        raise HTTPException(status_code=400, detail="Item title is required")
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
            _require_target_agenda_available(conn, values["target_agenda_id"])
        update_submission(conn, sub_id, {name: values[name] for name in fields})
    return {
        "id": sub_id,
        **values,
        "target_date": values["target_date"].isoformat() if values["target_date"] else None,
        "status": "pending",
    }


@router.delete("/council/submissions/{sub_id}")
def delete_council_submission(sub_id: int, user: dict = Depends(get_council_or_staff_user)):
    """Delete a pending council submission and its object storage attachments."""
    require_not_demo_mode("Deleting council submissions")
    with pool.connection() as conn, conn.transaction():
        sub = conn.execute(
            "SELECT submitted_by, status FROM council_submissions WHERE id = %s FOR UPDATE",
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
        conn.execute("DELETE FROM council_submissions WHERE id = %s", (sub_id,))
        record_audit(
            user["username"],
            "council_submission.deleted",
            "council_submissions",
            sub_id,
            f"Deleted pending council submission #{sub_id} ({len(keys)} attachment(s))",
            conn=conn,
        )
    remove_storage_objects(keys)
    return {"status": "deleted"}
