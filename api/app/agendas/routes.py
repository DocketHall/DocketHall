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
"""Core agenda, council submission, item, document, and live meeting routes."""
import calendar
import hashlib
import io
import json
import logging
import os
import re
import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from PIL import Image as PILImage
from pydantic import BaseModel, Field

from ..agenda_pdf import build_agenda_packet_pdf, build_minutes_pdf, render_legislative_document_pdf, render_single_document_pdf
from ..audit import record_audit
from ..auth import current_user, has_permission, is_demo_mode, is_managed_hosting
from ..db import pool
from ..integrations import send_direct_email, send_notification_email
from ..pdf_check import check_pdf_compliance
from ..registry import require_public_card_enabled
from ..subscriptions import notify_topic_subscribers
from ..tenancy import tenant_object_key
from .models import *  # noqa: F401,F403
from .schema import (
    ALLOWED_DOCS,
    COUNCIL_ACCESS_ROLES,
    CopySource,
    DEFAULT_BODIES,
    DEFAULT_CATEGORIES,
    DEFAULT_SECTIONS,
    MAX_DOC_BYTES,
    MAX_LOGO_BYTES,
    STAFF_ROLES,
    _SAFE_NAME_RE,
    _TEXT_EXTS,
    _ZIP_EXTS,
    _bucket,
    _extract_pdf_text,
    _read_upload_limited,
    _remove_storage_objects,
    _storage,
)
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _COUNCIL_FINALIZED_WHERE,
    _add_months,
    _advance_due_date,
    _doc_type_label,
    _is_agenda_staff,
    _is_council_finalized,
    _load_agenda,
    _load_preferences,
    _log_agenda_event,
    _renumber_docs,
    _renumber_items,
    _require_agenda_not_finalized,
    _touch_agenda,
    _validate_doc,
    _validate_hex_color,
    _validate_media,
)

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("")
def list_agendas(status: str | None = None, _: dict = Depends(get_staff_user)):
    sql = (
        "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, a.status, a.finalized_at, "
        "       a.created_at, a.updated_at, a.media_url, a.media_type, a.minutes_status, a.amended_at, "
        "       COUNT(DISTINCT i.id) AS item_count, "
        "       COUNT(d.id) AS doc_count "
        "FROM agendas a "
        "LEFT JOIN agenda_items i ON i.agenda_id = a.id "
        "LEFT JOIN agenda_documents d ON d.agenda_item_id = i.id "
    )
    params: list = []
    if status:
        sql += "WHERE a.status = %s "
        params.append(status)
    sql += "GROUP BY a.id ORDER BY a.updated_at DESC, a.id DESC"

    with pool.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [
        {
            "id": r[0],
            "title": r[1],
            "body": r[2],
            "meeting_date": r[3].isoformat() if r[3] else None,
            "meeting_time": r[4],
            "status": r[5],
            "finalized_at": r[6].isoformat() if r[6] else None,
            "created_at": r[7].isoformat() if r[7] else None,
            "updated_at": r[8].isoformat() if r[8] else None,
            "media_url": r[9],
            "media_type": r[10],
            "minutes_status": r[11],
            "amended_at": r[12].isoformat() if r[12] else None,
            "item_count": r[13],
            "doc_count": r[14],
        }
        for r in rows
    ]


@router.post("", status_code=201)
def create_agenda(body: AgendaIn, user: dict = Depends(get_staff_user)):
    title = body.title.strip()
    governing_body = body.body.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Agenda title is required")
    if not governing_body:
        raise HTTPException(status_code=400, detail="Governing body is required")
    with pool.connection() as conn:
        prefs = _load_preferences(conn)
        if governing_body not in prefs["bodies"]:
            raise HTTPException(
                status_code=400, detail="Body must be one of the configured agenda bodies"
            )
        mtime = (
            body.meeting_time.strip()
            if body.meeting_time is not None
            else prefs["meeting_time"]
        )
        default_status = prefs["categories"][0]["name"] if prefs.get("categories") else "In-Progress Agendas"
        row = conn.execute(
            "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (title, governing_body, body.meeting_date, mtime, default_status, user["id"]),
        ).fetchone()
        agenda_id = row[0]

        note = ""
        if body.template_id is not None:
            trow = conn.execute(
                "SELECT name, items FROM agenda_templates WHERE id = %s",
                (body.template_id,),
            ).fetchone()
            if not trow:
                raise HTTPException(status_code=404, detail="Template not found")
            note = f"From template: {trow[0]}"
            for idx, it in enumerate(trow[1] or [], start=1):
                conn.execute(
                    "INSERT INTO agenda_items "
                    "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        agenda_id,
                        idx,
                        str(it.get("title", "")).strip() or f"Item {idx}",
                        str(it.get("description", "")).strip(),
                        str(it.get("section", "")).strip(),
                        str(it.get("presenter", "")).strip(),
                        str(it.get("recommended_motion", "")).strip(),
                        str(it.get("fiscal_impact", "")).strip(),
                    ),
                )
        _log_agenda_event(conn, agenda_id, "created", user["username"], note)
        return _load_agenda(conn, agenda_id)


class CouncilSubmissionIn(BaseModel):
    title: str
    description: str = ""
    section: str = ""
    recommended_motion: str = ""
    fiscal_impact: str = ""
    target_agenda_id: int | None = None
    target_date: date | None = None
    target_note: str = ""


class AcceptSubmissionIn(BaseModel):
    agenda_id: int | None = None
    new_agenda_title: str | None = None
    new_agenda_date: date | None = None


class DeclineSubmissionIn(BaseModel):
    review_note: str = ""


@router.get("/council/targets")
def list_council_target_agendas(_: dict = Depends(get_council_or_staff_user)):
    """Return minimal info (id, title, meeting_date) for in-progress council agendas as submission targets."""
    sql = (
        "SELECT id, title, body, meeting_date "
        "FROM agendas "
        "WHERE STRPOS(LOWER(body), 'council') > 0 "
        "  AND status = 'In-Progress Agendas' "
        "ORDER BY meeting_date ASC NULLS LAST, id DESC"
    )
    with pool.connection() as conn:
        rows = conn.execute(sql).fetchall()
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
    sql += "ORDER BY s.created_at DESC, s.id DESC"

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
    with pool.connection() as conn:
        if body.target_agenda_id is not None:
            trow = conn.execute(
                "SELECT 1 FROM agendas WHERE id = %s AND STRPOS(LOWER(body), 'council') > 0 "
                "AND status = 'In-Progress Agendas'",
                (body.target_agenda_id,),
            ).fetchone()
            if not trow:
                raise HTTPException(status_code=400, detail="Selected target agenda is not available")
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
    )
    if proposer_email:
        send_direct_email(
            [proposer_email],
            f"[DocketHall] Agenda Item Proposal Received: {title}",
            f"Your proposed agenda item '{title}' has been submitted and is pending clerk review.",
            link_path="/app#council",
            request=request,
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


def _attach_submission_doc_to_item(
    conn,
    sub_doc_id: int,
    title: str,
    filename: str,
    content_type: str,
    size_bytes: int,
    sha256: str,
    src_key: str,
    agenda_id: int,
    item_id: int,
    uploaded_by: int | None,
) -> int:
    """Copy a submission attachment in object storage onto an agenda item and link agenda_doc_id."""
    bucket = _bucket()
    dst_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{uuid.uuid4().hex[:12]}_{filename}")
    _storage().copy_object(bucket, dst_key, CopySource(bucket, src_key))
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
async def upload_council_submission_document(
    sub_id: int,
    file: UploadFile = File(...),
    title: str = Form(""),
    user: dict = Depends(get_council_or_staff_user),
):
    """Attach a document to a council submission (requires staff approval if already accepted)."""
    data = await _read_upload_limited(file, MAX_DOC_BYTES, "100 MB")
    safe_name, content_type = _validate_doc(file.filename or "document", data)
    doc_title = title.strip() or os.path.splitext(safe_name)[0].replace("_", " ").strip() or safe_name
    sha = hashlib.sha256(data).hexdigest()

    def _store() -> dict:
        with pool.connection() as conn:
            sub = conn.execute(
                "SELECT submitted_by, status FROM council_submissions WHERE id = %s",
                (sub_id,),
            ).fetchone()
            if not sub:
                raise HTTPException(status_code=404, detail="Submission not found")
            if not has_permission(user, "agendas.manage") and sub[0] != user["id"]:
                raise HTTPException(status_code=403, detail="You may only attach files to your own submissions")
            if sub[1] == "declined":
                raise HTTPException(status_code=400, detail="Cannot attach files to a declined submission")

            approval_status = "pending" if (sub[1] == "accepted" and not has_permission(user, "agendas.manage")) else "approved"
            obj_key = tenant_object_key(f"submissions/{sub_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
            _storage().put_object(
                _bucket(), obj_key, io.BytesIO(data), length=len(data), content_type=content_type
            )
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

            if sub[1] == "accepted" and approval_status == "approved":
                acc = conn.execute(
                    "SELECT accepted_agenda_id, accepted_item_id FROM council_submissions WHERE id = %s",
                    (sub_id,),
                ).fetchone()
                if acc and acc[0] and acc[1]:
                    _attach_submission_doc_to_item(
                        conn, row[0], doc_title, safe_name, content_type,
                        len(data), sha, obj_key, acc[0], acc[1], user["id"],
                    )

            return {
                "id": row[0],
                "title": doc_title,
                "filename": safe_name,
                "size_bytes": len(data),
                "approval_status": approval_status,
                "uploaded_username": user["username"],
                "created_at": row[1].isoformat() if row[1] else None,
            }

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
            "       s.accepted_agenda_id, s.accepted_item_id "
            "FROM council_submission_documents sd "
            "JOIN council_submissions s ON s.id = sd.submission_id "
            "WHERE sd.id = %s AND sd.submission_id = %s",
            (doc_id, sub_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Submission document not found")
        if row[8] != "pending":
            raise HTTPException(status_code=400, detail="Document is not pending approval")
        if not row[9] or not row[10]:
            raise HTTPException(status_code=400, detail="Submission is not linked to an agenda item")
        agenda_doc_id = _attach_submission_doc_to_item(
            conn, row[0], row[1], row[2], row[3], row[4], row[5], row[6],
            row[9], row[10], row[7],
        )
        conn.execute(
            "UPDATE council_submission_documents "
            "SET approval_status = 'approved', reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
            "WHERE id = %s",
            (user["id"], user["username"], doc_id),
        )
        _touch_agenda(conn, row[9])
    return {"status": "approved", "agenda_doc_id": agenda_doc_id}


@router.post("/council/submissions/{sub_id}/documents/{doc_id}/decline")
def decline_council_submission_document(
    sub_id: int, doc_id: int, user: dict = Depends(get_staff_user)
):
    """Decline a pending post-acceptance attachment on a council submission."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT approval_status FROM council_submission_documents "
            "WHERE id = %s AND submission_id = %s",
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
    return {"status": "declined"}


@router.post("/council/submissions/{sub_id}/accept")
def accept_council_submission(
    sub_id: int, body: AcceptSubmissionIn, request: Request, user: dict = Depends(get_staff_user)
):
    """Accept a pending council submission onto an existing or newly created agenda."""
    with pool.connection() as conn:
        sub = conn.execute(
            "SELECT id, title, description, section, recommended_motion, fiscal_impact, "
            "       target_date, submitted_username, status, submitted_by "
            "FROM council_submissions WHERE id = %s",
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
            prefs = _load_preferences(conn)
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
            _log_agenda_event(conn, agenda_id, "created", user["username"], "From council submission")
        else:
            exists = conn.execute("SELECT 1 FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Target agenda not found")

        pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (agenda_id,),
        ).fetchone()[0]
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
            _attach_submission_doc_to_item(
                conn, sd[0], sd[1], sd[2], sd[3], sd[4], sd[5], sd[6],
                agenda_id, item_id, sd[7],
            )
            conn.execute(
                "UPDATE council_submission_documents "
                "SET approval_status = 'approved', reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
                "WHERE id = %s",
                (user["id"], user["username"], sd[0]),
            )
        _touch_agenda(conn, agenda_id)
        conn.execute(
            "UPDATE council_submissions "
            "SET status = 'accepted', accepted_agenda_id = %s, accepted_item_id = %s, "
            "    reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
            "WHERE id = %s",
            (agenda_id, item_id, user["id"], user["username"], sub_id),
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
        )
    return {"status": "accepted", "agenda_id": agenda_id, "item_id": item_id}


@router.post("/council/submissions/{sub_id}/decline")
def decline_council_submission(
    sub_id: int, body: DeclineSubmissionIn, request: Request, user: dict = Depends(get_staff_user)
):
    """Decline a pending council submission."""
    with pool.connection() as conn:
        sub = conn.execute(
            "SELECT status, title, submitted_by FROM council_submissions WHERE id = %s", (sub_id,)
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
        )
    return {"status": "declined"}


@router.patch("/council/submissions/{sub_id}")
def update_council_submission(
    sub_id: int,
    body: CouncilSubmissionIn,
    user: dict = Depends(get_council_or_staff_user),
):
    """Edit a pending council submission before it is accepted onto an agenda."""
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Item title is required")
    with pool.connection() as conn:
        sub = conn.execute(
            "SELECT submitted_by, status FROM council_submissions WHERE id = %s",
            (sub_id,),
        ).fetchone()
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found")
        if not has_permission(user, "agendas.manage") and sub[0] != user["id"]:
            raise HTTPException(status_code=403, detail="You may only edit your own submissions")
        if sub[1] != "pending":
            raise HTTPException(status_code=400, detail="Only pending submissions can be edited")
        if body.target_agenda_id is not None:
            trow = conn.execute(
                "SELECT 1 FROM agendas WHERE id = %s AND STRPOS(LOWER(body), 'council') > 0 "
                "AND status = 'In-Progress Agendas'",
                (body.target_agenda_id,),
            ).fetchone()
            if not trow:
                raise HTTPException(status_code=400, detail="Selected target agenda is not available")
        conn.execute(
            "UPDATE council_submissions "
            "SET title = %s, description = %s, section = %s, recommended_motion = %s, "
            "    fiscal_impact = %s, target_agenda_id = %s, target_date = %s, target_note = %s "
            "WHERE id = %s",
            (
                title,
                body.description.strip(),
                body.section.strip(),
                body.recommended_motion.strip(),
                body.fiscal_impact.strip(),
                body.target_agenda_id,
                body.target_date,
                body.target_note.strip(),
                sub_id,
            ),
        )
    return {
        "id": sub_id,
        "title": title,
        "description": body.description.strip(),
        "section": body.section.strip(),
        "recommended_motion": body.recommended_motion.strip(),
        "fiscal_impact": body.fiscal_impact.strip(),
        "target_agenda_id": body.target_agenda_id,
        "target_date": body.target_date.isoformat() if body.target_date else None,
        "target_note": body.target_note.strip(),
        "status": "pending",
    }


@router.delete("/council/submissions/{sub_id}")
def delete_council_submission(sub_id: int, user: dict = Depends(get_council_or_staff_user)):
    """Delete a pending council submission and its object storage attachments."""
    with pool.connection() as conn:
        sub = conn.execute(
            "SELECT submitted_by, status FROM council_submissions WHERE id = %s",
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
    _remove_storage_objects(keys)
    return {"status": "deleted"}


def _query_finalized_agendas() -> list[dict]:
    sql = (
        "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, a.status, "
        "       a.finalized_at, a.created_at, a.updated_at, a.media_url, a.media_type, a.minutes_status, a.amended_at, "
        "       COUNT(DISTINCT i.id) AS item_count, "
        "       COUNT(d.id) AS doc_count "
        "FROM agendas a "
        "LEFT JOIN agenda_items i ON i.agenda_id = a.id "
        "LEFT JOIN agenda_documents d ON d.agenda_item_id = i.id "
        f"WHERE {_COUNCIL_FINALIZED_WHERE} "
        "GROUP BY a.id ORDER BY a.meeting_date DESC NULLS LAST, a.updated_at DESC, a.id DESC"
    )
    with pool.connection() as conn:
        rows = conn.execute(sql).fetchall()
    return [
        {
            "id": r[0],
            "title": r[1],
            "body": r[2],
            "meeting_date": r[3].isoformat() if r[3] else None,
            "meeting_time": r[4],
            "status": r[5],
            "finalized_at": r[6].isoformat() if r[6] else None,
            "created_at": r[7].isoformat() if r[7] else None,
            "updated_at": r[8].isoformat() if r[8] else None,
            "media_url": r[9],
            "media_type": r[10],
            "minutes_status": r[11],
            "amended_at": r[12].isoformat() if r[12] else None,
            "item_count": r[13],
            "doc_count": r[14],
        }
        for r in rows
    ]


@router.get("/public", dependencies=[Depends(require_public_card_enabled("agendas"))])
def list_public_finalized_agendas():
    """Publicly list finalized meeting agendas and minutes."""
    return {"items": _query_finalized_agendas()}


@router.get("/council")
def list_council_finalized_agendas(_: dict = Depends(get_council_or_staff_user)):
    """List finalized council agendas (agenda-only access for council members)."""
    return _query_finalized_agendas()


@router.get("/council-members")
def list_council_roster(_: dict = Depends(get_staff_user)):
    """Return councilmember names from user accounts and historical roll-call votes."""
    names: list[str] = []
    seen: set[str] = set()
    with pool.connection() as conn:
        u_rows = conn.execute(
            "SELECT username FROM users WHERE is_active = TRUE AND role = 'council_member' ORDER BY username"
        ).fetchall()
        for r in u_rows:
            n = (r[0] or "").strip()
            if n and n.lower() not in seen:
                seen.add(n.lower())
                names.append(n)
        rc_rows = conn.execute(
            "SELECT minutes_roll_call FROM agenda_items WHERE jsonb_array_length(minutes_roll_call) > 0 ORDER BY id DESC LIMIT 50"
        ).fetchall()
        for r in rc_rows:
            if isinstance(r[0], list):
                for entry in r[0]:
                    n = str(entry.get("member") or "").strip()
                    if n and n.lower() not in seen:
                        seen.add(n.lower())
                        names.append(n)
    return {"members": names}


@router.get("/ordinance-history")
def list_ordinance_passage_history(_: dict = Depends(get_staff_user)):
    """Return passage history for ordinances and resolutions tracked across meeting agendas."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT i.id, i.ordinance_number, i.title, i.minutes_action, i.minutes_motion_by, "
            "       i.minutes_second_by, i.minutes_vote, i.minutes_roll_call, "
            "       a.id, a.title, a.body, a.meeting_date "
            "FROM agenda_items i "
            "JOIN agendas a ON a.id = i.agenda_id "
            "WHERE i.ordinance_number <> '' OR i.title ILIKE '%ordinance%' OR i.title ILIKE '%resolution%' "
            "ORDER BY a.meeting_date DESC NULLS LAST, i.id DESC "
            "LIMIT 100"
        ).fetchall()
    return {
        "items": [
            {
                "item_id": r[0],
                "ordinance_number": r[1] or "",
                "title": r[2],
                "minutes_action": r[3] or "",
                "minutes_motion_by": r[4] or "",
                "minutes_second_by": r[5] or "",
                "minutes_vote": r[6] or "",
                "minutes_roll_call": r[7] if isinstance(r[7], list) else [],
                "agenda_id": r[8],
                "agenda_title": r[9],
                "body": r[10] or "",
                "meeting_date": r[11].isoformat() if r[11] else "",
            }
            for r in rows
        ]
    }


@router.get("/{agenda_id}")
def get_agenda(agenda_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
    if not agenda:
        raise HTTPException(status_code=404, detail="Agenda not found")
    return agenda


@router.patch("/{agenda_id}")
def update_agenda(agenda_id: int, body: AgendaPatch, request: Request, user: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        prev = conn.execute(
            "SELECT status FROM agendas WHERE id = %s", (agenda_id,)
        ).fetchone()
        if not prev:
            raise HTTPException(status_code=404, detail="Agenda not found")
        prev_status = prev[0]

        prefs = _load_preferences(conn) if (body.body is not None or body.status is not None) else None
        if body.body is not None:
            if body.body.strip() not in prefs["bodies"]:
                raise HTTPException(
                    status_code=400, detail="Body must be one of the configured agenda bodies"
                )
        next_status = body.status.strip() if body.status is not None else None
        cat_map = {c["name"]: c for c in prefs["categories"]} if prefs else {}
        if next_status:
            if next_status not in cat_map:
                raise HTTPException(
                    status_code=400, detail="Category must be one of the configured agenda categories"
                )
        is_next_final = bool(
            next_status
            and (cat_map.get(next_status, {}).get("warn_on_leave") or next_status.lower().startswith("finalized"))
        )
        is_prev_final = bool(
            prev_status
            and (cat_map.get(prev_status, {}).get("warn_on_leave") or prev_status.lower().startswith("finalized"))
        )
        set_finalized = is_next_final and not is_prev_final
        clear_finalized = (next_status is not None) and (not is_next_final)
        media_url, media_type = _validate_media(body.media_url, body.media_type)
        set_sched_pub = body.scheduled_publish_at is not None
        sched_pub_dt = None
        if set_sched_pub and body.scheduled_publish_at.strip():
            from datetime import datetime, timezone
            try:
                sched_pub_dt = datetime.fromisoformat(body.scheduled_publish_at.strip().replace("Z", "+00:00"))
                if sched_pub_dt.tzinfo is None:
                    sched_pub_dt = sched_pub_dt.replace(tzinfo=timezone.utc)
            except ValueError:
                raise HTTPException(status_code=400, detail="scheduled_publish_at must be an ISO-8601 date/time")
        row = conn.execute(
            "UPDATE agendas SET "
            "title = COALESCE(%s, title), "
            "body = COALESCE(%s, body), "
            "meeting_date = COALESCE(%s, meeting_date), "
            "meeting_time = COALESCE(%s, meeting_time), "
            "status = COALESCE(%s, status), "
            "finalized_at = CASE WHEN %s THEN now() WHEN %s THEN NULL ELSE finalized_at END, "
            "amended_at = CASE WHEN %s THEN NULL ELSE amended_at END, "
            "scheduled_publish_at = CASE WHEN %s THEN NULL WHEN %s THEN %s ELSE scheduled_publish_at END, "
            "minutes_attendance = COALESCE(%s, minutes_attendance), "
            "minutes_notes = COALESCE(%s, minutes_notes), "
            "media_url = COALESCE(%s, media_url), "
            "media_type = COALESCE(%s, media_type), "
            "minutes_status = COALESCE(%s, minutes_status), "
            "updated_at = now() "
            "WHERE id = %s RETURNING id",
            (
                (body.title.strip() or None) if body.title is not None else None,
                body.body.strip() if body.body is not None else None,
                body.meeting_date,
                body.meeting_time.strip() if body.meeting_time is not None else None,
                next_status,
                set_finalized,
                clear_finalized,
                clear_finalized,
                set_finalized,
                set_sched_pub,
                sched_pub_dt,
                body.minutes_attendance.strip() if body.minutes_attendance is not None else None,
                body.minutes_notes.strip() if body.minutes_notes is not None else None,
                media_url,
                media_type,
                body.minutes_status,
                agenda_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if next_status is not None and next_status != prev_status:
            action = f"moved to {next_status}" if next_status else f"removed from {prev_status}"
            _log_agenda_event(conn, agenda_id, action, user["username"])
        loaded = _load_agenda(conn, agenda_id)
    if set_finalized:
        record_audit(user["username"], "agenda.finalized", "agendas", agenda_id, f"Finalized agenda '{loaded['title']}'")
        send_notification_email(
            "agendas_finalized",
            f"[DocketHall] Agenda Finalized: {loaded['title']}",
            f"Agenda '{loaded['title']}' ({loaded['body']}, {loaded['meeting_date']}) was finalized by {user['username']}.",
            link_path=f"/app#agendas/{agenda_id}",
            request=request,
        )
        notify_topic_subscribers(
            "agendas",
            f"[DocketHall] New Meeting Agenda Published: {loaded['title']}",
            f"A finalized agenda for {loaded['body']} ({loaded['title']}, {loaded['meeting_date']}) has been published.",
            link_path="/#agendas",
            request=request,
        )
    return loaded


def run_scheduled_publishing(request: Request | None = None) -> int:
    """Auto-finalize agendas whose scheduled_publish_at timestamp has arrived."""
    with pool.connection() as conn:
        rows = conn.execute(
            "UPDATE agendas SET status = 'Finalized Agendas', finalized_at = COALESCE(finalized_at, now()), "
            "scheduled_publish_at = NULL, updated_at = now() "
            "WHERE scheduled_publish_at IS NOT NULL AND scheduled_publish_at <= now() AND finalized_at IS NULL "
            "RETURNING id, title, body, meeting_date"
        ).fetchall()
        for r in rows:
            _log_agenda_event(conn, r[0], "scheduled_publish", "system", "Auto-published on schedule")
    for r in rows:
        record_audit("system", "agenda.scheduled_publish", "agendas", r[0], f"Auto-published '{r[1]}'")
        send_notification_email(
            "agendas_finalized",
            f"[DocketHall] Agenda Published: {r[1]}",
            f"Scheduled agenda '{r[1]}' ({r[2]}, {r[3]}) was published automatically.",
            link_path=f"/app#agendas/{r[0]}",
            request=request,
        )
        notify_topic_subscribers(
            "agendas",
            f"[DocketHall] New Meeting Agenda: {r[1]}",
            f"The agenda for {r[1]} ({r[2]}, {r[3]}) has been published.",
            link_path="/#agendas",
            request=request,
        )
    return len(rows)


@router.post("/{agenda_id}/clone", status_code=201)
def clone_agenda(agenda_id: int, user: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        src = conn.execute(
            "SELECT title, body, meeting_date, meeting_time FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not src:
            raise HTTPException(status_code=404, detail="Agenda not found")
        prefs = _load_preferences(conn)
        default_status = prefs["categories"][0]["name"] if prefs.get("categories") else "In-Progress Agendas"
        new_row = conn.execute(
            "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (f"Copy of {src[0]}", src[1], src[2], src[3], default_status, user["id"]),
        ).fetchone()
        new_id = new_row[0]
        items = conn.execute(
            "SELECT position, title, description, section, presenter, recommended_motion, fiscal_impact "
            "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
            (agenda_id,),
        ).fetchall()
        for it in items:
            conn.execute(
                "INSERT INTO agenda_items "
                "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (new_id, it[0], it[1], it[2], it[3], it[4], it[5], it[6]),
            )
        _log_agenda_event(conn, new_id, "cloned", user["username"], f"Cloned from agenda #{agenda_id}")
        return _load_agenda(conn, new_id)


@router.post("/{agenda_id}/save-template", status_code=201)
def save_agenda_as_template(
    agenda_id: int, body: SaveTemplateIn, _: dict = Depends(get_staff_user)
):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Template name is required")
    with pool.connection() as conn:
        ag = conn.execute(
            "SELECT body, meeting_time FROM agendas WHERE id = %s", (agenda_id,)
        ).fetchone()
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        items = conn.execute(
            "SELECT title, description, section, presenter, recommended_motion, fiscal_impact "
            "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
            (agenda_id,),
        ).fetchall()
        tpl_items = [
            {
                "title": r[0],
                "description": r[1],
                "section": r[2],
                "presenter": r[3],
                "recommended_motion": r[4],
                "fiscal_impact": r[5],
            }
            for r in items
        ]
        row = conn.execute(
            "INSERT INTO agenda_templates (name, body, meeting_time, items) "
            "VALUES (%s, %s, %s, %s::jsonb) RETURNING id",
            (name, ag[0], ag[1], json.dumps(tpl_items)),
        ).fetchone()
        return {"id": row[0], "name": name, "item_count": len(tpl_items)}


@router.delete("/{agenda_id}")
def delete_agenda(agenda_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        ag = conn.execute(
            "SELECT title, body, meeting_date FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        ag_title, ag_body, ag_date = ag
        recover_folder = f"From: {ag_title}" + (f" ({ag_date.isoformat()})" if ag_date else "")

        items = conn.execute(
            "SELECT id, title, description, source_item_id "
            "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
            (agenda_id,),
        ).fetchall()

        unique_ids: list[int] = []
        dup_ids: list[int] = []
        for iid, ititle, idesc, src_iid in items:
            has_link = False
            if src_iid is not None:
                has_link = bool(
                    conn.execute(
                        "SELECT 1 FROM agenda_items "
                        "WHERE id = %s AND (agenda_id IS NULL OR agenda_id <> %s)",
                        (src_iid, agenda_id),
                    ).fetchone()
                )
            if not has_link:
                has_link = bool(
                    conn.execute(
                        "SELECT 1 FROM agenda_items "
                        "WHERE source_item_id = %s AND (agenda_id IS NULL OR agenda_id <> %s)",
                        (iid, agenda_id),
                    ).fetchone()
                )
            if not has_link:
                has_link = bool(
                    conn.execute(
                        "SELECT 1 FROM agenda_items "
                        "WHERE (agenda_id IS NULL OR agenda_id <> %s) "
                        "  AND lower(trim(title)) = lower(trim(%s)) "
                        "  AND trim(description) = trim(%s)",
                        (agenda_id, ititle or "", idesc or ""),
                    ).fetchone()
                )
            if has_link:
                dup_ids.append(iid)
            else:
                unique_ids.append(iid)

        keys: list[str] = []
        if dup_ids:
            keys = [
                r[0]
                for r in conn.execute(
                    "SELECT object_key FROM agenda_documents WHERE agenda_item_id = ANY(%s)",
                    (dup_ids,),
                ).fetchall()
            ]

        if unique_ids:
            next_pos = conn.execute(
                "SELECT COALESCE(MAX(position), 0) FROM agenda_items WHERE agenda_id IS NULL"
            ).fetchone()[0]
            for offset, iid in enumerate(unique_ids, start=1):
                conn.execute(
                    "UPDATE agenda_items SET "
                    "agenda_id = NULL, "
                    "position = %s, "
                    "folder = %s, "
                    "target_body = CASE WHEN target_body = '' THEN %s ELSE target_body END, "
                    "todo_status = CASE WHEN todo_status = '' THEN 'open' ELSE todo_status END, "
                    "source_agenda_id = NULL "
                    "WHERE id = %s",
                    (next_pos + offset, recover_folder, ag_body or "", iid),
                )

        conn.execute("DELETE FROM agendas WHERE id = %s", (agenda_id,))

    _remove_storage_objects(keys)
    return {
        "deleted": True,
        "id": agenda_id,
        "moved_to_backlog": len(unique_ids),
        "folder": recover_folder if unique_ids else "",
    }


@router.post("/{agenda_id}/items", status_code=201)
def add_item(agenda_id: int, body: ItemIn, _: dict = Depends(get_staff_user)):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Item title is required")
    with pool.connection() as conn:
        _require_agenda_not_finalized(conn, agenda_id)
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (agenda_id,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO agenda_items "
            "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact, revision_status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                agenda_id,
                next_pos,
                title,
                body.description.strip(),
                body.section.strip(),
                body.presenter.strip(),
                body.recommended_motion.strip(),
                body.fiscal_impact.strip(),
                body.revision_status,
            ),
        )
        _touch_agenda(conn, agenda_id)
        return _load_agenda(conn, agenda_id)



@router.post("/{agenda_id}/items/reorder")
def reorder_items(
    agenda_id: int, body: ReorderItemsIn, _: dict = Depends(get_staff_user)
):
    with pool.connection() as conn:
        existing = [
            r[0]
            for r in conn.execute(
                "SELECT id FROM agenda_items WHERE agenda_id = %s", (agenda_id,)
            ).fetchall()
        ]
        if not existing:
            raise HTTPException(status_code=404, detail="Agenda not found or has no items")
        if set(body.item_ids) != set(existing) or len(body.item_ids) != len(existing):
            raise HTTPException(status_code=400, detail="item_ids must match all items on this agenda")
        for idx, iid in enumerate(body.item_ids, start=1):
            conn.execute(
                "UPDATE agenda_items SET position = %s WHERE id = %s", (idx, iid)
            )
        _touch_agenda(conn, agenda_id)
        return _load_agenda(conn, agenda_id)



@router.patch("/{agenda_id}/items/{item_id}")
def update_item(
    agenda_id: int, item_id: int, body: ItemPatch, _: dict = Depends(get_staff_user)
):
    with pool.connection() as conn:
        cur = conn.execute(
            "SELECT id, position FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Agenda item not found")

        if any(
            v is not None
            for v in (
                body.title,
                body.description,
                body.section,
                body.presenter,
                body.recommended_motion,
                body.fiscal_impact,
                body.revision_status,
                body.minutes_action,
                body.minutes_motion_by,
                body.minutes_second_by,
                body.minutes_vote,
                body.minutes_notes,
                body.video_timestamp,
                body.minutes_roll_call,
                body.ordinance_number,
            )
        ):
            roll_call_json = None
            if body.minutes_roll_call is not None:
                cleaned_rc = [
                    {
                        "member": str(entry.get("member") or "").strip(),
                        "vote": str(entry.get("vote") or "").strip().lower(),
                    }
                    for entry in body.minutes_roll_call
                    if str(entry.get("member") or "").strip()
                    and str(entry.get("vote") or "").strip().lower() in {"aye", "nay", "abstain", "absent"}
                ]
                roll_call_json = json.dumps(cleaned_rc)
            conn.execute(
                "UPDATE agenda_items SET "
                "title = COALESCE(%s, title), "
                "description = COALESCE(%s, description), "
                "section = COALESCE(%s, section), "
                "presenter = COALESCE(%s, presenter), "
                "recommended_motion = COALESCE(%s, recommended_motion), "
                "fiscal_impact = COALESCE(%s, fiscal_impact), "
                "revision_status = COALESCE(%s, revision_status), "
                "minutes_action = COALESCE(%s, minutes_action), "
                "minutes_motion_by = COALESCE(%s, minutes_motion_by), "
                "minutes_second_by = COALESCE(%s, minutes_second_by), "
                "minutes_vote = COALESCE(%s, minutes_vote), "
                "minutes_notes = COALESCE(%s, minutes_notes), "
                "video_timestamp = COALESCE(%s, video_timestamp), "
                "minutes_roll_call = COALESCE(%s::jsonb, minutes_roll_call), "
                "ordinance_number = COALESCE(%s, ordinance_number) "
                "WHERE id = %s",
                (
                    body.title.strip() if body.title is not None else None,
                    body.description.strip() if body.description is not None else None,
                    body.section.strip() if body.section is not None else None,
                    body.presenter.strip() if body.presenter is not None else None,
                    body.recommended_motion.strip() if body.recommended_motion is not None else None,
                    body.fiscal_impact.strip() if body.fiscal_impact is not None else None,
                    body.revision_status,
                    body.minutes_action.strip() if body.minutes_action is not None else None,
                    body.minutes_motion_by.strip() if body.minutes_motion_by is not None else None,
                    body.minutes_second_by.strip() if body.minutes_second_by is not None else None,
                    body.minutes_vote.strip() if body.minutes_vote is not None else None,
                    body.minutes_notes.strip() if body.minutes_notes is not None else None,
                    body.video_timestamp.strip() if body.video_timestamp is not None else None,
                    roll_call_json,
                    body.ordinance_number.strip() if body.ordinance_number is not None else None,
                    item_id,
                ),
            )

        if body.position is not None:
            ordered_ids = [
                r[0]
                for r in conn.execute(
                    "SELECT id FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
                    (agenda_id,),
                ).fetchall()
            ]
            if item_id in ordered_ids:
                ordered_ids.remove(item_id)
                target_idx = max(0, min(body.position - 1, len(ordered_ids)))
                ordered_ids.insert(target_idx, item_id)
                for idx, oid in enumerate(ordered_ids, start=1):
                    conn.execute(
                        "UPDATE agenda_items SET position = %s WHERE id = %s",
                        (idx, oid),
                    )
        elif body.direction in ("up", "down"):
            pos = cur[1]
            cmp = "<" if body.direction == "up" else ">"
            order = "DESC" if body.direction == "up" else "ASC"
            neighbor = conn.execute(
                f"SELECT id, position FROM agenda_items "
                f"WHERE agenda_id = %s AND position {cmp} %s ORDER BY position {order} LIMIT 1",
                (agenda_id, pos),
            ).fetchone()
            if neighbor:
                conn.execute(
                    "UPDATE agenda_items SET position = %s WHERE id = %s",
                    (neighbor[1], item_id),
                )
                conn.execute(
                    "UPDATE agenda_items SET position = %s WHERE id = %s",
                    (pos, neighbor[0]),
                )

        only_minutes = (
            body.title is None and body.description is None and body.section is None
            and body.presenter is None and body.recommended_motion is None
            and body.fiscal_impact is None and body.revision_status is None
            and body.position is None and body.direction is None
        )
        _touch_agenda(conn, agenda_id, mark_amended=not only_minutes)
        return _load_agenda(conn, agenda_id)


def _copy_item_to_agenda(conn, src_item_id: int, target_agenda_id: int, position: int) -> int:
    src = conn.execute(
        "SELECT title, description, section, presenter, recommended_motion, fiscal_impact, revision_status "
        "FROM agenda_items WHERE id = %s",
        (src_item_id,),
    ).fetchone()
    new_item_id = conn.execute(
        "INSERT INTO agenda_items "
        "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact, revision_status) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (target_agenda_id, position, src[0], src[1], src[2], src[3], src[4], src[5], src[6]),
    ).fetchone()[0]
    docs = conn.execute(
        "SELECT position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by "
        "FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
        (src_item_id,),
    ).fetchall()
    for d in docs:
        old_key = d[6]
        ext = os.path.splitext(d[2])[1].lower()
        new_key = tenant_object_key(f"agendas/{target_agenda_id}/{new_item_id}/{uuid.uuid4().hex}{ext}")
        _storage().copy_object(_bucket(), new_key, CopySource(_bucket(), old_key))
        conn.execute(
            "INSERT INTO agenda_documents "
            "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (new_item_id, d[0], d[1], d[2], d[3], d[4], d[5], new_key, d[7]),
        )
    return new_item_id


@router.delete("/{agenda_id}/items/{item_id}")
def delete_item(agenda_id: int, item_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        keys = [
            r[0]
            for r in conn.execute(
                "SELECT object_key FROM agenda_documents WHERE agenda_item_id = %s",
                (item_id,),
            ).fetchall()
        ]
        row = conn.execute(
            "DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s RETURNING id",
            (item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        _renumber_items(conn, agenda_id)
        _touch_agenda(conn, agenda_id)
        agenda = _load_agenda(conn, agenda_id)
    _remove_storage_objects(keys)
    return agenda


@router.post("/{agenda_id}/items/{item_id}/move")
def move_item(
    agenda_id: int,
    item_id: int,
    body: MoveItemIn,
    user: dict = Depends(get_staff_user),
):
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Item is already on this agenda")
    with pool.connection() as conn:
        item = conn.execute(
            "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        target = conn.execute(
            "SELECT title FROM agendas WHERE id = %s", (body.target_agenda_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        _require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (body.target_agenda_id,),
        ).fetchone()[0]
        if body.copy:
            _copy_item_to_agenda(conn, item_id, body.target_agenda_id, next_pos)
            _touch_agenda(conn, body.target_agenda_id)
            _log_agenda_event(conn, agenda_id, f'copied item "{item[0]}" to {target[0]}', user["username"])
            _log_agenda_event(conn, body.target_agenda_id, f'received copy of item "{item[0]}"', user["username"])
        else:
            conn.execute(
                "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
                (body.target_agenda_id, next_pos, item_id),
            )
            _renumber_items(conn, agenda_id)
            _touch_agenda(conn, agenda_id)
            _touch_agenda(conn, body.target_agenda_id)
            _log_agenda_event(conn, agenda_id, f'moved item "{item[0]}" to {target[0]}', user["username"])
            _log_agenda_event(conn, body.target_agenda_id, f'received item "{item[0]}"', user["username"])
        return _load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/items/{item_id}/move-to-backlog")
def move_item_to_backlog(
    agenda_id: int,
    item_id: int,
    body: MoveToBacklogIn | None = None,
    user: dict = Depends(get_staff_user),
):
    with pool.connection() as conn:
        ag = conn.execute("SELECT body FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        it = conn.execute(
            "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not it:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id IS NULL"
        ).fetchone()[0]
        target_body = (body.target_body.strip() if body and body.target_body is not None else ag[0])
        target_date = body.target_date if body else None
        conn.execute(
            "UPDATE agenda_items SET agenda_id = NULL, position = %s, target_body = %s, target_date = %s WHERE id = %s",
            (next_pos, target_body, target_date, item_id),
        )
        _renumber_items(conn, agenda_id)
        _touch_agenda(conn, agenda_id)
        _log_agenda_event(conn, agenda_id, f'moved item "{it[0]}" to backlog', user["username"])
        return _load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/sections/move")
def move_section(
    agenda_id: int,
    body: MoveSectionIn,
    user: dict = Depends(get_staff_user),
):
    section_name = body.section.strip()
    if not section_name:
        raise HTTPException(status_code=400, detail="Section name is required")
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Section is already on this agenda")
    with pool.connection() as conn:
        target = conn.execute(
            "SELECT title FROM agendas WHERE id = %s", (body.target_agenda_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        _require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
        rows = conn.execute(
            "SELECT id FROM agenda_items WHERE agenda_id = %s AND section = %s ORDER BY position, id",
            (agenda_id, section_name),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="Section not found on this agenda")
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (body.target_agenda_id,),
        ).fetchone()[0]
        if body.copy:
            for offset, (iid,) in enumerate(rows):
                _copy_item_to_agenda(conn, iid, body.target_agenda_id, next_pos + offset)
            _touch_agenda(conn, body.target_agenda_id)
            _log_agenda_event(
                conn,
                agenda_id,
                f'copied section "{section_name}" ({len(rows)} item(s)) to {target[0]}',
                user["username"],
            )
            _log_agenda_event(
                conn,
                body.target_agenda_id,
                f'received copy of section "{section_name}" ({len(rows)} item(s))',
                user["username"],
            )
        else:
            for offset, (iid,) in enumerate(rows):
                conn.execute(
                    "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
                    (body.target_agenda_id, next_pos + offset, iid),
                )
            _renumber_items(conn, agenda_id)
            _touch_agenda(conn, agenda_id)
            _touch_agenda(conn, body.target_agenda_id)
            _log_agenda_event(
                conn,
                agenda_id,
                f'moved section "{section_name}" ({len(rows)} item(s)) to {target[0]}',
                user["username"],
            )
            _log_agenda_event(
                conn,
                body.target_agenda_id,
                f'received section "{section_name}" ({len(rows)} item(s))',
                user["username"],
            )
        return _load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/items/{item_id}/documents", status_code=201)
async def upload_document(
    agenda_id: int,
    item_id: int,
    file: UploadFile = File(...),
    title: str = Form(""),
    user: dict = Depends(get_staff_user),
):
    data = await _read_upload_limited(file, MAX_DOC_BYTES, "100 MB")
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    safe_name, content_type = _validate_doc(file.filename or "", data)
    doc_title = title.strip() or safe_name
    digest = hashlib.sha256(data).hexdigest()

    def _store_document() -> dict:
        with pool.connection() as conn:
            if not conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (item_id, agenda_id),
            ).fetchone():
                raise HTTPException(status_code=404, detail="Agenda item not found")

            next_pos = conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
                (item_id,),
            ).fetchone()[0]
            object_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{digest[:12]}_{safe_name}")
            _storage().put_object(
                _bucket(),
                object_key,
                io.BytesIO(data),
                length=len(data),
                content_type=content_type,
            )
            conn.execute(
                "INSERT INTO agenda_documents "
                "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    item_id,
                    next_pos,
                    doc_title,
                    safe_name,
                    content_type,
                    len(data),
                    digest,
                    object_key,
                    user["id"],
                ),
            )
            _touch_agenda(conn, agenda_id)
            return _load_agenda(conn, agenda_id)

    return await run_in_threadpool(_store_document)


@router.post("/{agenda_id}/items/{item_id}/text-documents", status_code=201)
def create_text_document(
    agenda_id: int,
    item_id: int,
    body: TextDocIn,
    user: dict = Depends(get_staff_user),
):
    doc_title = body.title.strip()
    text = body.content.strip()
    if not doc_title:
        raise HTTPException(status_code=400, detail="Document title is required")
    if not text:
        raise HTTPException(status_code=400, detail="Document text is required")

    data = text.encode("utf-8")
    slug = _SAFE_NAME_RE.sub("_", doc_title).strip("._") or "note"
    safe_name = f"{slug[:60]}.txt"
    digest = hashlib.sha256(data).hexdigest()

    with pool.connection() as conn:
        if not conn.execute(
            "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone():
            raise HTTPException(status_code=404, detail="Agenda item not found")

        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
            (item_id,),
        ).fetchone()[0]
        object_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{digest[:12]}_{safe_name}")
        _storage().put_object(
            _bucket(),
            object_key,
            io.BytesIO(data),
            length=len(data),
            content_type="text/plain; charset=utf-8",
        )
        conn.execute(
            "INSERT INTO agenda_documents "
            "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                item_id,
                next_pos,
                doc_title,
                safe_name,
                "text/plain; charset=utf-8",
                len(data),
                digest,
                object_key,
                user["id"],
            ),
        )
        _touch_agenda(conn, agenda_id)
        return _load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/items/{item_id}/generate-document", status_code=201)
def generate_document_from_template(
    agenda_id: int,
    item_id: int,
    body: GenerateDocIn,
    user: dict = Depends(get_staff_user),
):
    doc_title = body.title.strip()
    raw_body = body.body.strip()
    if not doc_title or not raw_body:
        raise HTTPException(status_code=400, detail="Document title and body are required")

    doc_num = body.doc_number.strip()
    eff_date = body.effective_date.strip()

    with pool.connection() as conn:
        ag_row = conn.execute(
            "SELECT meeting_date FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not ag_row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not conn.execute(
            "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone():
            raise HTTPException(status_code=404, detail="Agenda item not found")

        prefs = _load_preferences(conn)
        city_name = (prefs.get("city_name") or prefs.get("city_title") or "Municipality").strip()
        meeting_date_str = str(ag_row[0]) if ag_row[0] else ""
        rendered_body = (
            raw_body
            .replace("{{city_name}}", city_name)
            .replace("{{doc_number}}", doc_num or "TBD")
            .replace("{{title}}", doc_title)
            .replace("{{meeting_date}}", meeting_date_str or "TBD")
            .replace("{{effective_date}}", eff_date or meeting_date_str or "upon adoption")
        )

        pdf_bytes = render_legislative_document_pdf(
            city_name=city_name,
            doc_kind=body.doc_kind,
            doc_number=doc_num,
            title=doc_title,
            body=rendered_body,
            meeting_date=meeting_date_str,
            effective_date=eff_date,
            signatory_primary=body.signatory_primary,
            signatory_secondary=body.signatory_secondary,
        )

        label = f"{doc_num} — {doc_title}" if doc_num else doc_title
        slug = _SAFE_NAME_RE.sub("_", doc_num or doc_title).strip("._") or "document"
        safe_name = f"{slug[:60]}.pdf"
        digest = hashlib.sha256(pdf_bytes).hexdigest()
        object_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{digest[:12]}_{safe_name}")
        _storage().put_object(
            _bucket(),
            object_key,
            io.BytesIO(pdf_bytes),
            length=len(pdf_bytes),
            content_type="application/pdf",
        )

        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
            (item_id,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO agenda_documents "
            "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                item_id,
                next_pos,
                label,
                safe_name,
                "application/pdf",
                len(pdf_bytes),
                digest,
                object_key,
                user["id"],
            ),
        )
        if doc_num:
            conn.execute(
                "UPDATE agenda_items SET ordinance_number = %s WHERE id = %s AND agenda_id = %s",
                (doc_num, item_id, agenda_id),
            )
        _touch_agenda(conn, agenda_id)
        return _load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/items/{item_id}/adopt-to-code")
def adopt_ordinance_to_code(
    agenda_id: int,
    item_id: int,
    body: AdoptToCodeIn,
    user: dict = Depends(get_staff_user),
):
    """Adopt an ordinance agenda item and tag/update the corresponding City Code section."""
    sec_num = body.section_number.strip()
    if not sec_num:
        raise HTTPException(status_code=400, detail="section_number is required")

    with pool.connection() as conn:
        row = conn.execute(
            "SELECT i.title, i.description, i.ordinance_number, a.meeting_date "
            "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
            "WHERE i.id = %s AND i.agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda item not found")

        item_title, item_desc, item_ord_num, meeting_date = row
        ord_num = body.ordinance_number.strip() or (item_ord_num or "").strip()
        if not ord_num:
            raise HTTPException(status_code=400, detail="ordinance_number is required to tag City Code")

        eff_date = body.effective_date.strip() or (str(meeting_date) if meeting_date else "")
        sec_title = body.section_title.strip() or (item_title or "").strip()
        sec_body = body.body.strip() or (item_desc or "").strip()
        summary = body.change_summary.strip() or f"Adopted via {ord_num}"

        chap = conn.execute("SELECT id FROM code_chapters WHERE id = %s", (body.chapter_id,)).fetchone()
        if not chap:
            raise HTTPException(status_code=404, detail="Code chapter not found")

        existing = conn.execute(
            "SELECT id, body FROM code_sections WHERE chapter_id = %s AND section_number = %s",
            (body.chapter_id, sec_num),
        ).fetchone()
        if existing:
            sec_id, prev_body = existing
            new_body = sec_body if sec_body else prev_body
            conn.execute(
                "UPDATE code_sections SET title = COALESCE(NULLIF(%s, ''), title), "
                "body = %s, ordinance_ref = %s, effective_date = %s, is_published = %s, updated_at = now() "
                "WHERE id = %s",
                (sec_title, new_body, ord_num, eff_date, body.is_published, sec_id),
            )
            conn.execute(
                "INSERT INTO code_revisions "
                "(section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (sec_id, ord_num, eff_date, summary, prev_body, new_body, user["username"]),
            )
            action = "updated"
        else:
            inserted = conn.execute(
                "INSERT INTO code_sections "
                "(chapter_id, node_type, section_number, title, body, ordinance_ref, effective_date, is_published) "
                "VALUES (%s, 'section', %s, %s, %s, %s, %s, %s) RETURNING id",
                (body.chapter_id, sec_num, sec_title, sec_body, ord_num, eff_date, body.is_published),
            ).fetchone()
            sec_id = inserted[0]
            conn.execute(
                "INSERT INTO code_revisions "
                "(section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, '', %s, %s)",
                (sec_id, ord_num, eff_date, summary, sec_body, user["username"]),
            )
            action = "created"

        conn.execute(
            "UPDATE agenda_items SET ordinance_number = %s, "
            "minutes_action = COALESCE(NULLIF(minutes_action, ''), 'Adopted') "
            "WHERE id = %s AND agenda_id = %s",
            (ord_num, item_id, agenda_id),
        )
        _touch_agenda(conn, agenda_id)
        return {
            "status": "codified",
            "action": action,
            "section_id": sec_id,
            "chapter_id": body.chapter_id,
            "section_number": sec_num,
            "ordinance_ref": ord_num,
            "effective_date": eff_date,
        }


class ArchiveToRecordsIn(BaseModel):
    doc_number: str = ""
    category: str = "Resolution"
    title: str = ""
    counterparty: str = ""
    effective_date: str = ""
    expiration_date: str = ""
    is_public: bool = True
    notes: str = ""


@router.post("/{agenda_id}/items/{item_id}/archive-to-records", status_code=201)
def archive_agenda_item_to_records(
    agenda_id: int,
    item_id: int,
    body: ArchiveToRecordsIn,
    user: dict = Depends(get_staff_user),
):
    """Archive an agenda item (contract, resolution, etc.) and its attached files into Public Records."""
    from ..registry import is_module_enabled
    if not is_module_enabled("records"):
        raise HTTPException(status_code=404, detail='Module "records" is disabled')

    with pool.connection() as conn:
        row = conn.execute(
            "SELECT i.title, i.description, i.ordinance_number, a.meeting_date "
            "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
            "WHERE i.id = %s AND i.agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda item not found")

        item_title, item_desc, item_ord_num, meeting_date = row
        rec_title = body.title.strip() or item_title
        rec_cat = body.category.strip() or "Resolution"
        rec_doc_num = body.doc_number.strip() or (item_ord_num or "").strip()
        eff_date = body.effective_date.strip() or (meeting_date.isoformat() if meeting_date else "")
        notes = body.notes.strip() or (item_desc or "").strip()

        rec = conn.execute(
            "INSERT INTO repository_documents "
            "(doc_number, category, title, counterparty, effective_date, expiration_date, "
            " status, notes, is_public, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, 'active', %s, %s, %s) RETURNING id",
            (
                rec_doc_num,
                rec_cat,
                rec_title,
                body.counterparty.strip(),
                eff_date,
                body.expiration_date.strip(),
                notes,
                body.is_public,
                user["username"],
            ),
        ).fetchone()
        rec_id = rec[0]

        doc_rows = conn.execute(
            "SELECT id, title, filename, content_type, size_bytes, sha256, object_key "
            "FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
            (item_id,),
        ).fetchall()

        copied = 0
        for _, d_title, fname, ctype, sz, sha, src_key in doc_rows:
            obj = _storage().get_object(_bucket(), src_key)
            try:
                raw = obj.read()
            finally:
                obj.close()
                obj.release_conn()
            safe_name = _SAFE_NAME_RE.sub("_", fname or "document").strip("._") or "document"
            dest_key = tenant_object_key(f"records/{rec_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
            _storage().put_object(_bucket(), dest_key, io.BytesIO(raw), length=len(raw), content_type=ctype or "application/octet-stream")
            conn.execute(
                "INSERT INTO repository_files "
                "(document_id, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (rec_id, d_title or fname, fname, ctype or "application/octet-stream", len(raw), sha or hashlib.sha256(raw).hexdigest(), dest_key, user["username"]),
            )
            copied += 1

        _log_agenda_event(
            conn,
            agenda_id,
            "item_archived_to_records",
            user["username"],
            f"Archived '{rec_title}' to Public Records ({rec_cat}, {copied} file(s))",
        )
        _touch_agenda(conn, agenda_id)

    record_audit(user["username"], "agenda.archived_to_records", "agendas", agenda_id, f"Archived item #{item_id} to record #{rec_id} ({copied} files)")
    return {
        "record_id": rec_id,
        "doc_number": rec_doc_num,
        "category": rec_cat,
        "title": rec_title,
        "copied_files": copied,
    }


@router.patch("/{agenda_id}/items/{item_id}/documents/{doc_id}")
def update_document(
    agenda_id: int,
    item_id: int,
    doc_id: int,
    body: DocPatch,
    _: dict = Depends(get_staff_user),
):
    with pool.connection() as conn:
        cur = conn.execute(
            "SELECT d.id, d.position, d.filename, d.object_key, d.content_type FROM agenda_documents d "
            "JOIN agenda_items i ON i.id = d.agenda_item_id "
            "WHERE d.id = %s AND i.id = %s AND i.agenda_id = %s",
            (doc_id, item_id, agenda_id),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Document not found")

        dest_item_id = item_id
        if body.target_item_id is not None and body.target_item_id != item_id:
            if not conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (body.target_item_id, agenda_id),
            ).fetchone():
                raise HTTPException(status_code=404, detail="Target agenda item not found")
            dest_item_id = body.target_item_id

        if body.title is not None:
            new_title = body.title.strip()
            if not new_title:
                raise HTTPException(status_code=400, detail="Document title cannot be empty")
            conn.execute(
                "UPDATE agenda_documents SET title = %s WHERE id = %s",
                (new_title, doc_id),
            )

        if body.content is not None:
            fname_l = (cur[2] or "").lower()
            if not (fname_l.endswith(".txt") or fname_l.endswith(".md") or fname_l.endswith(".csv")):
                raise HTTPException(status_code=400, detail="Only text attachments can be edited inline")
            data = body.content.encode("utf-8")
            digest = hashlib.sha256(data).hexdigest()
            _storage().put_object(
                _bucket(),
                cur[3],
                io.BytesIO(data),
                length=len(data),
                content_type=cur[4] or "text/plain; charset=utf-8",
            )
            conn.execute(
                "UPDATE agenda_documents SET size_bytes = %s, sha256 = %s WHERE id = %s",
                (len(data), digest, doc_id),
            )

        if dest_item_id != item_id:
            next_pos = conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
                (dest_item_id,),
            ).fetchone()[0]
            conn.execute(
                "UPDATE agenda_documents SET agenda_item_id = %s, position = %s WHERE id = %s",
                (dest_item_id, next_pos, doc_id),
            )
            _renumber_docs(conn, item_id)

        if body.position is not None:
            ordered_ids = [
                r[0]
                for r in conn.execute(
                    "SELECT id FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
                    (dest_item_id,),
                ).fetchall()
            ]
            if doc_id in ordered_ids:
                ordered_ids.remove(doc_id)
                target_idx = max(0, min(body.position - 1, len(ordered_ids)))
                ordered_ids.insert(target_idx, doc_id)
                for idx, did in enumerate(ordered_ids, start=1):
                    conn.execute(
                        "UPDATE agenda_documents SET position = %s WHERE id = %s",
                        (idx, did),
                    )
        elif dest_item_id != item_id:
            _renumber_docs(conn, dest_item_id)

        _touch_agenda(conn, agenda_id)
        return _load_agenda(conn, agenda_id)



@router.delete("/{agenda_id}/items/{item_id}/documents/{doc_id}")
def delete_document(
    agenda_id: int, item_id: int, doc_id: int, _: dict = Depends(get_staff_user)
):
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM agenda_documents d USING agenda_items i "
            "WHERE d.id = %s AND d.agenda_item_id = i.id AND i.id = %s AND i.agenda_id = %s "
            "RETURNING d.object_key",
            (doc_id, item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        _renumber_docs(conn, item_id)
        _touch_agenda(conn, agenda_id)
        agenda = _load_agenda(conn, agenda_id)
    _remove_storage_objects([row[0]])
    return agenda


@router.get("/{agenda_id}/documents/{doc_id}/download")
def download_document(agenda_id: int, doc_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT d.filename, d.content_type, d.object_key "
            "FROM agenda_documents d "
            "JOIN agenda_items i ON i.id = d.agenda_item_id "
            "WHERE d.id = %s AND i.agenda_id = %s",
            (doc_id, agenda_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")

    filename, content_type, object_key = row
    try:
        obj = _storage().get_object(_bucket(), object_key)
    except Exception:
        raise HTTPException(status_code=404, detail="Document file not found")
    inline_types = ("application/pdf", "image/png", "image/jpeg")
    is_inline = content_type in inline_types or content_type.startswith(("text/plain", "text/markdown"))
    disp = "inline" if is_inline else "attachment"

    def stream():
        try:
            for chunk in obj.stream(65536):
                yield chunk
        finally:
            obj.close()
            obj.release_conn()

    return StreamingResponse(
        stream(),
        media_type=content_type,
        headers={"Content-Disposition": f'{disp}; filename="{filename}"', "X-Content-Type-Options": "nosniff"},
    )


@router.get("/{agenda_id}/documents/{doc_id}/pdf")
def view_document_as_pdf(agenda_id: int, doc_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
    if not agenda:
        raise HTTPException(status_code=404, detail="Agenda not found")

    target_item = None
    target_doc = None
    for it in agenda["items"]:
        for d in it["documents"]:
            if d["id"] == doc_id:
                target_item, target_doc = it, d
                break
        if target_doc:
            break
    if not target_doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        obj = _storage().get_object(_bucket(), target_doc["object_key"])
        try:
            raw = obj.read()
        finally:
            obj.close()
            obj.release_conn()
    except Exception:
        raise HTTPException(status_code=404, detail="Document file not found")

    pdf_bytes = render_single_document_pdf(target_item, target_doc, raw)
    base = os.path.splitext(target_doc["filename"])[0]
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{base}.pdf"'},
    )


def _build_packet_response(agenda: dict, prefs: dict, agenda_id: int, summary: bool, download: bool) -> Response:
    def fetch_doc(object_key: str) -> bytes:
        obj = _storage().get_object(_bucket(), object_key)
        try:
            return obj.read()
        finally:
            obj.close()
            obj.release_conn()

    uploaded_key = (agenda.get("uploaded_packet_key") or "").strip()
    if not summary and uploaded_key:
        pdf_bytes = fetch_doc(uploaded_key)
    else:
        pdf_bytes = build_agenda_packet_pdf(
            agenda,
            fetch_doc,
            include_item_cover_sheets=prefs["include_item_cover_sheets"],
            include_page_numbers=prefs["include_page_numbers"],
            preferences=prefs,
            summary_only=summary,
        )
    safe_title = _SAFE_NAME_RE.sub("_", agenda["title"]).strip("._") or f"agenda_{agenda_id}"
    suffix = "_agenda_only" if summary else "_packet"
    disp = "attachment" if download else "inline"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disp}; filename="{safe_title}{suffix}.pdf"'},
    )


def _build_minutes_response(agenda: dict, prefs: dict, agenda_id: int, download: bool) -> Response:
    def fetch_doc(object_key: str) -> bytes:
        obj = _storage().get_object(_bucket(), object_key)
        try:
            return obj.read()
        finally:
            obj.close()
            obj.release_conn()

    uploaded_key = (agenda.get("uploaded_minutes_key") or "").strip()
    if uploaded_key:
        pdf_bytes = fetch_doc(uploaded_key)
    else:
        pdf_bytes = build_minutes_pdf(
            agenda,
            fetch_doc,
            include_page_numbers=prefs["include_page_numbers"],
            preferences=prefs,
            watermark_draft=(agenda.get("minutes_status", "draft") != "approved"),
        )
    safe_title = _SAFE_NAME_RE.sub("_", agenda["title"]).strip("._") or f"agenda_{agenda_id}"
    disp = "attachment" if download else "inline"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disp}; filename="{safe_title}_minutes.pdf"'},
    )


_STANDALONE_PDF_KINDS = {
    "packet": {
        "key_col": "uploaded_packet_key",
        "name_col": "uploaded_packet_name",
        "text_col": "uploaded_packet_text",
        "has_field": "has_uploaded_packet",
        "name_field": "uploaded_packet_name",
        "default_filename": "agenda_packet.pdf",
        "key_prefix": "uploaded_packet",
        "upload_event": "packet_uploaded",
        "upload_label": "agenda",
        "revert_event": "packet_reverted",
        "revert_note": "Reverted to assembled agenda packet",
    },
    "minutes": {
        "key_col": "uploaded_minutes_key",
        "name_col": "uploaded_minutes_name",
        "text_col": "uploaded_minutes_text",
        "has_field": "has_uploaded_minutes",
        "name_field": "uploaded_minutes_name",
        "default_filename": "agenda_minutes.pdf",
        "key_prefix": "uploaded_minutes",
        "upload_event": "minutes_uploaded",
        "upload_label": "minutes",
        "revert_event": "minutes_reverted",
        "revert_note": "Reverted to generated minutes PDF",
    },
}


def _upload_standalone_agenda_pdf(
    agenda_id: int,
    file: UploadFile,
    user: dict,
    kind: Literal["packet", "minutes"],
) -> dict:
    """Validate, store, and attach a pre-built standalone PDF (packet or minutes) to an agenda."""
    cfg = _STANDALONE_PDF_KINDS[kind]
    raw = file.file.read(100 * 1024 * 1024 + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded PDF is empty")
    if len(raw) > 100 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Uploaded PDF exceeds 100 MB limit")
    if not raw.lstrip().startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded file must be a valid PDF")

    default_name = cfg["default_filename"]
    orig_name = _SAFE_NAME_RE.sub("_", os.path.basename(file.filename or default_name)).strip("._") or default_name
    if not orig_name.lower().endswith(".pdf"):
        orig_name = f"{orig_name}.pdf"

    new_key = tenant_object_key(f"agendas/{agenda_id}/{cfg['key_prefix']}_{uuid.uuid4().hex[:10]}.pdf")
    _storage().put_object(_bucket(), new_key, io.BytesIO(raw), length=len(raw), content_type="application/pdf")
    extracted_text = _extract_pdf_text(raw)

    key_col = cfg["key_col"]
    name_col = cfg["name_col"]
    text_col = cfg["text_col"]
    note = f"Uploaded standalone {cfg['upload_label']} PDF '{orig_name}'"
    old_key = ""
    with pool.connection() as conn:
        row = conn.execute(f"SELECT {key_col} FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
        if not row:
            try:
                _storage().remove_object(_bucket(), new_key)
            except Exception:
                pass
            raise HTTPException(status_code=404, detail="Agenda not found")
        old_key = row[0] or ""
        conn.execute(
            f"UPDATE agendas SET {key_col} = %s, {name_col} = %s, {text_col} = %s, updated_at = now() WHERE id = %s",
            (new_key, orig_name, extracted_text, agenda_id),
        )
        _log_agenda_event(conn, agenda_id, cfg["upload_event"], user["username"], note)

    if old_key and old_key != new_key:
        try:
            _storage().remove_object(_bucket(), old_key)
        except Exception:
            logger.warning("Failed removing old agenda PDF object", exc_info=True)
    record_audit(user["username"], f"agenda.{cfg['upload_event']}", "agendas", agenda_id, note)
    return {cfg["has_field"]: True, cfg["name_field"]: orig_name}


def _clear_standalone_agenda_pdf(
    agenda_id: int,
    user: dict,
    kind: Literal["packet", "minutes"],
) -> dict:
    """Remove a standalone uploaded PDF (packet or minutes) and revert to generated output."""
    cfg = _STANDALONE_PDF_KINDS[kind]
    key_col = cfg["key_col"]
    name_col = cfg["name_col"]
    text_col = cfg["text_col"]
    with pool.connection() as conn:
        row = conn.execute(f"SELECT {key_col} FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        old_key = row[0] or ""
        conn.execute(
            f"UPDATE agendas SET {key_col} = '', {name_col} = '', {text_col} = '', updated_at = now() WHERE id = %s",
            (agenda_id,),
        )
        if old_key:
            _log_agenda_event(conn, agenda_id, cfg["revert_event"], user["username"], cfg["revert_note"])

    if old_key:
        try:
            _storage().remove_object(_bucket(), old_key)
        except Exception:
            logger.warning("Failed removing old agenda PDF object", exc_info=True)
    record_audit(user["username"], f"agenda.{cfg['revert_event']}", "agendas", agenda_id, cfg["revert_note"])
    return {cfg["has_field"]: False, cfg["name_field"]: ""}


@router.post("/{agenda_id}/packet-pdf")
def upload_existing_agenda_packet_pdf(
    agenda_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(get_staff_user),
):
    """Upload a single pre-built agenda PDF to serve directly without assembling items."""
    return _upload_standalone_agenda_pdf(agenda_id, file, user, "packet")


@router.delete("/{agenda_id}/packet-pdf")
def clear_uploaded_agenda_packet_pdf(
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Remove the standalone uploaded packet PDF and revert to assembled packet generation."""
    return _clear_standalone_agenda_pdf(agenda_id, user, "packet")


@router.post("/{agenda_id}/minutes-pdf")
def upload_existing_minutes_pdf(
    agenda_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(get_staff_user),
):
    """Upload a single pre-built minutes PDF to serve directly instead of generating minutes."""
    return _upload_standalone_agenda_pdf(agenda_id, file, user, "minutes")


@router.delete("/{agenda_id}/minutes-pdf")
def clear_uploaded_minutes_pdf(
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Remove the standalone uploaded minutes PDF and revert to generated minutes PDF."""
    return _clear_standalone_agenda_pdf(agenda_id, user, "minutes")


@router.get("/public/{agenda_id}/packet.pdf", dependencies=[Depends(require_public_card_enabled("agendas"))])
def generate_public_agenda_pdf(
    agenda_id: int,
    download: bool = False,
    summary: bool = False,
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = _load_preferences(conn)
    return _build_packet_response(agenda, prefs, agenda_id, summary, download)


@router.get("/public/{agenda_id}/minutes.pdf", dependencies=[Depends(require_public_card_enabled("agendas"))])
def generate_public_minutes_pdf(
    agenda_id: int,
    download: bool = False,
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = _load_preferences(conn)
    return _build_minutes_response(agenda, prefs, agenda_id, download)


@router.get("/{agenda_id}/packet.pdf")
def generate_agenda_pdf(
    agenda_id: int,
    download: bool = False,
    summary: bool = False,
    user: dict = Depends(get_council_or_staff_user),
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage"):
            if not _is_council_finalized(conn, agenda_id):
                raise HTTPException(
                    status_code=403, detail="Access restricted to finalized agendas"
                )
        prefs = _load_preferences(conn)
    return _build_packet_response(agenda, prefs, agenda_id, summary, download)


@router.get("/{agenda_id}/minutes.pdf")
def generate_minutes_pdf(
    agenda_id: int,
    download: bool = False,
    user: dict = Depends(get_council_or_staff_user),
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = _load_preferences(conn)
    return _build_minutes_response(agenda, prefs, agenda_id, download)


@router.get("/{agenda_id}/packet.pdf/compliance")
def check_agenda_packet_pdf_compliance(
    agenda_id: int,
    summary: bool = False,
    user: dict = Depends(get_council_or_staff_user),
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = _load_preferences(conn)
    resp = _build_packet_response(agenda, prefs, agenda_id, summary, False)
    suffix = "Summary" if summary else "Packet"
    has_merged_binary = (not summary) and any(
        d.get("doc_type") in ("PDF", "XLSX", "PPTX")
        for item in agenda.get("items", [])
        for d in item.get("documents", [])
    )
    note = (
        "Reason: This combined packet merges external PDF, XLSX, or PPTX attachments, which strips PDF/UA tags during page merging. "
        "For 100% tagged output, publish the Summary PDF (or HTML agenda) and check individual attachments separately."
        if has_merged_binary else ""
    )
    return check_pdf_compliance(resp.body, f"{agenda['title']} ({suffix}).pdf", context_note=note)


@router.get("/{agenda_id}/minutes.pdf/compliance")
def check_agenda_minutes_pdf_compliance(
    agenda_id: int,
    user: dict = Depends(get_council_or_staff_user),
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = _load_preferences(conn)
    resp = _build_minutes_response(agenda, prefs, agenda_id, False)
    return check_pdf_compliance(resp.body, f"{agenda['title']} (Minutes).pdf")


class PublicCommentIn(BaseModel):
    agenda_item_id: int | None = None
    author_name: str = ""
    author_address: str = Field(default="", max_length=300)
    body: str = Field(..., max_length=5000)


class CommentStatusPatch(BaseModel):
    status: Literal["approved", "hidden"]


@router.get("/public/{agenda_id}", dependencies=[Depends(require_public_card_enabled("agendas"))])
def get_public_agenda_detail(agenda_id: int):
    with pool.connection() as conn:
        if not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=404, detail="Published agenda not found")
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        c_rows = conn.execute(
            "SELECT c.id, c.agenda_item_id, i.position, i.title, c.author_name, c.body, c.created_at "
            "FROM agenda_public_comments c "
            "LEFT JOIN agenda_items i ON i.id = c.agenda_item_id "
            "WHERE c.agenda_id = %s AND c.status = 'approved' "
            "ORDER BY c.id DESC",
            (agenda_id,),
        ).fetchall()
    return {
        "id": agenda["id"],
        "title": agenda["title"],
        "body": agenda["body"],
        "meeting_date": agenda["meeting_date"],
        "meeting_time": agenda["meeting_time"],
        "media_url": agenda["media_url"],
        "media_type": agenda["media_type"],
        "minutes_status": agenda["minutes_status"],
        "items": [
            {
                "id": it["id"],
                "position": it["position"],
                "title": it["title"],
                "description": it["description"],
                "section": it["section"],
                "presenter": it["presenter"],
                "recommended_motion": it["recommended_motion"],
                "video_timestamp": it.get("video_timestamp", ""),
            }
            for it in agenda["items"]
        ],
        "public_comments": [
            {
                "id": r[0],
                "agenda_item_id": r[1],
                "item_position": r[2],
                "item_title": r[3] or "",
                "author_name": r[4],
                "body": r[5],
                "created_at": r[6].isoformat() if r[6] else None,
            }
            for r in c_rows
        ],
    }


@router.post("/public/{agenda_id}/comments", status_code=201, dependencies=[Depends(require_public_card_enabled("agendas"))])
def submit_public_comment(
    agenda_id: int,
    body: PublicCommentIn,
    request: Request,
):
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in to submit an online public comment")
    comment_text = body.body.strip()
    if len(comment_text) < 3:
        raise HTTPException(status_code=400, detail="Please enter a comment of at least 3 characters")
    # Always attribute public comments to the authenticated account; never trust client-supplied author_name.
    author_name = user["username"]
    with pool.connection() as conn:
        if not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=404, detail="Published agenda not found")
        item_title = ""
        if body.agenda_item_id is not None:
            ok = conn.execute(
                "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (body.agenda_item_id, agenda_id),
            ).fetchone()
            if not ok:
                raise HTTPException(status_code=400, detail="Invalid agenda item selected")
            item_title = ok[0] or ""
        row = conn.execute(
            "INSERT INTO agenda_public_comments "
            "(agenda_id, agenda_item_id, author_user_id, author_name, author_email, author_address, body) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, created_at",
            (
                agenda_id,
                body.agenda_item_id,
                user["id"],
                author_name,
                user.get("email", ""),
                body.author_address.strip(),
                comment_text,
            ),
        ).fetchone()
    record_audit(user["username"], "agenda.public_comment_submitted", "agendas", agenda_id, f"Submitted public comment #{row[0]}")
    return {
        "id": row[0],
        "agenda_item_id": body.agenda_item_id,
        "item_title": item_title,
        "author_name": author_name,
        "body": comment_text,
        "created_at": row[1].isoformat() if row[1] else None,
        "status": "approved",
    }


@router.get("/{agenda_id}/comments")
def list_agenda_comments_staff(agenda_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT c.id, c.agenda_item_id, i.position, i.title, c.author_name, c.author_email, "
            "c.author_address, c.body, c.status, c.created_at "
            "FROM agenda_public_comments c "
            "LEFT JOIN agenda_items i ON i.id = c.agenda_item_id "
            "WHERE c.agenda_id = %s ORDER BY c.id DESC",
            (agenda_id,),
        ).fetchall()
    return [
        {
            "id": r[0],
            "agenda_item_id": r[1],
            "item_position": r[2],
            "item_title": r[3] or "",
            "author_name": r[4],
            "author_email": r[5],
            "author_address": r[6],
            "body": r[7],
            "status": r[8],
            "created_at": r[9].isoformat() if r[9] else None,
        }
        for r in rows
    ]


@router.patch("/{agenda_id}/comments/{comment_id}")
def update_agenda_comment_status(
    agenda_id: int,
    comment_id: int,
    body: CommentStatusPatch,
    user: dict = Depends(get_staff_user),
):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE agenda_public_comments SET status = %s WHERE id = %s AND agenda_id = %s RETURNING id",
            (body.status, comment_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Comment not found")
    record_audit(user["username"], "agenda.comment_moderated", "agendas", agenda_id, f"Comment #{comment_id} -> {body.status}")
    return {"id": comment_id, "status": body.status}


@router.delete("/{agenda_id}/comments/{comment_id}")
def delete_agenda_comment(
    agenda_id: int,
    comment_id: int,
    user: dict = Depends(get_staff_user),
):
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM agenda_public_comments WHERE id = %s AND agenda_id = %s RETURNING id",
            (comment_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Comment not found")
    record_audit(user["username"], "agenda.comment_deleted", "agendas", agenda_id, f"Deleted comment #{comment_id}")
    return {"deleted": True}


@router.get("/{agenda_id}/documents/{doc_id}/compliance")
def check_agenda_document_pdf_compliance(
    agenda_id: int,
    doc_id: int,
    user: dict = Depends(get_staff_user),
):
    resp = view_document_as_pdf(agenda_id, doc_id, user)
    return check_pdf_compliance(resp.body, f"document_{doc_id}.pdf")


@router.post("/{agenda_id}/generate-minutes-draft")
def generate_minutes_draft(
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Auto-populate draft minutes text from attendance, motions, roll-call votes, and ordinances."""
    with pool.connection() as conn:
        ag = _load_agenda(conn, agenda_id)
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        lines = [
            f"DRAFT MINUTES — {ag['title']} ({ag.get('body') or 'Governing Body'})",
            f"Meeting Date: {ag.get('meeting_date') or 'TBD'}  Time: {ag.get('meeting_time') or 'TBD'}",
        ]
        if ag.get("minutes_attendance"):
            lines.append(f"Attendance: {ag['minutes_attendance']}")
        lines.append("")
        for it in ag.get("items") or []:
            ord_tag = f" [{it['ordinance_number']}]" if it.get("ordinance_number") else ""
            lines.append(f"{it['position']}. {it['title']}{ord_tag}")
            if it.get("minutes_motion_by") or it.get("minutes_second_by"):
                lines.append(
                    f"   Motion: {it.get('minutes_motion_by') or '—'} | Second: {it.get('minutes_second_by') or '—'}"
                )
            rc = it.get("minutes_roll_call") or []
            if rc:
                tally = ", ".join(f"{e.get('member')}: {str(e.get('vote') or '').upper()}" for e in rc)
                lines.append(f"   Roll Call ({it.get('minutes_vote') or ''}): {tally}")
            elif it.get("minutes_vote"):
                lines.append(f"   Vote: {it['minutes_vote']}")
            if it.get("minutes_action"):
                lines.append(f"   Action: {it['minutes_action']}")
            if it.get("minutes_notes"):
                lines.append(f"   Notes: {it['minutes_notes']}")
            lines.append("")
        draft_text = "\n".join(lines).strip()
        conn.execute(
            "UPDATE agendas SET minutes_notes = %s, minutes_status = 'draft', updated_at = now() WHERE id = %s",
            (draft_text, agenda_id),
        )
        updated = _load_agenda(conn, agenda_id)
    record_audit(user["username"], "agenda.generate_minutes_draft", "agendas", agenda_id, "Auto-generated draft minutes")
    return updated
