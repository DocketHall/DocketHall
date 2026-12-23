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

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..db import pool
from ..mail import send_direct_email, send_notification_email
from ..storage import staged_object
from ..tenancy import tenant_object_key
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
from .schema import (
    CopySource,
    MAX_DOC_BYTES,
    document_bucket,
    read_upload_limited,
    remove_storage_objects,
    document_storage,
)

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


def _require_target_agenda_available(conn, agenda_id: int) -> None:
    """Raise 400 unless the agenda is a council agenda that is still open for new items."""
    row = conn.execute(
        f"SELECT 1 FROM agendas WHERE id = %s AND {_OPEN_COUNCIL_AGENDA_WHERE}",
        (agenda_id, final_category_names(conn)),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Selected target agenda is not available")


def _lock_accepted_item(conn, item_id: int | None) -> int | None:
    """Lock an accepted submission's item and return the agenda it is on now (None: backlog).

    Items can move after acceptance, so the finalized check applies to the current agenda.
    """
    row = conn.execute("SELECT agenda_id FROM agenda_items WHERE id = %s", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Submission is not linked to an agenda item")
    if row[0] is not None:
        require_agenda_not_finalized(conn, row[0], "Target agenda not found")
    locked = conn.execute("SELECT agenda_id FROM agenda_items WHERE id = %s FOR UPDATE", (item_id,)).fetchone()
    if not locked or locked[0] != row[0]:
        raise HTTPException(status_code=409, detail="The agenda item was moved; please retry")
    return row[0]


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
            "id": r[0],
            "title": r[1],
            "body": r[2],
            "meeting_date": r[3].isoformat() if r[3] else None,
        }
        for r in rows
    ]


@router.get("/council/submissions")
def list_council_submissions(user: dict = Depends(get_council_or_staff_user)):
    """List council item submissions (own submissions for council, pending/recent for staff)."""
    sql = (
        "SELECT s.id, s.submitted_username, s.title, s.description, s.section, "
        "       s.recommended_motion, s.fiscal_impact, s.target_date, s.target_note, "
        "       s.status, s.accepted_agenda_id, a.title AS accepted_agenda_title, "
        "       a.meeting_date AS accepted_agenda_date, s.reviewed_username, "
        "       s.review_note, s.created_at, s.reviewed_at, "
        "       s.target_agenda_id, ta.title AS target_agenda_title, "
        "       ta.meeting_date AS target_agenda_date "
        "FROM council_submissions s "
        "LEFT JOIN agendas a ON a.id = s.accepted_agenda_id "
        "LEFT JOIN agendas ta ON ta.id = s.target_agenda_id "
    )
    params: list = []
    if not has_permission(user, "agendas.manage"):
        sql += "WHERE s.submitted_by = %s "
        params.append(user["id"])
    else:
        sql += (
            "WHERE s.status = 'pending' "
            "   OR EXISTS (SELECT 1 FROM council_submission_documents sd "
            "              WHERE sd.submission_id = s.id AND sd.approval_status = 'pending') "
        )
    sql += "ORDER BY s.created_at DESC, s.id DESC LIMIT 200"

    with pool.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
        sub_ids = [r[0] for r in rows]
        docs_by_sub: dict[int, list[dict]] = {sid: [] for sid in sub_ids}
        if sub_ids:
            doc_rows = conn.execute(
                "SELECT id, submission_id, title, filename, size_bytes, approval_status, "
                "       uploaded_username, created_at "
                "FROM council_submission_documents "
                "WHERE submission_id = ANY(%s) ORDER BY id ASC",
                (sub_ids,),
            ).fetchall()
            for dr in doc_rows:
                docs_by_sub[dr[1]].append({
                    "id": dr[0],
                    "title": dr[2],
                    "filename": dr[3],
                    "size_bytes": dr[4],
                    "approval_status": dr[5],
                    "uploaded_username": dr[6],
                    "created_at": dr[7].isoformat() if dr[7] else None,
                })
    return [
        {
            "id": r[0],
            "submitted_username": r[1],
            "title": r[2],
            "description": r[3],
            "section": r[4],
            "recommended_motion": r[5],
            "fiscal_impact": r[6],
            "target_date": r[7].isoformat() if r[7] else None,
            "target_note": r[8],
            "status": r[9],
            "accepted_agenda_id": r[10],
            "accepted_agenda_title": r[11],
            "accepted_agenda_date": r[12].isoformat() if r[12] else None,
            "reviewed_username": r[13],
            "review_note": r[14],
            "created_at": r[15].isoformat() if r[15] else None,
            "reviewed_at": r[16].isoformat() if r[16] else None,
            "target_agenda_id": r[17],
            "target_agenda_title": r[18],
            "target_agenda_date": r[19].isoformat() if r[19] else None,
            "documents": docs_by_sub.get(r[0], []),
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
        pending_cnt = conn.execute(
            "SELECT COUNT(*) FROM council_submissions WHERE submitted_by = %s AND status = 'pending'",
            (user["id"],),
        ).fetchone()[0]
        if int(pending_cnt or 0) >= _MAX_PENDING_SUBMISSIONS_PER_USER:
            raise HTTPException(status_code=429, detail="Pending council submission limit reached")
        if body.target_agenda_id is not None:
            _require_target_agenda_available(conn, body.target_agenda_id)
        row = conn.execute(
            "INSERT INTO council_submissions "
            "(submitted_by, submitted_username, title, description, section, "
            " recommended_motion, fiscal_impact, target_agenda_id, target_date, target_note, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending') "
            "RETURNING id, created_at",
            (
                user["id"],
                user["username"],
                title,
                body.description.strip(),
                body.section.strip(),
                body.recommended_motion.strip(),
                body.fiscal_impact.strip(),
                body.target_agenda_id,
                body.target_date,
                body.target_note.strip(),
            ),
        ).fetchone()
        proposer_email = (user.get("email") or "").strip()
        if not proposer_email and user.get("id"):
            erow = conn.execute("SELECT email FROM users WHERE id = %s", (user["id"],)).fetchone()
            proposer_email = (erow[0] or "").strip() if erow else ""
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
        "id": row[0],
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
        "created_at": row[1].isoformat() if row[1] else None,
    }


def _copy_submission_doc_object(src_key: str, prefix: str, filename: str) -> str:
    """Copy a submission attachment in object storage outside a DB transaction."""
    bucket = document_bucket()
    dst_key = tenant_object_key(f"{prefix}/{uuid.uuid4().hex[:12]}_{filename}")
    document_storage().copy_object(bucket, dst_key, CopySource(bucket, src_key))
    return dst_key


def _attach_submission_doc_to_item(
    conn,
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
    doc_pos = conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
        (item_id,),
    ).fetchone()[0]
    drow = conn.execute(
        "INSERT INTO agenda_documents "
        "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (item_id, doc_pos, title, filename, content_type, size_bytes, sha256, dst_key, uploaded_by),
    ).fetchone()
    agenda_doc_id = drow[0]
    conn.execute(
        "UPDATE council_submission_documents SET agenda_doc_id = %s WHERE id = %s",
        (agenda_doc_id, sub_doc_id),
    )
    return agenda_doc_id


@router.post("/council/submissions/{sub_id}/documents", status_code=201)
async def upload_council_submission_document(  # noqa: C901, PLR0915
    sub_id: int,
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
                "SELECT submitted_by, status, accepted_agenda_id, accepted_item_id FROM council_submissions WHERE id = %s",
                (sub_id,),
            ).fetchone()
            if not sub:
                raise HTTPException(status_code=404, detail="Submission not found")
            if not has_permission(user, "agendas.manage") and sub[0] != user["id"]:
                raise HTTPException(status_code=403, detail="You may only attach files to your own submissions")
            if sub[1] == "declined":
                raise HTTPException(status_code=400, detail="Cannot attach files to a declined submission")
            approval_status = "pending" if (sub[1] == "accepted" and not has_permission(user, "agendas.manage")) else "approved"
            attach_now = sub[1] == "accepted" and approval_status == "approved" and bool(sub[3])
            if attach_now:
                _lock_accepted_item(conn, sub[3])
            if content_type == "application/pdf":
                # Imported here: at the top it loops through a package __init__.
                from ..pdf.companions import enforce_pdf_upload_policy
                enforce_pdf_upload_policy(
                    conn, user, "agenda_document", sub_id, data,
                    filename=safe_name, override_reason=override_reason,
                )

        obj_key = tenant_object_key(f"submissions/{sub_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        with staged_object(
            document_storage(), document_bucket(), obj_key, io.BytesIO(data), length=len(data), content_type=content_type
        ):
            copied_dst_key: str | None = None
            if attach_now:
                copied_dst_key = _copy_submission_doc_object(obj_key, f"agendas/submissions/{sub_id}", safe_name)
            try:
                with pool.connection() as conn, conn.transaction():
                    sub_locked = conn.execute(
                        "SELECT submitted_by, status, accepted_agenda_id, accepted_item_id "
                        "FROM council_submissions WHERE id = %s FOR UPDATE",
                        (sub_id,),
                    ).fetchone()
                    if not sub_locked:
                        raise HTTPException(status_code=404, detail="Submission not found")
                    if sub_locked[1] == "declined":
                        raise HTTPException(status_code=400, detail="Cannot attach files to a declined submission")
                    doc_cnt = conn.execute(
                        "SELECT COUNT(*) FROM council_submission_documents WHERE submission_id = %s",
                        (sub_id,),
                    ).fetchone()[0]
                    if int(doc_cnt or 0) >= _MAX_DOCS_PER_SUBMISSION:
                        raise HTTPException(status_code=429, detail="Attachment limit reached for this submission")
                    attach_locked = sub_locked[1] == "accepted" and approval_status == "approved" and bool(sub_locked[3])
                    current_agenda_id = _lock_accepted_item(conn, sub_locked[3]) if attach_locked else None
                    row = conn.execute(
                        "INSERT INTO council_submission_documents "
                        "(submission_id, title, filename, content_type, size_bytes, sha256, object_key, "
                        " uploaded_by, uploaded_username, approval_status) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, created_at",
                        (
                            sub_id, doc_title, safe_name, content_type, len(data), sha, obj_key,
                            user["id"], user["username"], approval_status,
                        ),
                    ).fetchone()

                    if attach_locked:
                        if not copied_dst_key:
                            raise HTTPException(status_code=409, detail="Submission state changed concurrently; please retry")
                        _attach_submission_doc_to_item(
                            conn, row[0], doc_title, safe_name, content_type,
                            len(data), sha, copied_dst_key, sub_locked[3], user["id"],
                        )
                        if current_agenda_id is not None:
                            touch_agenda(conn, current_agenda_id)

                    return {
                        "id": row[0],
                        "title": doc_title,
                        "filename": safe_name,
                        "size_bytes": len(data),
                        "approval_status": approval_status,
                        "uploaded_username": user["username"],
                        "created_at": row[1].isoformat() if row[1] else None,
                    }
            except Exception:
                if copied_dst_key:
                    remove_storage_objects([copied_dst_key])
                raise

    return await run_in_threadpool(_store)


@router.post("/council/submissions/{sub_id}/documents/{doc_id}/approve")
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
        if row[8] != "pending":
            raise HTTPException(status_code=400, detail="Document is not pending approval")
        _lock_accepted_item(conn, row[9])

    dst_key = _copy_submission_doc_object(row[6], f"agendas/submissions/{sub_id}", row[2])
    try:
        with pool.connection() as conn, conn.transaction():
            locked = conn.execute(
                "SELECT sd.id, sd.title, sd.filename, sd.content_type, sd.size_bytes, sd.sha256, "
                "       sd.object_key, sd.uploaded_by, sd.approval_status, "
                "       s.accepted_item_id "
                "FROM council_submission_documents sd "
                "JOIN council_submissions s ON s.id = sd.submission_id "
                "WHERE sd.id = %s AND sd.submission_id = %s FOR UPDATE OF sd",
                (doc_id, sub_id),
            ).fetchone()
            if not locked:
                raise HTTPException(status_code=404, detail="Submission document not found")
            if locked[8] != "pending":
                raise HTTPException(status_code=400, detail="Document is not pending approval")
            current_agenda_id = _lock_accepted_item(conn, locked[9])
            agenda_doc_id = _attach_submission_doc_to_item(
                conn, locked[0], locked[1], locked[2], locked[3], locked[4], locked[5], dst_key,
                locked[9], locked[7],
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
    except Exception:
        remove_storage_objects([dst_key])
        raise
    return {"status": "approved", "agenda_doc_id": agenda_doc_id}


@router.post("/council/submissions/{sub_id}/documents/{doc_id}/decline")
def decline_council_submission_document(
    sub_id: int, doc_id: int, user: dict = Depends(get_staff_user)
):
    """Decline a pending post-acceptance attachment on a council submission."""
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT approval_status FROM council_submission_documents "
            "WHERE id = %s AND submission_id = %s FOR UPDATE",
            (doc_id, sub_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Submission document not found")
        if row[0] != "pending":
            raise HTTPException(status_code=400, detail="Document is not pending approval")
        conn.execute(
            "UPDATE council_submission_documents "
            "SET approval_status = 'declined', reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
            "WHERE id = %s",
            (user["id"], user["username"], doc_id),
        )
        record_audit(
            user["username"],
            "council_submission.document_declined",
            "council_submission_documents",
            doc_id,
            f"Declined submission document #{doc_id} (submission #{sub_id})",
            conn=conn,
        )
    return {"status": "declined"}


@router.post("/council/submissions/{sub_id}/accept")
def accept_council_submission(  # noqa: C901, PLR0912, PLR0915
    sub_id: int, body: AcceptSubmissionIn, request: Request, user: dict = Depends(get_staff_user)
):
    """Accept a pending council submission onto an existing or newly created agenda."""
    with pool.connection() as conn:
        sub_pre = conn.execute(
            "SELECT status FROM council_submissions WHERE id = %s",
            (sub_id,),
        ).fetchone()
        if not sub_pre:
            raise HTTPException(status_code=404, detail="Submission not found")
        if sub_pre[0] != "pending":
            raise HTTPException(status_code=400, detail="Submission has already been reviewed")
        sub_docs_pre = conn.execute(
            "SELECT id, filename, object_key "
            "FROM council_submission_documents "
            "WHERE submission_id = %s AND approval_status != 'declined' ORDER BY id ASC",
            (sub_id,),
        ).fetchall()

    copied_keys: dict[int, str] = {}
    try:
        for sd_id, sd_fname, sd_obj_key in sub_docs_pre:
            copied_keys[sd_id] = _copy_submission_doc_object(sd_obj_key, f"agendas/submissions/{sub_id}", sd_fname)

        with pool.connection() as conn, conn.transaction():
            sub = conn.execute(
                "SELECT id, title, description, section, recommended_motion, fiscal_impact, "
                "       target_date, submitted_username, status, submitted_by "
                "FROM council_submissions WHERE id = %s FOR UPDATE",
                (sub_id,),
            ).fetchone()
            if not sub:
                raise HTTPException(status_code=404, detail="Submission not found")
            if sub[8] != "pending":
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
                mdate = body.new_agenda_date or sub[6]
                arow = conn.execute(
                    "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, created_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                    (new_title, council_body, mdate, prefs["meeting_time"], default_status, user["id"]),
                ).fetchone()
                agenda_id = arow[0]
                log_agenda_event(conn, agenda_id, "created", user["username"], "From council submission")
            else:
                require_agenda_not_finalized(conn, agenda_id, "Target agenda not found")
                require_minutes_editable(conn, agenda_id, user)

            pos = next_item_position(conn, agenda_id, sub[3])
            irow = conn.execute(
                "INSERT INTO agenda_items "
                "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (agenda_id, pos, sub[1], sub[2], sub[3], sub[7], sub[4], sub[5]),
            ).fetchone()
            item_id = irow[0]
            sub_docs = conn.execute(
                "SELECT id, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by "
                "FROM council_submission_documents "
                "WHERE submission_id = %s AND approval_status != 'declined' ORDER BY id ASC",
                (sub_id,),
            ).fetchall()
            for sd in sub_docs:
                dst_key = copied_keys.get(sd[0])
                if not dst_key:
                    raise HTTPException(status_code=409, detail="Submission attachments changed concurrently; please retry")
                _attach_submission_doc_to_item(
                    conn, sd[0], sd[1], sd[2], sd[3], sd[4], sd[5], dst_key,
                    item_id, sd[7],
                )
                conn.execute(
                    "UPDATE council_submission_documents "
                    "SET approval_status = 'approved', reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
                    "WHERE id = %s",
                    (user["id"], user["username"], sd[0]),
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
                f"Accepted submission '{sub[1]}' onto agenda #{agenda_id} (item #{item_id})",
                conn=conn,
            )
            proposer_email = ""
            if sub[9]:
                erow = conn.execute("SELECT email FROM users WHERE id = %s", (sub[9],)).fetchone()
                proposer_email = (erow[0] or "").strip() if erow else ""
            if proposer_email:
                send_direct_email(
                    [proposer_email],
                    f"[DocketHall] Agenda Item Proposal Accepted: {sub[1]}",
                    f"Your proposed agenda item '{sub[1]}' has been accepted onto an agenda by {user['username']}.",
                    link_path=f"/app#agendas/{agenda_id}",
                    request=request,
                    conn=conn,
                )
    except Exception:
        if copied_keys:
            remove_storage_objects(list(copied_keys.values()))
        raise
    return {"status": "accepted", "agenda_id": agenda_id, "item_id": item_id}


@router.post("/council/submissions/{sub_id}/decline")
def decline_council_submission(
    sub_id: int, body: DeclineSubmissionIn, request: Request, user: dict = Depends(get_staff_user)
):
    """Decline a pending council submission."""
    with pool.connection() as conn, conn.transaction():
        sub = conn.execute(
            "SELECT status, title, submitted_by FROM council_submissions WHERE id = %s FOR UPDATE", (sub_id,)
        ).fetchone()
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found")
        if sub[0] != "pending":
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
            f"Declined submission '{sub[1]}'",
            conn=conn,
        )
        proposer_email = ""
        if sub[2]:
            erow = conn.execute("SELECT email FROM users WHERE id = %s", (sub[2],)).fetchone()
            proposer_email = (erow[0] or "").strip() if erow else ""
        if proposer_email:
            msg = f"Your proposed agenda item '{sub[1]}' was declined by {user['username']}."
            if note:
                msg += f"\n\nReview note: {note}"
            send_direct_email(
                [proposer_email],
                f"[DocketHall] Agenda Item Proposal Declined: {sub[1]}",
                msg,
                link_path="/app#council",
                request=request,
                conn=conn,
            )
    return {"status": "declined"}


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
        if not has_permission(user, "agendas.manage") and sub[0] != user["id"]:
            raise HTTPException(status_code=403, detail="You may only edit your own submissions")
        if sub[1] != "pending":
            raise HTTPException(status_code=400, detail="Only pending submissions can be edited")
        fields = (
            "title", "description", "section", "recommended_motion", "fiscal_impact",
            "target_agenda_id", "target_date", "target_note",
        )
        values = dict(zip(fields, sub[2:], strict=True))
        for name in fields:
            if name in sent:
                new = getattr(body, name)
                values[name] = new if name in ("target_agenda_id", "target_date") else (new or "").strip()
        if values["target_agenda_id"] is not None and values["target_agenda_id"] != sub[7]:
            _require_target_agenda_available(conn, values["target_agenda_id"])
        conn.execute(
            "UPDATE council_submissions "
            "SET title = %s, description = %s, section = %s, recommended_motion = %s, "
            "    fiscal_impact = %s, target_agenda_id = %s, target_date = %s, target_note = %s "
            "WHERE id = %s",
            (*(values[name] for name in fields), sub_id),
        )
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
        if not has_permission(user, "agendas.manage") and sub[0] != user["id"]:
            raise HTTPException(status_code=403, detail="You may only delete your own submissions")
        if sub[1] != "pending":
            raise HTTPException(status_code=400, detail="Only pending submissions can be deleted")
        keys = [
            r[0]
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
