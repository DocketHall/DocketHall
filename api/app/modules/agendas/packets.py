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

"""Agenda packet and minutes PDFs: rendering, caching, serving and compliance checks. Uploaded ones are in ``uploaded_pdfs``."""
import hashlib
import io
import json
import logging
import os
from collections.abc import Callable
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from ...confirm_pages import email_link_page
from ...auth.sessions import current_user
from ...auth.roles import has_permission
from ...db import pool
from ...pdf_accessibility import companions as pdf_companions
from ...pdf_accessibility.exemptions import moved_to_archive
from ...storage import (
    StoredFile, StoredFileResponse, document_bucket, document_storage, open_stored_file,
    safe_inline_media_type, staged_object,
)
from ...pdf.check import _PDF_CHECK_SEMAPHORE, _TENANT_CHECK_LIMITER, check_pdf_compliance
from ...registry import is_module_enabled, is_public_card_enabled, require_public_card_enabled
from ...render_limits import RenderGate, render_gate
from ...tenancy import get_current_tenant_slug, tenant_object_key
from ... import storage
from .agenda_pdf import build_agenda_packet_pdf, build_minutes_pdf
from .agenda_pdf.packet_and_minutes import (
    PDF_RENDERER_VERSION,
    meeting_title,
    merge_packet_with_attachments,
    resolve_minutes_base_url,
)
from .finality import is_council_finalized, named_finalized
from .helpers import load_agenda, load_preferences, get_agenda_viewer_user, get_staff_user
from .schema import _SAFE_NAME_RE
from . import item_documents, member_names, packet_queue, pdf_sizes
from ...pdf.file_names import named_for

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
    """Whether the public can read it, for a loaded agenda: as `is_council_finalized`."""
    return bool(agenda.get("finalized_at") or named_finalized(agenda.get("status")))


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
    made = b""
    if stored is None:
        made = _get_or_render_packet_bytes(agenda, prefs, summary=summary, public=public_cache)
        stored = _stored_packet(agenda, prefs, summary=summary)  # so that a slow reader does not keep it in memory
    safe_title = _SAFE_NAME_RE.sub("_", agenda["title"]).strip("._") or f"agenda_{agenda_id}"
    suffix = "_agenda_only" if summary else "_packet"
    disp = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": named_for(meeting_title(agenda, "Summary" if summary else "Packet"), f"{safe_title}{suffix}", disp),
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
    made = b""
    if stored is None:
        made = get_or_render_minutes_bytes(agenda, prefs, public=public_cache)
        stored = _stored_minutes(agenda, prefs)  # so that a slow reader does not keep it in memory
    safe_title = _SAFE_NAME_RE.sub("_", agenda["title"]).strip("._") or f"agenda_{agenda_id}"
    disp = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": named_for(meeting_title(agenda, "Minutes" if agenda.get("minutes_status") == "approved" else "Draft Minutes", "Meeting"), f"{safe_title}_minutes", disp),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=60, stale-while-revalidate=300" if public_cache else "private, no-store",
    }
    if public_cache:
        headers["Vary"] = "Host"
        _note_size(agenda_id, "minutes", stored, made)
    return _pdf_response(stored, made, headers)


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
    if not summary and agenda.get("uploaded_packet_key") and (moved := moved_to_archive("agenda_packet", agenda_id)):
        return moved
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
    if agenda.get("uploaded_minutes_key") and (moved := moved_to_archive("agenda_minutes", agenda_id)):
        return moved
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
    if public and (moved := moved_to_archive("agenda_document", doc_id)):
        return moved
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


def _build_print_packet_response(
    agenda: dict,
    prefs: dict,
    agenda_id: int,
    download: bool,
    *,
    public: bool = False,
) -> Response:
    base_bytes = _get_or_render_packet_bytes(agenda, prefs, summary=False, public=public)
    merged = merge_packet_with_attachments(base_bytes, agenda, _fetch_storage_bytes)
    filename = named_for(agenda.get("title") or f"agenda-{agenda_id}", "Print Packet")
    disposition = "attachment" if download else "inline"
    return Response(
        content=merged,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=60" if public else "private, no-store",
        },
    )


@router.get("/public/{agenda_id}/packet-print.pdf", dependencies=[Depends(require_public_card_enabled("agendas"))])
def generate_public_print_packet_pdf(
    request: Request,
    agenda_id: int,
    download: bool = False,
):
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
        prefs = load_preferences(conn)
    return _or_please_wait(
        request,
        lambda: _build_print_packet_response(agenda, prefs, agenda_id, download, public=True),
    )


@router.get("/{agenda_id}/packet-print.pdf")
def generate_print_packet_pdf(
    request: Request,
    agenda_id: int,
    download: bool = False,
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
    return _or_please_wait(
        request,
        lambda: _build_print_packet_response(agenda, prefs, agenda_id, download, public=False),
    )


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
    _: dict = Depends(get_staff_user),
):
    def _run():
        return check_pdf_compliance(item_documents.document_as_pdf(agenda_id, doc_id), f"document_{doc_id}.pdf")
    return _run_guarded_pdf_compliance(_run)
