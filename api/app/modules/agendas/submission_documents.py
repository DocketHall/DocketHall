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

"""Files attached to a council member's proposal, and staff approval of those added after it was accepted."""
from dataclasses import dataclass
import hashlib
import io
import os
from typing import Any
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ...registry.file_use import remove_unused_files
from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...db import pool
from ...messages.mail import send_notification_email
from ...pdf_accessibility import companions as pdf_companions
from ...db.rows import Conn, Row, returned_row
from ...storage import (
    AGENDA_FILE,
    document_bucket,
    document_storage,
    read_upload,
    remove_storage_objects,
    safe_inline_media_type,
    staged_object,
)
from ...tenancy import tenant_object_key
from .helpers import get_council_or_staff_user, get_staff_user, touch_agenda, validate_doc
from .queries import delete_submission_document, lock_submission, submission_document
from .schema import _SAFE_NAME_RE
from .scheduled import require_ready_if_scheduled
from .submission_rules import (
    DeclineSubmissionIn,
    attach_submission_doc_to_item,
    copy_submission_doc_object,
    email_submitter,
    lock_accepted_item,
    require_open_for_files,
)
from .staff_answers import (
    SubmissionDocumentApprovedOut, SubmissionDeclinedOut, SubmissionStatusOut, SubmittedDocumentOut,
)


router = APIRouter()

_MAX_DOCS_PER_SUBMISSION = 10


@dataclass(frozen=True)
class _Attachment:
    """A file sent for a proposal, after it was checked."""

    data: bytes
    filename: str
    content_type: str
    title: str
    sha256: str


def _check_attachment(sub_id: int, file: _Attachment, user: dict) -> tuple[str, bool, dict[str, Any] | None]:
    """Before the file is stored: may this person add it? Returns its approval status, whether it goes onto the
    agenda item now, and the result of the upload check."""
    with pool.connection() as conn:
        sub = conn.execute(
            "SELECT submitted_by, status, accepted_item_id FROM council_submissions WHERE id = %s",
            (sub_id,),
        ).fetchone()
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found")
        if not has_permission(user, "agendas.manage") and sub["submitted_by"] != user["id"]:
            raise HTTPException(status_code=403, detail="You may only attach files to your own submissions")
        require_open_for_files(sub)
        approval_status = "pending" if (sub["status"] == "accepted" and not has_permission(user, "agendas.manage")) else "approved"
        attach_now = sub["status"] == "accepted" and approval_status == "approved" and bool(sub["accepted_item_id"])
        if attach_now:
            lock_accepted_item(conn, sub["accepted_item_id"])
        is_pdf = file.content_type == "application/pdf"
        enforce = pdf_companions.enforce_pdf_upload_policy if is_pdf else pdf_companions.enforce_document_upload_policy
        check = enforce(conn, user, "agenda_document", 0, file.data, filename=file.filename)
    return approval_status, attach_now, check


def _require_room(conn: Conn, sub_id: int) -> None:
    doc_cnt = returned_row(conn.execute(
        "SELECT COUNT(*) FROM council_submission_documents WHERE submission_id = %s",
        (sub_id,),
    ))[0]
    if int(doc_cnt or 0) >= _MAX_DOCS_PER_SUBMISSION:
        raise HTTPException(status_code=429, detail="Attachment limit reached for this submission")


def _insert_attachment(
    conn: Conn, sub_id: int, file: _Attachment, obj_key: str, approval_status: str, user: dict
) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO council_submission_documents "
        "(submission_id, title, filename, content_type, size_bytes, sha256, object_key, "
        " uploaded_by, uploaded_username, approval_status) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, created_at",
        (
            sub_id, file.title, file.filename, file.content_type, len(file.data), file.sha256, obj_key,
            user["id"], user["username"], approval_status,
        ),
    ))


def _record_attachment(
    conn: Conn,
    sub_id: int,
    file: _Attachment,
    obj_key: str,
    approval_status: str,
    copied_dst_key: str | None,
    user: dict,
) -> Row:
    """With the proposal locked: save the file's row, put it on the agenda item or ask staff to approve it."""
    sub_locked = lock_submission(conn, sub_id)
    if not sub_locked:
        raise HTTPException(status_code=404, detail="Submission not found")
    require_open_for_files(sub_locked)
    _require_room(conn, sub_id)
    attach_locked = sub_locked["status"] == "accepted" and approval_status == "approved" and bool(sub_locked["accepted_item_id"])
    current_agenda_id = lock_accepted_item(conn, sub_locked["accepted_item_id"]) if attach_locked else None
    row = _insert_attachment(conn, sub_id, file, obj_key, approval_status, user)
    if attach_locked:
        if not copied_dst_key:
            raise HTTPException(status_code=409, detail="Submission state changed concurrently; please retry")
        attach_submission_doc_to_item(
            conn, row["id"], file.title, file.filename, file.content_type,
            len(file.data), file.sha256, copied_dst_key, sub_locked["accepted_item_id"], user["id"],
        )
        if current_agenda_id is not None:
            require_ready_if_scheduled(conn, current_agenda_id, user, [sub_locked["accepted_item_id"]])
            touch_agenda(conn, current_agenda_id)
    if approval_status == "pending":
        send_notification_email(
            "agendas_council_submission",
            f"File Waiting for Approval: {sub_locked['title']}",
            f"{user['username']} added the file '{file.filename}' to the accepted proposal '{sub_locked['title']}'. "
            "It is not on the agenda until staff approve it.",
            link_path="/app#agendas/queue",
            conn=conn,
            actor=user["username"],
        )
    return row


def _store_attachment(sub_id: int, file: _Attachment, user: dict) -> dict:
    approval_status, attach_now, check = _check_attachment(sub_id, file, user)
    obj_key = tenant_object_key(f"submissions/{sub_id}/{uuid.uuid4().hex[:12]}_{file.filename}")
    with staged_object(
        document_storage(), document_bucket(), obj_key, io.BytesIO(file.data), length=len(file.data),
        content_type=file.content_type,
    ):
        copied_dst_key: str | None = None
        if attach_now:
            copied_dst_key = copy_submission_doc_object(obj_key, f"agendas/submissions/{sub_id}", file.filename)
        try:
            with pool.connection() as conn, conn.transaction():
                row = _record_attachment(
                    conn, sub_id, file, obj_key, approval_status, copied_dst_key, user
                )
                pdf_companions.record_override(conn, user, "council_submission_document", row["id"], check)
                return {
                    "id": row["id"],
                    "title": file.title,
                    "filename": file.filename,
                    "size_bytes": len(file.data),
                    "approval_status": approval_status,
                    "uploaded_username": user["username"],
                    "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                    "upload_check": check,
                }
        except Exception:
            if copied_dst_key:
                remove_storage_objects([copied_dst_key])
            raise


@router.post(
    "/council/submissions/{sub_id}/documents", status_code=201,
    response_model=SubmittedDocumentOut, response_model_exclude_unset=True,
)
async def upload_council_submission_document(
    sub_id: int,
    file: UploadFile = File(...),
    title: str = Form("", max_length=300),
    user: dict = Depends(get_council_or_staff_user),
):
    """Attach a document to a council submission (requires staff approval if already accepted)."""
    require_not_demo_mode("Uploading council submission documents")
    data = await read_upload(file, AGENDA_FILE)
    safe_name, content_type = await run_in_threadpool(validate_doc, file.filename or "document", data)
    doc_title = title.strip() or os.path.splitext(safe_name)[0].replace("_", " ").strip() or safe_name
    attachment = _Attachment(data, safe_name, content_type, doc_title, hashlib.sha256(data).hexdigest())
    return await run_in_threadpool(_store_attachment, sub_id, attachment, user)


@router.get("/council/submissions/{sub_id}/documents/{doc_id}/download", response_class=Response)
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


@router.delete(
    "/council/submissions/{sub_id}/documents/{doc_id}",
    response_model=SubmissionStatusOut, response_model_exclude_unset=True,
)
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
        ask_to_delete(f"the file {removed['filename']}")
        record_audit(
            user["username"],
            "council_submission.document_removed",
            "council_submission_documents",
            doc_id,
            f"Removed '{removed['filename']}' from council submission #{sub_id}",
            conn=conn,
        )
    remove_unused_files([removed["object_key"]])
    return {"status": "deleted"}


@router.post(
    "/council/submissions/{sub_id}/documents/{doc_id}/approve",
    response_model=SubmissionDocumentApprovedOut, response_model_exclude_unset=True,
)
def approve_council_submission_document(
    sub_id: int, doc_id: int, user: dict = Depends(get_staff_user)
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
        lock_accepted_item(conn, row["accepted_item_id"])

    dst_key = copy_submission_doc_object(row["object_key"], f"agendas/submissions/{sub_id}", row["filename"])
    try:
        with pool.connection() as conn, conn.transaction():
            locked = conn.execute(
                "SELECT sd.id, sd.title, sd.filename, sd.content_type, sd.size_bytes, sd.sha256, "
                "       sd.object_key, sd.uploaded_by, sd.approval_status, "
                "       s.accepted_item_id, s.submitted_by, s.title AS proposal "
                "FROM council_submission_documents sd "
                "JOIN council_submissions s ON s.id = sd.submission_id "
                "WHERE sd.id = %s AND sd.submission_id = %s FOR UPDATE OF sd",  # harmless: found under this proposal above, and a file never moves
                (doc_id, sub_id),
            ).fetchone()
            if not locked:
                raise HTTPException(status_code=404, detail="Submission document not found")
            if locked["approval_status"] != "pending":
                raise HTTPException(status_code=400, detail="Document is not pending approval")
            current_agenda_id = lock_accepted_item(conn, locked["accepted_item_id"])
            agenda_doc_id = attach_submission_doc_to_item(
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
                require_ready_if_scheduled(conn, current_agenda_id, user, [locked["accepted_item_id"]])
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
            told = email_submitter(
                conn, locked["submitted_by"],
                f"File Approved: {locked['proposal']}",
                f"The file '{locked['filename']}' was approved and added to your agenda item '{locked['proposal']}'.",
                link_path="/app#council",
            )
    except Exception:
        remove_storage_objects([dst_key])
        raise
    return {"status": "approved", "agenda_doc_id": agenda_doc_id, "told": told}


@router.post(
    "/council/submissions/{sub_id}/documents/{doc_id}/decline",
    response_model=SubmissionDeclinedOut, response_model_exclude_unset=True,
)
def decline_council_submission_document(
    sub_id: int, doc_id: int, body: DeclineSubmissionIn | None = None, user: dict = Depends(get_staff_user)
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
        told = email_submitter(
            conn, row["submitted_by"],
            f"File Declined: {row['proposal']}",
            f"The file '{row['filename']}' was not added to your agenda item '{row['proposal']}'."
            + (f"\n\nReason: {note}" if note else " Ask the clerk if you need to know why."),
            link_path="/app#council",
        )
    return {"status": "declined", "told": told}
