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
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import logging
import os
import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from psycopg import sql
from pydantic import BaseModel, Field

from ..env import settings as env_settings
from ..agenda_pdf import build_agenda_packet_pdf, build_minutes_pdf
from ..agenda_pdf.packet_and_minutes import (
    MINUTES_DRAFT_END,
    PDF_RENDERER_VERSION,
    _resolve_minutes_base_url,
)
from ..audit import record_audit
from ..auth.sessions import current_user, db_user_id
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..db import pool
from ..storage import safe_inline_media_type, staged_object
from ..mail import send_notification_email
from ..public_names import comment_display_name, public_author_name
from ..pdf_check import _PDF_CHECK_SEMAPHORE, _TENANT_CHECK_LIMITER, check_pdf_compliance
from ..registry import is_module_enabled, is_public_card_enabled, require_public_card_enabled
from ..render_limits import render_gate
from ..tenancy import get_current_tenant_schema, get_current_tenant_slug, tenant_context, tenant_object_key
from .helpers import (
    _final_category_names,
    _is_council_finalized,
    _load_agenda,
    _load_preferences,
    _log_agenda_event,
    _require_agenda_not_finalized,
    _require_minutes_editable,
    get_agenda_viewer_user,
    get_staff_user,
)
from .schema import (
    _SAFE_NAME_RE,
    _bucket,
    _extract_pdf_text,
    _storage,
)
from .. import storage
from . import item_documents

router = APIRouter()
logger = logging.getLogger(__name__)



def _fetch_storage_bytes(object_key: str) -> bytes:
    obj = storage.get_object_or_404(_bucket(), object_key, detail="Agenda file not found")
    try:
        return storage.read_object_limited(obj, 100 * 1024 * 1024, detail="Agenda file exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()


def _is_finalized_agenda(agenda: dict) -> bool:
    return bool(agenda.get("finalized_at") or str(agenda.get("status") or "").lower().startswith("finalized"))


def _agenda_pdf_cache_key(agenda: dict, prefs: dict, kind: str) -> str:
    payload = {
        "kind": kind,
        "id": agenda.get("id"),
        "title": agenda.get("title"),
        "body": agenda.get("body"),
        "meeting_date": agenda.get("meeting_date"),
        "meeting_time": agenda.get("meeting_time"),
        "status": agenda.get("status"),
        "finalized_at": agenda.get("finalized_at"),
        "minutes_status": agenda.get("minutes_status"),
        "minutes_attendance": agenda.get("minutes_attendance"),
        "minutes_notes": agenda.get("minutes_notes"),
        "items": [
            {
                "id": it.get("id"),
                "position": it.get("position"),
                "section": it.get("section"),
                "title": it.get("title"),
                "description": it.get("description"),
                "presenter": it.get("presenter"),
                "recommended_motion": it.get("recommended_motion"),
                "fiscal_impact": it.get("fiscal_impact"),
                "minutes_action": it.get("minutes_action"),
                "minutes_motion_by": it.get("minutes_motion_by"),
                "minutes_second_by": it.get("minutes_second_by"),
                "minutes_vote": it.get("minutes_vote"),
                "minutes_notes": it.get("minutes_notes"),
                "minutes_roll_call": it.get("minutes_roll_call"),
                "ordinance_number": it.get("ordinance_number"),
                "revision_status": it.get("revision_status"),
                "documents": [
                    {
                        "id": d.get("id"),
                        "position": d.get("position"),
                        "title": d.get("title"),
                        "doc_type": d.get("doc_type"),
                        "sha256": d.get("sha256"),
                        "object_key": d.get("object_key"),
                    }
                    for d in (it.get("documents") or [])
                ],
            }
            for it in (agenda.get("items") or [])
        ],
        "prefs": prefs,
    }
    # Approved minutes are the official record and are not re-rendered when templates change (an open
    # legal question), so their key stays exactly as it was. Everything else picks up template fixes.
    if kind != "minutes" or agenda.get("minutes_status") != "approved":
        payload["renderer"] = PDF_RENDERER_VERSION
    if kind == "packet":
        payload["base_url"] = _resolve_minutes_base_url()  # attachment links are absolute
        payload["attachments"] = [
            [d.get("id"), d.get("alt_text") or "", d.get("accessible_url") or ""]
            for it in (agenda.get("items") or [])
            for d in (it.get("documents") or [])
        ]
    fp = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:24]
    return tenant_object_key(f"agendas/{agenda.get('id')}/pdf_cache/{kind}_{fp}.pdf")


def _add_accessible_urls(agenda: dict) -> None:
    """Note which PDF attachments have an approved web version, so the packet can link to it."""
    pdf_docs = {
        d["id"]: d
        for it in (agenda.get("items") or [])
        for d in (it.get("documents") or [])
        if d.get("doc_type") == "PDF"
    }
    if not pdf_docs:
        return
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT source_id FROM accessible_html_companions "
            "WHERE source_type = 'agenda_document' AND status = 'approved' AND source_id = ANY(%s)",
            (list(pdf_docs),),
        ).fetchall()
    for (doc_id,) in rows:
        pdf_docs[doc_id]["accessible_url"] = f"/api/pdf/public/companions/agenda_document/{doc_id}"


def _cached_or_rendered_pdf(
    agenda: dict, prefs: dict, kind: str, render: Callable[[], bytes], public: bool
) -> bytes:
    """Return the stored PDF of a finalized agenda, or make it once for everyone asking for it."""
    key = _agenda_pdf_cache_key(agenda, prefs, kind)
    finalized = _is_finalized_agenda(agenda)
    if finalized:
        try:
            return _fetch_storage_bytes(key)
        except Exception:
            logger.warning("Could not read a stored file; trying the next place", exc_info=True)

    def render_and_store() -> bytes:
        pdf_bytes = render()
        if finalized:
            try:
                with staged_object(
                    _storage(),
                    _bucket(),
                    key,
                    io.BytesIO(pdf_bytes),
                    length=len(pdf_bytes),
                    content_type="application/pdf",
                ):
                    pass
            except Exception:
                logger.debug("Failed to cache agenda PDF %s", key, exc_info=True)
        return pdf_bytes

    return render_gate.run(f"{get_current_tenant_slug() or 'default'}:{key}", render_and_store, public=public)


def _get_or_render_packet_bytes(agenda: dict, prefs: dict, summary: bool, *, public: bool = False) -> bytes:
    uploaded_key = (agenda.get("uploaded_packet_key") or "").strip()
    if not summary and uploaded_key:
        return _fetch_storage_bytes(uploaded_key)

    if not summary:
        _add_accessible_urls(agenda)  # before the cache key, which covers what the packet links to

    def render() -> bytes:
        return build_agenda_packet_pdf(
            agenda,
            _fetch_storage_bytes,
            include_item_cover_sheets=prefs["include_item_cover_sheets"],
            include_page_numbers=prefs["include_page_numbers"],
            preferences=prefs,
            summary_only=summary,
        )

    return _cached_or_rendered_pdf(agenda, prefs, "summary" if summary else "packet", render, public)


def _get_or_render_minutes_bytes(agenda: dict, prefs: dict, *, public: bool = False) -> bytes:
    uploaded_key = (agenda.get("uploaded_minutes_key") or "").strip()
    if uploaded_key:
        return _fetch_storage_bytes(uploaded_key)

    def render() -> bytes:
        return build_minutes_pdf(
            agenda,
            _fetch_storage_bytes,
            include_page_numbers=prefs["include_page_numbers"],
            preferences=prefs,
            watermark_draft=(agenda.get("minutes_status", "draft") != "approved"),
        )

    return _cached_or_rendered_pdf(agenda, prefs, "minutes", render, public)


def prewarm_finalized_agenda_pdfs(agenda_id: int) -> None:
    """Pre-render and cache summary, full packet, and minutes PDFs for a finalized agenda."""
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda or not _is_finalized_agenda(agenda):
            return
        prefs = _load_preferences(conn)
    _get_or_render_packet_bytes(agenda, prefs, summary=True)
    _get_or_render_packet_bytes(agenda, prefs, summary=False)
    _get_or_render_minutes_bytes(agenda, prefs)


def prewarm_finalized_agenda_pdfs_async(agenda_id: int) -> None:
    """Fire-and-forget background pre-generation of finalized agenda & packet PDFs."""
    if env_settings.civicdesk_test_pg.strip() == "1":
        return
    tenant_slug = get_current_tenant_slug()
    tenant_schema = get_current_tenant_schema()

    def _run() -> None:
        try:
            with tenant_context(tenant_slug, tenant_schema):
                prewarm_finalized_agenda_pdfs(agenda_id)
        except Exception:
            logger.debug("Background PDF prewarm failed for agenda %s", agenda_id, exc_info=True)

    _PREWARM_EXECUTOR.submit(_run)


_PREWARM_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pdf-prewarm")


def _build_packet_response(
    agenda: dict,
    prefs: dict,
    agenda_id: int,
    summary: bool,
    download: bool,
    *,
    public_cache: bool = False,
) -> Response:
    pdf_bytes = _get_or_render_packet_bytes(agenda, prefs, summary=summary, public=public_cache)
    safe_title = _SAFE_NAME_RE.sub("_", agenda["title"]).strip("._") or f"agenda_{agenda_id}"
    suffix = "_agenda_only" if summary else "_packet"
    disp = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": f'{disp}; filename="{safe_title}{suffix}.pdf"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=60, stale-while-revalidate=300" if public_cache else "private, no-store",
    }
    if public_cache:
        headers["Vary"] = "Host"
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)


def _build_minutes_response(
    agenda: dict,
    prefs: dict,
    agenda_id: int,
    download: bool,
    *,
    public_cache: bool = False,
) -> Response:
    pdf_bytes = _get_or_render_minutes_bytes(agenda, prefs, public=public_cache)
    safe_title = _SAFE_NAME_RE.sub("_", agenda["title"]).strip("._") or f"agenda_{agenda_id}"
    disp = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": f'{disp}; filename="{safe_title}_minutes.pdf"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=60, stale-while-revalidate=300" if public_cache else "private, no-store",
    }
    if public_cache:
        headers["Vary"] = "Host"
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)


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


def _in_final_category(conn, agenda_id: int) -> bool:
    """Whether the agenda's category is marked as final now, even if it was not when the agenda was put there.

    Only for protecting files: `_is_council_finalized` alone decides what the public can open.
    """
    row = conn.execute("SELECT status FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    return bool(row) and row[0] in _final_category_names(conn)


def _upload_standalone_agenda_pdf(  # noqa: C901, PLR0912, PLR0915
    agenda_id: int,
    file: UploadFile,
    user: dict,
    kind: Literal["packet", "minutes"],
    override_reason: str = "",
) -> dict:
    """Validate, store, and attach a pre-built standalone PDF (packet or minutes) to an agenda."""
    require_not_demo_mode(f"Uploading agenda {kind} PDF")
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

    key_col = cfg["key_col"]
    name_col = cfg["name_col"]
    text_col = cfg["text_col"]
    with pool.connection() as conn:
        pre = conn.execute(
            "SELECT status, finalized_at, minutes_status FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not pre:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if user.get("role") != "admin":
            if kind == "packet" and (_is_council_finalized(conn, agenda_id) or _in_final_category(conn, agenda_id)):
                raise HTTPException(status_code=409, detail="Finalized agenda packet PDF can only be replaced by an administrator")
            if kind == "minutes" and (pre[2] or "") == "approved":
                raise HTTPException(status_code=409, detail="Approved minutes PDF can only be replaced by an administrator")
        from ..pdf_companions import enforce_pdf_upload_policy
        enforce_pdf_upload_policy(
            conn,
            user,
            f"agenda_{kind}",
            agenda_id,
            raw,
            filename=orig_name,
            override_reason=override_reason,
        )

    new_key = tenant_object_key(f"agendas/{agenda_id}/{cfg['key_prefix']}_{uuid.uuid4().hex[:10]}.pdf")
    with staged_object(_storage(), _bucket(), new_key, io.BytesIO(raw), length=len(raw), content_type="application/pdf"):
        extracted_text = _extract_pdf_text(raw)

        note = f"Uploaded standalone {cfg['upload_label']} PDF '{orig_name}'"
        old_key = ""
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                sql.SQL("SELECT {}, minutes_status FROM agendas WHERE id = %s FOR UPDATE").format(sql.Identifier(key_col)),
                (agenda_id,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Agenda not found")
            if user.get("role") != "admin":
                if kind == "packet" and (_is_council_finalized(conn, agenda_id) or _in_final_category(conn, agenda_id)):
                    raise HTTPException(status_code=409, detail="Finalized agenda packet PDF can only be replaced by an administrator")
                if kind == "minutes" and (row[1] or "") == "approved":
                    raise HTTPException(status_code=409, detail="Approved minutes PDF can only be replaced by an administrator")
            old_key = row[0] or ""
            conn.execute(
                sql.SQL(
                    "UPDATE agendas SET {} = %s, {} = %s, {} = %s, updated_at = now() WHERE id = %s"
                ).format(sql.Identifier(key_col), sql.Identifier(name_col), sql.Identifier(text_col)),
                (new_key, orig_name, extracted_text, agenda_id),
            )
            from ..pdf_companions import mark_companion_stale_if_changed
            mark_companion_stale_if_changed(conn, f"agenda_{kind}", agenda_id, hashlib.sha256(raw).hexdigest())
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
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            sql.SQL("SELECT {}, status, finalized_at, minutes_status FROM agendas WHERE id = %s FOR UPDATE").format(sql.Identifier(key_col)),
            (agenda_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if user.get("role") != "admin":
            if kind == "packet" and (_is_council_finalized(conn, agenda_id) or _in_final_category(conn, agenda_id)):
                raise HTTPException(status_code=409, detail="Finalized agenda packet PDF can only be reverted by an administrator")
            if kind == "minutes" and (row[3] or "") == "approved":
                raise HTTPException(status_code=409, detail="Approved minutes PDF can only be reverted by an administrator")
        old_key = row[0] or ""
        conn.execute(
            sql.SQL(
                "UPDATE agendas SET {} = '', {} = '', {} = '', updated_at = now() WHERE id = %s"
            ).format(sql.Identifier(key_col), sql.Identifier(name_col), sql.Identifier(text_col)),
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
    override_reason: str = Form("", max_length=500),
    user: dict = Depends(get_staff_user),
):
    """Upload a single pre-built agenda PDF to serve directly without assembling items."""
    return _upload_standalone_agenda_pdf(agenda_id, file, user, "packet", override_reason=override_reason)


@router.delete("/{agenda_id}/packet-pdf")
def clear_uploaded_agenda_packet_pdf(
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Remove the standalone uploaded packet PDF and revert to assembled packet generation."""
    # audit-exempt: _clear_standalone_agenda_pdf calls record_audit()
    require_not_demo_mode("Deleting uploaded agenda packets")
    return _clear_standalone_agenda_pdf(agenda_id, user, "packet")


@router.post("/{agenda_id}/minutes-pdf")
def upload_existing_minutes_pdf(
    agenda_id: int,
    file: UploadFile = File(...),
    override_reason: str = Form("", max_length=500),
    user: dict = Depends(get_staff_user),
):
    """Upload a single pre-built minutes PDF to serve directly instead of generating minutes."""
    return _upload_standalone_agenda_pdf(agenda_id, file, user, "minutes", override_reason=override_reason)


@router.delete("/{agenda_id}/minutes-pdf")
def clear_uploaded_minutes_pdf(
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Remove the standalone uploaded minutes PDF and revert to generated minutes PDF."""
    # audit-exempt: _clear_standalone_agenda_pdf calls record_audit()
    require_not_demo_mode("Deleting uploaded minutes PDFs")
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
    return _build_packet_response(agenda, prefs, agenda_id, summary, download, public_cache=True)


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
        if (agenda.get("minutes_status") or "draft") != "approved":
            raise HTTPException(status_code=403, detail="Minutes are not yet approved for public viewing")
        prefs = _load_preferences(conn)
    return _build_minutes_response(agenda, prefs, agenda_id, download, public_cache=True)


@router.get("/public/{agenda_id}/documents/{doc_id}/file")
def get_packet_attachment_file(agenda_id: int, doc_id: int, request: Request):
    """One PDF attachment, as linked from the packet, visible to exactly those who can see that packet.

    Anonymous readers: finalized agendas whose packet is the assembled one. An uploaded packet replaces
    the assembled one (and may leave attachments out), so its attachments are not published this way.
    """
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT d.filename, d.object_key, a.uploaded_packet_key "
            "FROM agenda_documents d JOIN agenda_items i ON i.id = d.agenda_item_id "
            "JOIN agendas a ON a.id = i.agenda_id WHERE d.id = %s AND a.id = %s",
            (doc_id, agenda_id),
        ).fetchone()
        finalized = bool(row) and _is_council_finalized(conn, agenda_id)
    public = (
        finalized
        and not (row[2] or "").strip()
        and is_module_enabled("agendas")
        and is_public_card_enabled("agendas")
    )
    if not public:
        user = current_user(request)
        allowed = bool(user) and (
            has_permission(user, "agendas.manage")
            or (finalized and has_permission(user, "agendas.view"))
        )
        if not allowed:
            raise HTTPException(status_code=404, detail="Attachment not found")
    if not row or not (row[0] or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=404, detail="Attachment not found")
    data = _fetch_storage_bytes(row[1])
    media_type, disposition = safe_inline_media_type(data, "application/pdf")
    name = _SAFE_NAME_RE.sub("_", os.path.basename(row[0])).strip("._") or f"attachment-{doc_id}.pdf"
    headers = {
        "Content-Disposition": f'{disposition}; filename="{name}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=60" if public else "private, no-store",
    }
    if public:
        headers["Vary"] = "Host"
    return Response(content=data, media_type=media_type, headers=headers)


@router.get("/{agenda_id}/packet.pdf")
def generate_agenda_pdf(
    agenda_id: int,
    download: bool = False,
    summary: bool = False,
    user: dict = Depends(get_agenda_viewer_user),
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not _is_council_finalized(conn, agenda_id):
            raise HTTPException(
                status_code=403, detail="Access restricted to finalized agendas"
            )
        prefs = _load_preferences(conn)
    return _build_packet_response(agenda, prefs, agenda_id, summary, download)


@router.get("/{agenda_id}/minutes.pdf")
def generate_minutes_pdf(
    agenda_id: int,
    download: bool = False,
    user: dict = Depends(get_agenda_viewer_user),
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = _load_preferences(conn)
    return _build_minutes_response(agenda, prefs, agenda_id, download)


def _run_guarded_pdf_compliance(render_and_check):
    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_CHECK_LIMITER.acquire(tenant_slug):
        raise HTTPException(
            status_code=429,
            detail="Too many concurrent PDF compliance checks for this organization. Please retry shortly.",
        )
    try:
        if not _PDF_CHECK_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(
                status_code=429,
                detail="Too many concurrent PDF compliance checks. Please retry shortly.",
            )
        try:
            return render_and_check()
        finally:
            _PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)


@router.get("/{agenda_id}/packet.pdf/compliance")
def check_agenda_packet_pdf_compliance(
    agenda_id: int,
    summary: bool = False,
    user: dict = Depends(get_agenda_viewer_user),
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = _load_preferences(conn)
    suffix = "Summary" if summary else "Packet"
    note = (
        "PDF attachments are linked from the packet, not merged into it. Check each attachment separately."
        if not summary and any(
            d.get("doc_type") == "PDF" for item in agenda.get("items", []) for d in item.get("documents", [])
        )
        else ""
    )
    def _run():
        resp = _build_packet_response(agenda, prefs, agenda_id, summary, False)
        return check_pdf_compliance(resp.body, f"{agenda['title']} ({suffix}).pdf", context_note=note)
    return _run_guarded_pdf_compliance(_run)


@router.get("/{agenda_id}/minutes.pdf/compliance")
def check_agenda_minutes_pdf_compliance(
    agenda_id: int,
    user: dict = Depends(get_agenda_viewer_user),
):
    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = _load_preferences(conn)
    def _run():
        resp = _build_minutes_response(agenda, prefs, agenda_id, False)
        return check_pdf_compliance(resp.body, f"{agenda['title']} (Minutes).pdf")
    return _run_guarded_pdf_compliance(_run)


class PublicCommentIn(BaseModel):
    agenda_item_id: int | None = None
    author_name: str = Field(default="", max_length=200)
    author_address: str = Field(default="", max_length=300)
    body: str = Field(..., max_length=5000)


class CommentStatusPatch(BaseModel):
    status: Literal["approved", "hidden"]


@router.get("/public/{agenda_id}", dependencies=[Depends(require_public_card_enabled("agendas"))])
def get_public_agenda_detail(agenda_id: int, response: Response):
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
            "ORDER BY c.id DESC LIMIT 200",
            (agenda_id,),
        ).fetchall()
    response.headers["Cache-Control"] = "public, max-age=15, stale-while-revalidate=30"
    response.headers["Vary"] = "Host"
    return {
        "id": agenda["id"],
        "title": agenda["title"],
        "body": agenda["body"],
        "meeting_date": agenda["meeting_date"],
        "meeting_time": agenda["meeting_time"],
        "media_url": agenda["media_url"],
        "media_type": agenda["media_type"],
        # Unreviewed text is not shown to residents.
        "media_transcript": agenda["media_transcript"] if agenda["media_captions_confirmed"] else "",
        "has_transcript": agenda["has_transcript"],
        "has_captions": agenda["has_captions"],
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
                "author_name": public_author_name(r[4]),
                "body": r[5],
                "created_at": r[6].isoformat() if r[6] else None,
            }
            for r in c_rows
        ],
    }


_MAX_CAPTION_BYTES = 2 * 1024 * 1024


@router.post("/{agenda_id}/captions")
def upload_media_captions(agenda_id: int, file: UploadFile = File(...), user: dict = Depends(get_staff_user)):
    """Attach a WebVTT caption file to the meeting recording."""
    require_not_demo_mode("Uploading caption files")
    raw = file.file.read(_MAX_CAPTION_BYTES + 1)
    if len(raw) > _MAX_CAPTION_BYTES:
        raise HTTPException(status_code=413, detail="Caption files cannot exceed 2 MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Caption files must be UTF-8 text") from None
    if not re.match(r"WEBVTT(\s|$)", text) or "-->" not in text or "\x00" in text:
        raise HTTPException(status_code=400, detail="Upload a WebVTT (.vtt) caption file with timed captions")
    name = os.path.basename(file.filename or "captions.vtt")[:200]
    with pool.connection() as conn, conn.transaction():
        # On an unpublished agenda the new file still has to be checked.
        row = conn.execute(
            "UPDATE agendas SET media_captions_vtt = %s, media_captions_name = %s, "
            "media_captions_confirmed = media_captions_confirmed AND finalized_at IS NOT NULL, updated_at = now() "
            "WHERE id = %s AND media_url <> '' RETURNING id",
            (text, name, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Save the meeting media URL before uploading captions")
        loaded = _load_agenda(conn, agenda_id)
    record_audit(user["username"], "agenda.captions_uploaded", "agendas", str(agenda_id), f"Uploaded captions {name}")
    return loaded


@router.delete("/{agenda_id}/captions")
def delete_media_captions(agenda_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Removing caption files")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "UPDATE agendas SET media_captions_vtt = '', media_captions_name = '', "
            "media_captions_confirmed = media_captions_confirmed AND finalized_at IS NOT NULL, updated_at = now() "
            "WHERE id = %s RETURNING id",
            (agenda_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        loaded = _load_agenda(conn, agenda_id)
    record_audit(user["username"], "agenda.captions_removed", "agendas", str(agenda_id), "Removed caption file")
    return loaded


@router.get("/public/{agenda_id}/captions.vtt", dependencies=[Depends(require_public_card_enabled("agendas"))])
def get_public_media_captions(agenda_id: int):
    with pool.connection() as conn:
        row = None
        if _is_council_finalized(conn, agenda_id):
            row = conn.execute(
                "SELECT media_captions_vtt FROM agendas WHERE id = %s AND media_captions_confirmed", (agenda_id,)
            ).fetchone()
    if not row or not row[0]:
        raise HTTPException(status_code=404, detail="Captions not found")
    return Response(content=row[0], media_type="text/vtt; charset=utf-8", headers={"Cache-Control": "public, max-age=60"})


_MAX_PUBLIC_COMMENTS_PER_AGENDA = 200
_MAX_PUBLIC_COMMENTS_PER_USER_PER_AGENDA = 10
_COMMENT_NOTIFY_COOLDOWN_SECONDS = 300.0
_COMMENT_NOTIFY_LAST: dict[tuple[str, int], float] = {}
_COMMENT_NOTIFY_LOCK = __import__("threading").Lock()


def _should_send_comment_notification(agenda_id: int) -> bool:
    now = __import__("time").monotonic()
    key = (get_current_tenant_slug() or "default", agenda_id)
    with _COMMENT_NOTIFY_LOCK:
        last = _COMMENT_NOTIFY_LAST.get(key)
        if last is not None and now - last < _COMMENT_NOTIFY_COOLDOWN_SECONDS:
            return False
        _COMMENT_NOTIFY_LAST[key] = now
        return True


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
    with pool.connection() as conn, conn.transaction():
        if not _is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=404, detail="Published agenda not found")
        # The comment is always tied to the signed-in account; the typed name only sets what the public sees.
        try:
            author_name = comment_display_name(conn, user, body.author_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        conn.execute("SELECT id FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))
        total_cnt = conn.execute(
            "SELECT COUNT(*) FROM agenda_public_comments WHERE agenda_id = %s AND status != 'hidden'",
            (agenda_id,),
        ).fetchone()[0]
        if int(total_cnt or 0) >= _MAX_PUBLIC_COMMENTS_PER_AGENDA:
            raise HTTPException(status_code=429, detail="Public comment limit reached for this agenda")
        user_cnt = conn.execute(
            "SELECT COUNT(*) FROM agenda_public_comments WHERE agenda_id = %s AND author_user_id = %s",
            (agenda_id, user["id"]),
        ).fetchone()[0]
        if int(user_cnt or 0) >= _MAX_PUBLIC_COMMENTS_PER_USER_PER_AGENDA:
            raise HTTPException(status_code=429, detail="You have reached the public comment limit for this agenda")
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
                db_user_id(user),
                author_name,
                user.get("email", ""),
                body.author_address.strip(),
                comment_text,
            ),
        ).fetchone()
        if _should_send_comment_notification(agenda_id):
            send_notification_email(
                "agendas_public_comment",
                f"[DocketHall] New Public Comment on Agenda #{agenda_id}",
                f"Author: {author_name}\nAccount: {user['username']}\nItem: {item_title or 'General Comment'}\nComment: {comment_text}",
                link_path=f"/app#agendas/{agenda_id}",
                request=request,
                conn=conn,
            )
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
            "c.author_address, c.body, c.status, c.created_at, u.username "
            "FROM agenda_public_comments c "
            "LEFT JOIN agenda_items i ON i.id = c.agenda_item_id "
            "LEFT JOIN users u ON u.id = c.author_user_id "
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
            "author_username": r[10] or "",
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
    require_not_demo_mode("Deleting agenda public comments")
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

    def _run():
        resp = item_documents.view_document_as_pdf(agenda_id, doc_id, user)
        return check_pdf_compliance(resp.body, f"document_{doc_id}.pdf")
    return _run_guarded_pdf_compliance(_run)


_GENERATED_DRAFT_RE = re.compile(
    r"^DRAFT MINUTES — (?:(?!^DRAFT MINUTES — ).)*?^" + re.escape(MINUTES_DRAFT_END) + r"[ \t]*$",
    re.MULTILINE | re.DOTALL,
)


def _notes_outside_draft(notes: str) -> str:
    """Return the meeting notes without a previously generated draft, keeping everything typed by staff."""
    kept = [part.strip() for part in _GENERATED_DRAFT_RE.split(notes or "")]
    return "\n".join(part for part in kept if part)


@router.post("/{agenda_id}/generate-minutes-draft")
def generate_minutes_draft(  # noqa: C901
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Auto-populate draft minutes from attendance, motions and votes, below the notes already recorded."""
    with pool.connection() as conn, conn.transaction():
        # Lock first so a concurrent approval is seen rather than undone.
        conn.execute("SELECT 1 FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))
        ag = _load_agenda(conn, agenda_id)
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if ag.get("minutes_status") == "approved":
            raise HTTPException(status_code=409, detail="Approved minutes cannot be overwritten with an auto-generated draft")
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
        draft_text = "\n".join(lines).strip() + f"\n\n{MINUTES_DRAFT_END}"
        kept_notes = _notes_outside_draft(ag.get("minutes_notes") or "")
        if kept_notes:
            draft_text = f"{kept_notes}\n\n{draft_text}"
        conn.execute(
            "UPDATE agendas SET minutes_notes = %s, minutes_status = 'draft', updated_at = now() WHERE id = %s",
            (draft_text, agenda_id),
        )
        updated = _load_agenda(conn, agenda_id)
    record_audit(user["username"], "agenda.generate_minutes_draft", "agendas", agenda_id, "Auto-generated draft minutes")
    return updated


class SendMinutesForApprovalIn(BaseModel):
    target_agenda_id: int
    section: str = Field(default="Consent Agenda", max_length=120)
    title: str = Field(default="", max_length=300)
    recommended_motion: str = Field(default="", max_length=2000)


@router.post("/{agenda_id}/minutes/send-for-approval", status_code=201)
def send_minutes_for_approval(
    agenda_id: int,
    body: SendMinutesForApprovalIn,
    user: dict = Depends(get_staff_user),
):
    """Create an agenda item on a subsequent agenda with this meeting's minutes PDF attached for approval."""
    require_not_demo_mode("Sending minutes for approval")
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Select a different agenda to receive the minutes item.")

    with pool.connection() as conn:
        agenda = _load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Source agenda not found")
        target = _load_agenda(conn, body.target_agenda_id)
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        _require_agenda_not_finalized(conn, body.target_agenda_id, not_found_detail="Target agenda not found")
        _require_minutes_editable(conn, body.target_agenda_id, user)
        prefs = _load_preferences(conn)

    pdf_bytes = _get_or_render_minutes_bytes(agenda, prefs)
    date_part = f" ({agenda['meeting_date']})" if agenda.get("meeting_date") else ""
    item_title = body.title.strip() or f"Approve Minutes — {agenda['title']}{date_part}"
    rec_motion = (
        body.recommended_motion.strip()
        or f"Approve the minutes of {agenda['title']}{date_part} as presented."
    )
    section_name = body.section.strip() or "Consent Agenda"
    safe_base = _SAFE_NAME_RE.sub("_", agenda["title"] or "minutes")[:48].strip("_") or "minutes"
    filename = f"{safe_base}_minutes.pdf"
    doc_title = f"Draft Minutes — {agenda['title']}{date_part}"
    digest = hashlib.sha256(pdf_bytes).hexdigest()

    obj_key = tenant_object_key(f"agendas/{body.target_agenda_id}/minutes/{uuid.uuid4().hex[:8]}_{filename}")
    with staged_object(  # noqa: SIM117
        _storage(),
        _bucket(),
        obj_key,
        io.BytesIO(pdf_bytes),
        length=len(pdf_bytes),
        content_type="application/pdf",
    ):
        with pool.connection() as conn, conn.transaction():
            _require_agenda_not_finalized(conn, body.target_agenda_id, not_found_detail="Target agenda not found")
            _require_minutes_editable(conn, body.target_agenda_id, user)
            pos_row = conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
                (body.target_agenda_id,),
            ).fetchone()
            next_pos = pos_row[0] if pos_row else 1
            item_row = conn.execute(
                "INSERT INTO agenda_items "
                "(agenda_id, position, title, description, section, recommended_motion, source_agenda_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    body.target_agenda_id,
                    next_pos,
                    item_title,
                    f"Proposed meeting minutes from {agenda['title']}{date_part} submitted for approval.",
                    section_name,
                    rec_motion,
                    agenda_id,
                ),
            ).fetchone()
            new_item_id = item_row[0]
            conn.execute(
                "INSERT INTO agenda_documents "
                "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
                "VALUES (%s, 1, %s, %s, 'application/pdf', %s, %s, %s, %s)",
                (new_item_id, doc_title, filename, len(pdf_bytes), digest, obj_key, db_user_id(user)),
            )
            conn.execute("UPDATE agendas SET updated_at = now() WHERE id = %s", (body.target_agenda_id,))

    record_audit(
        user["username"],
        "agenda.send_minutes_for_approval",
        "agendas",
        body.target_agenda_id,
        f"Added minutes of agenda #{agenda_id} to agenda #{body.target_agenda_id} (item #{new_item_id})",
    )
    return {
        "ok": True,
        "target_agenda_id": body.target_agenda_id,
        "target_agenda_title": target["title"],
        "item_id": new_item_id,
        "item_title": item_title,
    }
