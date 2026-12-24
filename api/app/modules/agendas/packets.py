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

"""Agenda packet and minutes PDFs: rendering, caching, uploads and compliance checks."""
import hashlib
import io
import json
import logging
import os
import uuid
from collections.abc import Callable
from typing import Literal
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from psycopg import sql

from ...audit import record_audit
from ...confirm_pages import email_link_page
from ...auth.sessions import current_user
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...pdf_accessibility import companions as pdf_companions
from ...storage import (
    StoredFile, StoredFileResponse, document_bucket, document_storage, open_stored_file, remove_storage_objects,
    safe_inline_media_type, staged_object,
)
from ...pdf.check import _PDF_CHECK_SEMAPHORE, _TENANT_CHECK_LIMITER, check_pdf_compliance
from ...registry import is_module_enabled, is_public_card_enabled, require_public_card_enabled
from ...render_limits import RenderGate, render_gate
from ...tenancy import get_current_tenant_slug, tenant_object_key
from ... import storage
from ...rows import Conn
from .agenda_pdf import build_agenda_packet_pdf, build_minutes_pdf
from .agenda_pdf.packet_and_minutes import PDF_RENDERER_VERSION, resolve_minutes_base_url
from .helpers import (
    final_category_names,
    is_council_finalized,
    load_agenda,
    load_preferences,
    log_agenda_event,
    get_agenda_viewer_user,
    get_staff_user,
)
from .schema import _SAFE_NAME_RE, extract_pdf_text
from . import item_documents, member_names, packet_queue, pdf_sizes

logger = logging.getLogger(__name__)
router = APIRouter()
document_router = APIRouter()

# A packet with photos takes hundreds of megabytes while it is put together, so only one is made at a time.
packet_gate = RenderGate(slots=1, public_slots=1)


def _fetch_storage_bytes(object_key: str) -> bytes:
    obj = storage.get_object_or_404(document_bucket(), object_key, detail="Agenda file not found")
    try:
        return storage.read_object_limited(obj, 100 * 1024 * 1024, detail="Agenda file exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()


def _open_file(object_key: str) -> StoredFile:
    """A stored agenda file, to send in pieces: a packet can be 50 MB, and many people read it at once."""
    return open_stored_file(object_key, None, missing="Agenda file not found")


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
        payload["base_url"] = resolve_minutes_base_url()  # attachment links are absolute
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
        published = pdf_companions.with_web_version(conn, "agenda_document", list(pdf_docs))
    for doc_id in published:
        pdf_docs[doc_id]["accessible_url"] = f"/api/pdf/public/companions/agenda_document/{doc_id}"


def _cached_or_rendered_pdf(
    agenda: dict, prefs: dict, kind: str, render: Callable[[], bytes], public: bool, must_store: bool = False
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
                    document_storage(),
                    document_bucket(),
                    key,
                    io.BytesIO(pdf_bytes),
                    length=len(pdf_bytes),
                    content_type="application/pdf",
                ):
                    pass
            except Exception:
                if must_store:
                    raise
                logger.warning("Could not store agenda PDF %s", key, exc_info=True)
            else:
                if kind == "packet" and not must_store:
                    packet_queue.made_after_all(agenda["id"])
        return pdf_bytes

    gate = packet_gate if kind == "packet" else render_gate
    return gate.run(f"{get_current_tenant_slug() or 'default'}:{key}", render_and_store, public=public)


def _stored_pdf(agenda: dict, prefs: dict, kind: str) -> StoredFile | None:
    """The PDF already made for a finalized agenda, or None if it has yet to be made."""
    if not _is_finalized_agenda(agenda):
        return None
    try:
        return _open_file(_agenda_pdf_cache_key(agenda, prefs, kind))
    except HTTPException:
        return None  # Not made yet.
    except Exception:
        logger.warning("Could not read a stored agenda PDF; making it again", exc_info=True)
        return None


def _with_public_names(agenda: dict) -> dict:
    with pool.connection() as conn:
        return {**agenda, "items": member_names.with_public_names(conn, agenda.get("items") or [])}


def _as_printed(agenda: dict, summary: bool) -> dict:
    """The agenda as the packet shows it. Its cache key is made from this, so it covers what the packet links to."""
    agenda = _with_public_names(agenda)
    if not summary:
        _add_accessible_urls(agenda)
    return agenda


def _stored_packet(agenda: dict, prefs: dict, summary: bool) -> StoredFile | None:
    """The packet as it was uploaded or already made, or None if it has yet to be made."""
    uploaded_key = (agenda.get("uploaded_packet_key") or "").strip()
    if not summary and uploaded_key:
        return _open_file(uploaded_key)
    return _stored_pdf(_as_printed(agenda, summary), prefs, "summary" if summary else "packet")


def _stored_minutes(agenda: dict, prefs: dict) -> StoredFile | None:
    """The minutes as they were uploaded or already made, or None if they have yet to be made."""
    uploaded_key = (agenda.get("uploaded_minutes_key") or "").strip()
    return _open_file(uploaded_key) if uploaded_key else _stored_pdf(agenda, prefs, "minutes")


def _get_or_render_packet_bytes(agenda: dict, prefs: dict, summary: bool, *, public: bool = False, must_store: bool = False) -> bytes:
    uploaded_key = (agenda.get("uploaded_packet_key") or "").strip()
    if not summary and uploaded_key:
        return _fetch_storage_bytes(uploaded_key)

    agenda = _as_printed(agenda, summary)

    def render() -> bytes:
        return build_agenda_packet_pdf(
            agenda,
            _fetch_storage_bytes,
            include_item_cover_sheets=prefs["include_item_cover_sheets"],
            include_page_numbers=prefs["include_page_numbers"],
            preferences=prefs,
            summary_only=summary,
        )

    return _cached_or_rendered_pdf(agenda, prefs, "summary" if summary else "packet", render, public, must_store)


def get_or_render_minutes_bytes(agenda: dict, prefs: dict, *, public: bool = False, must_store: bool = False) -> bytes:
    uploaded_key = (agenda.get("uploaded_minutes_key") or "").strip()
    if uploaded_key:
        return _fetch_storage_bytes(uploaded_key)

    def render() -> bytes:
        # Not in the cache key: approved minutes that are already made stay as they are.
        return build_minutes_pdf(
            _with_public_names(agenda),
            _fetch_storage_bytes,
            include_page_numbers=prefs["include_page_numbers"],
            preferences=prefs,
            watermark_draft=(agenda.get("minutes_status", "draft") != "approved"),
        )

    return _cached_or_rendered_pdf(agenda, prefs, "minutes", render, public, must_store)


def make_agenda_pdfs(agenda_id: int) -> None:
    """Make and store the summary, packet and minutes of a published agenda. Raises if any could not be stored."""
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda or not _is_finalized_agenda(agenda):
            return
        prefs = load_preferences(conn)
    sizes: dict[pdf_sizes.PdfKind, int] = {
        "summary": len(_get_or_render_packet_bytes(agenda, prefs, summary=True, must_store=True)),
        "packet": len(_get_or_render_packet_bytes(agenda, prefs, summary=False, must_store=True)),
    }
    minutes = get_or_render_minutes_bytes(agenda, prefs, must_store=True)
    if agenda.get("minutes_status") == "approved":  # A draft is not public, and will change.
        sizes["minutes"] = len(minutes)
    with pool.connection() as conn:
        for kind, size in sizes.items():
            pdf_sizes.remember(conn, agenda_id, kind, size)


def make_waiting_packets(should_stop: Callable[[], bool] = lambda: False) -> int:
    """Make the PDFs of this city's published agendas that are still waiting for them."""
    return packet_queue.make_waiting(make_agenda_pdfs, should_stop) if is_module_enabled("agendas") else 0


def _or_please_wait(request: Request, packet: Callable[[], Response]) -> Response:
    """The packet, or a page to read when a person opens one that is still being made."""
    try:
        return packet()
    except HTTPException as exc:
        if exc.status_code != 503 or "text/html" not in request.headers.get("accept", ""):
            raise
        page = email_link_page(
            "This packet is being prepared", "It has many pages, so it can take a few minutes. Please open it again shortly.",
            status_code=503,
        )
        page.headers.update(exc.headers or {})
        return page


def _build_packet_response(
    agenda: dict,
    prefs: dict,
    agenda_id: int,
    summary: bool,
    download: bool,
    *,
    public_cache: bool = False,
) -> Response:
    stored = _stored_packet(agenda, prefs, summary=summary)
    made = b"" if stored else _get_or_render_packet_bytes(agenda, prefs, summary=summary, public=public_cache)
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
        _note_size(agenda_id, "summary" if summary else "packet", stored, made)
    return _pdf_response(stored, made, headers)


def _note_size(agenda_id: int, kind: pdf_sizes.PdfKind, stored: StoredFile | None, made: bytes) -> None:
    with pool.connection() as conn:
        pdf_sizes.remember(conn, agenda_id, kind, stored.size if stored else len(made))


def _pdf_response(stored: StoredFile | None, made: bytes, headers: dict[str, str]) -> Response:
    if stored:
        return StoredFileResponse(stored, media_type="application/pdf", headers=headers)
    return Response(content=made, media_type="application/pdf", headers=headers)


def _build_minutes_response(
    agenda: dict,
    prefs: dict,
    agenda_id: int,
    download: bool,
    *,
    public_cache: bool = False,
) -> Response:
    stored = _stored_minutes(agenda, prefs)
    made = b"" if stored else get_or_render_minutes_bytes(agenda, prefs, public=public_cache)
    safe_title = _SAFE_NAME_RE.sub("_", agenda["title"]).strip("._") or f"agenda_{agenda_id}"
    disp = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": f'{disp}; filename="{safe_title}_minutes.pdf"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=60, stale-while-revalidate=300" if public_cache else "private, no-store",
    }
    if public_cache:
        headers["Vary"] = "Host"
        _note_size(agenda_id, "minutes", stored, made)
    return _pdf_response(stored, made, headers)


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


def _in_final_category(conn: Conn, agenda_id: int) -> bool:
    """Whether the agenda's category is marked as final now, even if it was not when the agenda was put there.

    Only for protecting files: `is_council_finalized` alone decides what the public can open.
    """
    row = conn.execute("SELECT status FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    return row is not None and row["status"] in final_category_names(conn)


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
            if kind == "packet" and (is_council_finalized(conn, agenda_id) or _in_final_category(conn, agenda_id)):
                raise HTTPException(status_code=409, detail="Finalized agenda packet PDF can only be replaced by an administrator")
            if kind == "minutes" and (pre["minutes_status"] or "") == "approved":
                raise HTTPException(status_code=409, detail="Approved minutes PDF can only be replaced by an administrator")
        check = pdf_companions.enforce_pdf_upload_policy(
            conn,
            user,
            f"agenda_{kind}",
            agenda_id,
            raw,
            filename=orig_name,
            override_reason=override_reason,
        )

    new_key = tenant_object_key(f"agendas/{agenda_id}/{cfg['key_prefix']}_{uuid.uuid4().hex[:10]}.pdf")
    with staged_object(document_storage(), document_bucket(), new_key, io.BytesIO(raw), length=len(raw), content_type="application/pdf"):
        extracted_text = extract_pdf_text(raw)

        note = f"Uploaded standalone {cfg['upload_label']} PDF '{orig_name}'"
        old_key = ""
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                sql.SQL("SELECT {} AS object_key, minutes_status FROM agendas WHERE id = %s FOR UPDATE").format(sql.Identifier(key_col)),
                (agenda_id,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Agenda not found")
            if user.get("role") != "admin":
                if kind == "packet" and (is_council_finalized(conn, agenda_id) or _in_final_category(conn, agenda_id)):
                    raise HTTPException(status_code=409, detail="Finalized agenda packet PDF can only be replaced by an administrator")
                if kind == "minutes" and (row["minutes_status"] or "") == "approved":
                    raise HTTPException(status_code=409, detail="Approved minutes PDF can only be replaced by an administrator")
            old_key = row["object_key"] or ""
            conn.execute(
                sql.SQL(
                    "UPDATE agendas SET {} = %s, {} = %s, {} = %s, updated_at = now() WHERE id = %s"
                ).format(sql.Identifier(key_col), sql.Identifier(name_col), sql.Identifier(text_col)),
                (new_key, orig_name, extracted_text, agenda_id),
            )
            pdf_companions.mark_companion_stale_if_changed(conn, f"agenda_{kind}", agenda_id, hashlib.sha256(raw).hexdigest())
            pdf_sizes.remember(conn, agenda_id, kind, len(raw))
            originals = pdf_companions.forget_originals(conn, f"agenda_{kind}", [agenda_id])
            log_agenda_event(conn, agenda_id, cfg["upload_event"], user["username"], note)

    remove_storage_objects(originals)
    if old_key and old_key != new_key:
        try:
            document_storage().remove_object(document_bucket(), old_key)
        except Exception:
            logger.warning("Failed removing old agenda PDF object", exc_info=True)
    record_audit(user["username"], f"agenda.{cfg['upload_event']}", "agendas", agenda_id, note)
    return {cfg["has_field"]: True, cfg["name_field"]: orig_name, "upload_check": check}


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
            sql.SQL("SELECT {} AS object_key, status, finalized_at, minutes_status FROM agendas WHERE id = %s FOR UPDATE").format(sql.Identifier(key_col)),
            (agenda_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if user.get("role") != "admin":
            if kind == "packet" and (is_council_finalized(conn, agenda_id) or _in_final_category(conn, agenda_id)):
                raise HTTPException(status_code=409, detail="Finalized agenda packet PDF can only be reverted by an administrator")
            if kind == "minutes" and (row["minutes_status"] or "") == "approved":
                raise HTTPException(status_code=409, detail="Approved minutes PDF can only be reverted by an administrator")
        old_key = row["object_key"] or ""
        conn.execute(
            sql.SQL(
                "UPDATE agendas SET {} = '', {} = '', {} = '', updated_at = now() WHERE id = %s"
            ).format(sql.Identifier(key_col), sql.Identifier(name_col), sql.Identifier(text_col)),
            (agenda_id,),
        )
        pdf_sizes.forget(conn, agenda_id, kind)
        originals = pdf_companions.forget_originals(conn, f"agenda_{kind}", [agenda_id])
        if old_key:
            log_agenda_event(conn, agenda_id, cfg["revert_event"], user["username"], cfg["revert_note"])

    remove_storage_objects(originals)
    if old_key:
        try:
            document_storage().remove_object(document_bucket(), old_key)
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
    request: Request,
    agenda_id: int,
    download: bool = False,
    summary: bool = False,
):
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = load_preferences(conn)
    return _or_please_wait(
        request, lambda: _build_packet_response(agenda, prefs, agenda_id, summary, download, public_cache=True)
    )


@router.get("/public/{agenda_id}/minutes.pdf", dependencies=[Depends(require_public_card_enabled("agendas"))])
def generate_public_minutes_pdf(
    agenda_id: int,
    download: bool = False,
):
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        if (agenda.get("minutes_status") or "draft") != "approved":
            raise HTTPException(status_code=403, detail="Minutes are not yet approved for public viewing")
        prefs = load_preferences(conn)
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
        finalized = row is not None and is_council_finalized(conn, agenda_id)
    public = (
        row is not None
        and finalized
        and not (row["uploaded_packet_key"] or "").strip()
        and is_module_enabled("agendas")
        and is_public_card_enabled("agendas")
    )
    if not public:
        user = current_user(request)
        allowed = user is not None and bool(user) and (
            has_permission(user, "agendas.manage")
            or (finalized and has_permission(user, "agendas.view"))
        )
        if not allowed:
            raise HTTPException(status_code=404, detail="Attachment not found")
    if not row or not (row["filename"] or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=404, detail="Attachment not found")
    stored = _open_file(row["object_key"])
    media_type, disposition = safe_inline_media_type(stored.head, "application/pdf")
    name = _SAFE_NAME_RE.sub("_", os.path.basename(row["filename"])).strip("._") or f"attachment-{doc_id}.pdf"
    headers = {
        "Content-Disposition": f'{disposition}; filename="{name}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=60" if public else "private, no-store",
    }
    if public:
        headers["Vary"] = "Host"
    return StoredFileResponse(stored, media_type=media_type, headers=headers)


@router.get("/{agenda_id}/packet.pdf")
def generate_agenda_pdf(
    request: Request,
    agenda_id: int,
    download: bool = False,
    summary: bool = False,
    user: dict = Depends(get_agenda_viewer_user),
):
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not is_council_finalized(conn, agenda_id):
            raise HTTPException(
                status_code=403, detail="Access restricted to finalized agendas"
            )
        prefs = load_preferences(conn)
    return _or_please_wait(request, lambda: _build_packet_response(agenda, prefs, agenda_id, summary, download))


@router.get("/{agenda_id}/minutes.pdf")
def generate_minutes_pdf(
    agenda_id: int,
    download: bool = False,
    user: dict = Depends(get_agenda_viewer_user),
):
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = load_preferences(conn)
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
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = load_preferences(conn)
    suffix = "Summary" if summary else "Packet"
    note = (
        "PDF attachments are linked from the packet, not merged into it. Check each attachment separately."
        if not summary and any(
            d.get("doc_type") == "PDF" for item in agenda.get("items", []) for d in item.get("documents", [])
        )
        else ""
    )
    def _run():
        packet = _get_or_render_packet_bytes(agenda, prefs, summary=summary)
        return check_pdf_compliance(packet, f"{agenda['title']} ({suffix}).pdf", context_note=note)
    return _run_guarded_pdf_compliance(_run)


@router.get("/{agenda_id}/minutes.pdf/compliance")
def check_agenda_minutes_pdf_compliance(
    agenda_id: int,
    user: dict = Depends(get_agenda_viewer_user),
):
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not has_permission(user, "agendas.manage") and not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = load_preferences(conn)
    def _run():
        minutes = get_or_render_minutes_bytes(agenda, prefs)
        return check_pdf_compliance(minutes, f"{agenda['title']} (Minutes).pdf")
    return _run_guarded_pdf_compliance(_run)


@document_router.get("/{agenda_id}/documents/{doc_id}/compliance")
def check_agenda_document_pdf_compliance(
    agenda_id: int,
    doc_id: int,
    user: dict = Depends(get_staff_user),
):

    def _run():
        resp = item_documents.view_document_as_pdf(agenda_id, doc_id, user)
        return check_pdf_compliance(bytes(resp.body), f"document_{doc_id}.pdf")
    return _run_guarded_pdf_compliance(_run)
