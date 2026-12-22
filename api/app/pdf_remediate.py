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

"""PDF WCAG 2.1 AA / ADA remediation, accessible HTML conversion, and site-wide audit."""

import base64
import hashlib
import html
import io
import logging
import os
import threading
import time
from typing import Any
import uuid

import pymupdf as fitz
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from psycopg.errors import UndefinedTable
from pydantic import BaseModel, Field
from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject

from .agendas.schema import _bucket, _remove_storage_objects, _storage
from .audit import record_audit
from .auth import require_not_demo_mode, require_permission
from .codification_parser.ocr_and_clean import extract_pdf_document, format_page_list
from .db import pool
from .pdf_check import _TenantConcurrencyLimiter
from .registry import is_module_enabled
from .storage import staged_object
from .tenancy import get_current_tenant_slug, strip_tenant_prefix, tenant_object_key

logger = logging.getLogger(__name__)
router = APIRouter()

_MAX_PDF_BYTES = 50 * 1024 * 1024
_PDF_OCR_SEMAPHORE = threading.Semaphore(2)
_TENANT_OCR_LIMITER = _TenantConcurrencyLimiter(1)


_MIN_SEARCHABLE_CHARS = 20


def _insert_hidden_text(page, text: str) -> bool:
    """Write all of ``text`` invisibly on the page, shrinking it until it fits. False if it never does."""
    rect = fitz.Rect(24, 24, max(100, page.rect.width - 24), max(100, page.rect.height - 24))
    for size in (8, 6, 5, 4, 3, 2, 1):
        # insert_textbox writes nothing and returns a negative number when the text overflows the box.
        # render_mode=3 is invisible, so the visual layout stays intact.
        if page.insert_textbox(rect, text, fontsize=size, fontname="helv", render_mode=3) >= 0:
            return True
    return False


def _apply_ocr_text_layer(pdf_bytes: bytes) -> tuple[bytes, list[int], list[int]]:
    """Overlay invisible selectable OCR text onto pages lacking extractable text.

    Returns the PDF, the 1-based pages that gained text, and the pages still without readable text.
    The caller must hold the OCR slot.
    """
    extracted = extract_pdf_document(pdf_bytes, enable_ocr=True, ocr_slot_held=True)
    pages_data = extracted.get("pages_text") or []
    missing = set(extracted.get("unread_pages") or [])
    added: list[int] = []

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        for idx, page in enumerate(doc):
            page_txt = (pages_data[idx] or "").strip() if idx < len(pages_data) else ""
            if not page_txt or len((page.get_text("text") or "").strip()) >= _MIN_SEARCHABLE_CHARS:
                continue
            if _insert_hidden_text(page, page_txt):
                added.append(idx + 1)
            else:
                missing.add(idx + 1)
        if not added:
            return pdf_bytes, [], sorted(missing)
        out = doc.tobytes(deflate=True)
    finally:
        doc.close()

    # Report a page as searchable only if its text really can be read back
    with fitz.open(stream=out, filetype="pdf") as check:
        unreadable = [n for n in added if not (check[n - 1].get_text("text") or "").strip()]
    missing.update(unreadable)
    return out, [n for n in added if n not in unreadable], sorted(missing)


def remediate_pdf_bytes(
    pdf_bytes: bytes,
    title: str = "",
    language: str = "",
    run_ocr: bool = True,
    add_bookmarks: bool = True,
) -> tuple[bytes, dict[str, Any], dict[str, Any], list[str]]:
    """Remediate PDF accessibility metadata, optional OCR text layer, and page bookmarks.

    An empty ``language`` keeps the language the document already declares.
    """
    from .pdf_check import check_pdf_compliance

    if not pdf_bytes or not pdf_bytes.lstrip()[:8].startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File is not a valid PDF document")

    try:
        reader_check = PdfReader(io.BytesIO(pdf_bytes))
        is_encrypted = reader_check.is_encrypted
        page_count = 0 if is_encrypted else len(reader_check.pages)
    except Exception as exc:
        logger.warning("Unable to parse uploaded PDF: %s", exc)
        raise HTTPException(status_code=400, detail="Unable to parse PDF document") from exc
    if is_encrypted:
        raise HTTPException(status_code=400, detail="Encrypted PDFs cannot be remediated automatically")
    if page_count > 500:
        raise HTTPException(status_code=413, detail="PDF exceeds maximum supported page count (500 pages)")

    before = check_pdf_compliance(pdf_bytes, filename=title or "document.pdf")
    working_bytes = pdf_bytes
    actions: list[str] = []

    text_check = next((c for c in before.get("checks", []) if c.get("id") == "text"), None)
    if run_ocr and text_check and text_check.get("status") in ("fail", "warn"):
        try:
            working_bytes, ocr_pages, missing_pages = _apply_ocr_text_layer(working_bytes)
            if ocr_pages:
                actions.append(f"Added searchable OCR text layer to page(s) {format_page_list(ocr_pages)}")
            if missing_pages:
                actions.append(f"Page(s) {format_page_list(missing_pages)} still have no readable text and need manual work")
        except Exception:
            logger.warning("OCR text-layer remediation failed", exc_info=True)
            actions.append("OCR could not be completed, so scanned pages still have no searchable text")

    reader = PdfReader(io.BytesIO(working_bytes))
    if len(reader.pages) > 500:
        raise HTTPException(status_code=413, detail="PDF exceeds maximum supported page count (500 pages)")
    # Clone the whole document: append() copies pages only and would drop its tags and language
    writer = PdfWriter(clone_from=reader)

    existing_meta = reader.metadata or {}
    clean_title = (title or "").strip() or str(existing_meta.get("/Title") or "").strip() or "Municipal Document"
    clean_lang = (language or "").strip()

    meta_updates: dict[str, str] = {"/Title": clean_title}
    for key in ("/Author", "/Subject", "/Creator"):
        val = str(existing_meta.get(key) or "").strip()
        if val:
            meta_updates[key] = val
    writer.add_metadata(meta_updates)
    if not str(existing_meta.get("/Title") or "").strip() or (title or "").strip():
        actions.append(f'Set document /Title to "{clean_title}"')

    root_obj = writer._root_object
    existing_lang = str(root_obj.get("/Lang") or "").strip()
    if clean_lang and clean_lang != existing_lang:
        root_obj[NameObject("/Lang")] = TextStringObject(clean_lang)
        actions.append(f'Set document language /Lang to "{clean_lang}"')
    elif not clean_lang and not existing_lang:
        root_obj[NameObject("/Lang")] = TextStringObject("en-US")
        actions.append('Set document language /Lang to "en-US" because the PDF did not state one. Choose a language and run this again if that is wrong.')

    vp = root_obj.get("/ViewerPreferences")
    if hasattr(vp, "get_object"):
        vp = vp.get_object()
    if isinstance(vp, DictionaryObject):
        vp_dict = vp
    else:
        vp_dict = DictionaryObject()
    if not vp_dict.get("/DisplayDocTitle"):
        vp_dict[NameObject("/DisplayDocTitle")] = BooleanObject(True)
        root_obj[NameObject("/ViewerPreferences")] = vp_dict
        actions.append("Enabled DisplayDocTitle window preference")

    raw_root = reader.trailer.get("/Root")
    has_outlines = False
    try:
        resolved_root = raw_root.get_object() if hasattr(raw_root, "get_object") else raw_root
        has_outlines = isinstance(resolved_root, dict) and ("/Outlines" in resolved_root)
    except Exception:
        has_outlines = False

    if add_bookmarks and len(reader.pages) > 1 and not has_outlines:
        cap = min(len(reader.pages), 200)
        for idx in range(cap):
            writer.add_outline_item(title=f"Page {idx + 1}", page_number=idx)
        actions.append(f"Added {cap} page navigation bookmark(s)")

    out_buf = io.BytesIO()
    writer.write(out_buf)
    remediated_bytes = out_buf.getvalue()
    after = check_pdf_compliance(remediated_bytes, filename=clean_title)
    if not after.get("is_tagged"):
        actions.insert(
            0,
            "Metadata and OCR only — document is not tagged (/MarkInfo /StructTreeRoot absent). Screen readers still lack headings, lists, and table structure.",
        )
    return remediated_bytes, before, after, actions


def pdf_to_accessible_html(pdf_bytes: bytes, title: str = "") -> dict[str, Any]:
    """Convert a PDF (with OCR fallback for scanned pages) into semantic accessible HTML.

    The caller must hold the OCR slot.
    """
    if not pdf_bytes or not pdf_bytes.lstrip()[:8].startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File is not a valid PDF document")

    try:
        reader_check = PdfReader(io.BytesIO(pdf_bytes))
        is_encrypted = reader_check.is_encrypted
        page_count = 0 if is_encrypted else len(reader_check.pages)
        doc_lang = "" if is_encrypted else str(reader_check.root_object.get("/Lang") or "").strip()[:24]
    except Exception as exc:
        logger.warning("Unable to parse uploaded PDF: %s", exc)
        raise HTTPException(status_code=400, detail="Unable to parse PDF document") from exc
    if is_encrypted:
        raise HTTPException(status_code=400, detail="Encrypted PDFs cannot be converted automatically")
    if page_count > 500:
        raise HTTPException(status_code=413, detail="PDF exceeds maximum supported page count (500 pages)")

    extracted = extract_pdf_document(pdf_bytes, enable_ocr=True, ocr_slot_held=True)
    unread_pages = extracted.get("unread_pages") or []
    pages = extracted.get("pages_text") or []
    doc_title = (title or "").strip() or "Accessible Document View"

    sections: list[str] = []
    structured_pages: list[dict[str, Any]] = []
    for idx, page_txt in enumerate(pages):
        pnum = idx + 1
        raw_txt = (page_txt or "").strip()
        if raw_txt:
            raw_paras = [para.strip() for para in raw_txt.split("\n\n") if para.strip()] or [raw_txt]
            paras = [
                f"<p>{html.escape(para).replace(chr(10), '<br />')}</p>"
                for para in raw_paras
            ]
            body_html = "\n".join(paras)
        else:
            raw_paras = []
            note = "The text on this page could not be read." if pnum in unread_pages else "No extractable text on this page."
            body_html = f"<p><em>{note}</em></p>"
        structured_pages.append({"page": pnum, "paragraphs": raw_paras})
        sections.append(
            f'<section aria-label="Page {pnum}">\n'
            f"  <h2>Page {pnum}</h2>\n"
            f"  {body_html}\n"
            f"</section>"
        )

    full_html = (
        '<article class="accessible-pdf-doc">\n'
        f"  <h1>{html.escape(doc_title)}</h1>\n"
        + "\n".join(sections)
        + "\n</article>"
    )
    return {
        "title": doc_title,
        "page_count": len(pages),
        "language": doc_lang,
        "source_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "unread_pages": unread_pages,
        "warnings": extracted.get("warnings") or [],
        "used_ocr": bool(extracted.get("used_ocr")),
        "html": full_html,
        "pages": structured_pages,
    }


_SOURCE_TYPE_MODULE: dict[str, str] = {
    "agenda_document": "agendas",
    "agenda_packet": "agendas",
    "agenda_minutes": "agendas",
    "notice": "communications",
    "codification": "codification",
    "record": "records",
}


def _collect_audit_targets(conn, module_filter: str = "all", limit: int | None = 100) -> list[dict[str, Any]]:
    slug = get_current_tenant_slug() or "default"
    specs: list[tuple[str, str, str]] = [
        (
            "agenda_document",
            "Agendas",
            "SELECT d.id, d.object_key, COALESCE(NULLIF(d.title, ''), NULLIF(d.filename, ''), 'Agenda Document'), "
            "COALESCE(d.filename, 'document.pdf') "
            "FROM agenda_documents d "
            "WHERE d.object_key <> '' AND (LOWER(d.filename) LIKE '%.pdf' OR d.content_type = 'application/pdf') "
            "ORDER BY d.id DESC",
        ),
        (
            "agenda_packet",
            "Agendas",
            "SELECT id, uploaded_packet_key, title || ' — Packet', 'packet.pdf' "
            "FROM agendas WHERE uploaded_packet_key <> '' ORDER BY id DESC",
        ),
        (
            "agenda_minutes",
            "Agendas",
            "SELECT id, uploaded_minutes_key, title || ' — Minutes', 'minutes.pdf' "
            "FROM agendas WHERE uploaded_minutes_key <> '' ORDER BY id DESC",
        ),
        (
            "notice",
            "City Notices",
            "SELECT id, attachment_key, title, COALESCE(NULLIF(attachment_filename, ''), 'notice.pdf') "
            "FROM city_notices WHERE attachment_key <> '' AND LOWER(attachment_key) LIKE '%.pdf' ORDER BY id DESC",
        ),
        (
            "codification",
            "City Code",
            "SELECT id, object_key, '§' || section_number || ' — ' || title, "
            "COALESCE(NULLIF(section_number, ''), 'code') || '.pdf' "
            "FROM code_sections WHERE object_key <> '' ORDER BY id DESC",
        ),
        (
            "record",
            "Records",
            "SELECT id, object_key, COALESCE(NULLIF(title, ''), filename), filename "
            "FROM repository_files WHERE object_key <> '' AND LOWER(filename) LIKE '%.pdf' ORDER BY id DESC",
        ),
    ]

    targets: list[dict[str, Any]] = []
    for source_type, mod_label, sql_query in specs:
        mod_id = _SOURCE_TYPE_MODULE.get(source_type)
        if mod_id and not is_module_enabled(mod_id):
            continue
        if module_filter != "all" and module_filter.lower() != mod_label.lower():
            continue
        try:
            with conn.transaction():
                rows = conn.execute(sql_query).fetchall()
        except UndefinedTable:
            logger.debug("Skipping unbootstrapped PDF audit query %s", source_type, exc_info=True)
            continue
        for sid, key, label, fname in rows:
            clean_key = (key or "").lstrip("/")
            if not clean_key:
                continue
            if slug == "default" and clean_key.startswith("tenants/"):
                continue
            if slug != "default" and not clean_key.startswith(f"tenants/{slug}/"):
                continue
            targets.append({
                "source_type": source_type,
                "source_id": sid,
                "module": mod_label,
                "object_key": clean_key,
                "title": label,
                "filename": fname or os.path.basename(clean_key),
            })
            if limit is not None and len(targets) >= limit:
                return targets
    return targets


def _read_bounded_storage_pdf(client, bucket: str, object_key: str) -> bytes:
    from .storage import get_object_or_404

    obj = get_object_or_404(bucket, object_key, detail="Stored PDF not found")
    try:
        raw = obj.read(_MAX_PDF_BYTES + 1)
    finally:
        obj.close()
        if hasattr(obj, "release_conn"):
            obj.release_conn()
    if len(raw) > _MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="Stored PDF exceeds 50 MB limit")
    return raw


def _is_key_in_current_tenant(object_key: str) -> bool:
    clean_key = (object_key or "").lstrip("/")
    if not clean_key:
        return False
    slug = get_current_tenant_slug() or "default"
    if slug == "default" and clean_key.startswith("tenants/"):
        return False
    if slug != "default" and not clean_key.startswith(f"tenants/{slug}/"):
        return False
    return True


def _resolve_single_target(conn, source_type: str, source_id: int) -> dict[str, Any]:
    queries = {
        "agenda_document": (
            "SELECT d.object_key, COALESCE(NULLIF(d.title, ''), NULLIF(d.filename, ''), 'Agenda Document'), i.agenda_id "
            "FROM agenda_documents d LEFT JOIN agenda_items i ON i.id = d.agenda_item_id WHERE d.id = %s",
            "agenda_documents",
        ),
        "agenda_packet": (
            "SELECT uploaded_packet_key, title || ' — Packet', id FROM agendas WHERE id = %s",
            None,
        ),
        "agenda_minutes": (
            "SELECT uploaded_minutes_key, title || ' — Minutes', id FROM agendas WHERE id = %s",
            None,
        ),
        "notice": (
            "SELECT attachment_key, title, NULL FROM city_notices WHERE id = %s",
            None,
        ),
        "codification": (
            "SELECT object_key, '§' || section_number || ' — ' || title, NULL FROM code_sections WHERE id = %s",
            None,
        ),
        "record": (
            "SELECT object_key, COALESCE(NULLIF(title, ''), filename), NULL FROM repository_files WHERE id = %s",
            "repository_files",
        ),
    }
    spec = queries.get(source_type)
    if not spec:
        raise HTTPException(status_code=400, detail="Unsupported PDF source type")
    mod_id = _SOURCE_TYPE_MODULE.get(source_type)
    if mod_id and not is_module_enabled(mod_id):
        raise HTTPException(status_code=404, detail=f'Module "{mod_id}" is disabled')
    row = conn.execute(spec[0], (source_id,)).fetchone()
    if not row or not row[0] or not _is_key_in_current_tenant(row[0]):
        raise HTTPException(status_code=404, detail="Stored PDF record not found")
    return {"object_key": row[0].lstrip("/"), "default_title": row[1], "size_table": spec[1], "agenda_id": row[2]}


@router.post("/remediate")
async def remediate_uploaded_pdf(
    file: UploadFile = File(...),
    title: str = Form("", max_length=240),
    language: str = Form("", max_length=24),
    run_ocr: bool = Form(True),
    _: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    """Remediate an uploaded PDF and return before/after compliance reports + remediated PDF."""
    # audit-exempt: stateless uploaded-PDF remediation
    require_not_demo_mode("Remediating PDFs")
    data = await file.read(_MAX_PDF_BYTES + 1)
    if len(data) > _MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds 50 MB limit")

    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_OCR_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF remediation jobs for this organization. Please retry shortly.")
    try:
        if not _PDF_OCR_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Too many concurrent PDF remediation jobs. Please retry shortly.")
        try:
            base_name = os.path.splitext(os.path.basename(file.filename or "document.pdf"))[0]
            remediated_bytes, before, after, actions = await run_in_threadpool(
                remediate_pdf_bytes,
                data,
                title=title.strip() or base_name,
                language=language,
                run_ocr=run_ocr,
            )
            is_tagged = bool(after.get("is_tagged"))
            return {
                "filename": f"{base_name}_accessible.pdf",
                "is_tagged": is_tagged,
                "remediation_scope": "full" if is_tagged else "metadata_ocr_only",
                "before": before,
                "after": after,
                "actions_taken": actions,
                "pdf_base64": base64.b64encode(remediated_bytes).decode("ascii"),
            }
        finally:
            _PDF_OCR_SEMAPHORE.release()
    finally:
        _TENANT_OCR_LIMITER.release(tenant_slug)


@router.post("/accessible-html")
async def convert_uploaded_pdf_to_html(
    file: UploadFile = File(...),
    title: str = Form("", max_length=240),
    _: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    """Convert an uploaded PDF (with OCR fallback) into clean semantic HTML."""
    # audit-exempt: stateless uploaded-PDF HTML conversion
    require_not_demo_mode("Converting PDFs to accessible HTML")
    data = await file.read(_MAX_PDF_BYTES + 1)
    if len(data) > _MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds 50 MB limit")
    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_OCR_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF conversion jobs for this organization. Please retry shortly.")
    try:
        if not _PDF_OCR_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Too many concurrent PDF conversion jobs. Please retry shortly.")
        try:
            base_name = os.path.splitext(os.path.basename(file.filename or "document.pdf"))[0]
            return await run_in_threadpool(pdf_to_accessible_html, data, title=title.strip() or base_name)
        finally:
            _PDF_OCR_SEMAPHORE.release()
    finally:
        _TENANT_OCR_LIMITER.release(tenant_slug)


_MAX_AUDIT_TOTAL_BYTES = 100 * 1024 * 1024  # 100 MiB aggregate per audit request
_MAX_AUDIT_SECONDS = 45  # the page asks for the rest in its next request


_RESIDENT_FACING_TYPES = frozenset({"notice", "agenda_packet", "codification", "record"})


@router.get("/audit")
def audit_stored_pdfs(
    module: str = Query("all", max_length=64),
    status: str = Query("all", pattern="^(all|non_compliant|needs_attention|compliant)$"),
    triage: str = Query("all", pattern="^(all|active|archive_candidate|archived_exempt|companion_approved|stale_companion)$"),
    limit: int = Query(50, ge=1, le=50),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("settings.manage")),
):
    """Scan stored PDFs across modules and return WCAG 2.1 AA / PDF/UA compliance scores."""
    from .pdf_check import _PDF_CHECK_SEMAPHORE, _TENANT_CHECK_LIMITER, check_pdf_compliance

    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_CHECK_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=503, detail="PDF compliance checker is busy for this organization. Please retry shortly.")
    try:
        if not _PDF_CHECK_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=503, detail="PDF compliance checker is busy. Please retry shortly.")
        try:
            triage_map: dict[tuple[str, int], tuple[str, str]] = {}
            companion_map: dict[tuple[str, int], tuple[str, str, str | None]] = {}
            finalized_keys: set[tuple[str, int]] = set()
            open_requests = 0
            with pool.connection() as conn:
                from .agendas.helpers import _is_council_finalized

                all_targets = _collect_audit_targets(conn, module_filter=module, limit=None)
                for r in conn.execute("SELECT source_type, source_id, triage_status, exempt_reason FROM pdf_triage_status").fetchall():
                    triage_map[(str(r[0]), int(r[1]))] = (str(r[2]), str(r[3] or ""))
                for r in conn.execute("SELECT source_type, source_id, status, reviewed_by, reviewed_at FROM accessible_html_companions").fetchall():
                    companion_map[(str(r[0]), int(r[1]))] = (str(r[2]), str(r[3] or ""), r[4].isoformat() if r[4] else None)
                req_row = conn.execute(
                    "SELECT COUNT(*) FROM pdf_remediation_requests WHERE status IN ('open', 'in_progress')"
                ).fetchone()
                open_requests = int(req_row[0]) if req_row else 0

                def _matches_triage(t_row: dict[str, Any]) -> bool:
                    k = (str(t_row["source_type"]), int(t_row["source_id"]))
                    tr_st = triage_map.get(k, ("active", ""))[0]
                    cp_st = companion_map.get(k, ("", "", None))[0]
                    if triage == "active":
                        return tr_st == "active"
                    if triage == "archive_candidate":
                        return tr_st == "archive_candidate"
                    if triage == "archived_exempt":
                        return tr_st == "archived_exempt"
                    if triage == "companion_approved":
                        return cp_st == "approved"
                    if triage == "stale_companion":
                        return cp_st == "stale"
                    return True

                filtered_targets = [t for t in all_targets if _matches_triage(t)] if triage != "all" else all_targets
                total_available = len(filtered_targets)
                # offset counts documents scanned, so a status filter can page past the per-request byte limit
                targets = filtered_targets[offset : offset + limit] if status == "all" else filtered_targets[offset:]
                for t in targets:
                    st = str(t["source_type"])
                    sid = int(t["source_id"])
                    if st in ("agenda_packet", "agenda_minutes"):
                        if _is_council_finalized(conn, sid):
                            finalized_keys.add((st, sid))
                    elif st == "agenda_document":
                        ag_row = conn.execute(
                            "SELECT i.agenda_id FROM agenda_documents d "
                            "JOIN agenda_items i ON i.id = d.agenda_item_id WHERE d.id = %s",
                            (sid,),
                        ).fetchone()
                        if ag_row and ag_row[0] is not None and _is_council_finalized(conn, int(ag_row[0])):
                            finalized_keys.add((st, sid))

            client = _storage()
            bucket = _bucket()
            items: list[dict[str, Any]] = []
            bytes_read = 0
            scanned_count = 0
            truncated = False
            status_map = {
                "compliant": "Compliant",
                "needs_attention": "Needs Attention",
                "non_compliant": "Non-Compliant",
            }
            want_summary = status_map.get(status)
            deadline = time.monotonic() + _MAX_AUDIT_SECONDS
            for t in targets:
                if bytes_read >= _MAX_AUDIT_TOTAL_BYTES or time.monotonic() > deadline:
                    truncated = True
                    break
                if len(items) >= limit:
                    break
                scanned_count += 1
                try:
                    raw = _read_bounded_storage_pdf(client, bucket, t["object_key"])
                    bytes_read += len(raw)
                    rep = check_pdf_compliance(raw, filename=t["filename"])
                except HTTPException as exc:
                    rep = {
                        "filename": t["filename"],
                        "page_count": 0,
                        "compliant": False,
                        "summary": "Non-Compliant",
                        "score": 0,
                        "checks": [{"id": "read", "label": "PDF Read", "status": "fail", "detail": str(exc.detail)}],
                    }
                except Exception:
                    logger.warning("Failed reading or checking stored PDF %s", t["object_key"], exc_info=True)
                    rep = {
                        "filename": t["filename"],
                        "page_count": 0,
                        "compliant": False,
                        "summary": "Non-Compliant",
                        "score": 0,
                        "checks": [{"id": "read", "label": "PDF Read", "status": "fail", "detail": "Could not read or parse PDF"}],
                    }
                if want_summary is not None and rep.get("summary") != want_summary:
                    continue
                key = (str(t["source_type"]), int(t["source_id"]))
                tr_status, tr_reason = triage_map.get(key, ("active", ""))
                comp_status, comp_by, comp_at = companion_map.get(key, ("", "", None))
                is_resident_facing = str(t["source_type"]) in _RESIDENT_FACING_TYPES
                score_val = int(rep.get("score") or 0)
                priority_score = (
                    (0 if tr_status == "archived_exempt" else 40)
                    + (20 if is_resident_facing else 0)
                    + (25 if comp_status == "stale" else (15 if comp_status != "approved" and rep.get("summary") != "Compliant" else 0))
                    + max(0, 100 - score_val)
                )
                items.append({
                    **t,
                    **rep,
                    "triage_status": tr_status,
                    "exempt_reason": tr_reason,
                    "archived_label": "Archived reference document" if tr_status == "archived_exempt" else "",
                    "companion_status": comp_status or None,
                    "companion_reviewed_by": comp_by,
                    "companion_reviewed_at": comp_at,
                    "is_finalized": key in finalized_keys,
                    "priority_score": priority_score,
                })
        finally:
            _PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)

    total = len(items)
    compliant_cnt = sum(1 for it in items if it["summary"] == "Compliant")
    warn_cnt = sum(1 for it in items if it["summary"] == "Needs Attention")
    fail_cnt = sum(1 for it in items if it["summary"] == "Non-Compliant")
    active_needing_attention = sum(
        1 for it in items
        if it["triage_status"] == "active"
        and it["summary"] != "Compliant"
        and it["companion_status"] != "approved"
    )
    companions_approved = sum(1 for it in items if it["companion_status"] == "approved")
    companions_stale = sum(1 for it in items if it["companion_status"] == "stale")
    archived_exempt = sum(1 for it in items if it["triage_status"] == "archived_exempt")
    avg_score = int(round(sum(it["score"] for it in items) / total)) if total else 100

    if status == "compliant":
        items = [it for it in items if it["summary"] == "Compliant"]
    elif status == "needs_attention":
        items = [it for it in items if it["summary"] == "Needs Attention"]
    elif status == "non_compliant":
        items = [it for it in items if it["summary"] == "Non-Compliant"]

    if triage == "active":
        items = [it for it in items if it["triage_status"] == "active"]
    elif triage == "archive_candidate":
        items = [it for it in items if it["triage_status"] == "archive_candidate"]
    elif triage == "archived_exempt":
        items = [it for it in items if it["triage_status"] == "archived_exempt"]
    elif triage == "companion_approved":
        items = [it for it in items if it["companion_status"] == "approved"]
    elif triage == "stale_companion":
        items = [it for it in items if it["companion_status"] == "stale"]

    items.sort(key=lambda it: (-int(it.get("priority_score") or 0), it["score"], it["title"]))
    next_offset_val = (offset + scanned_count) if (offset + scanned_count) < total_available else None
    has_more = next_offset_val is not None
    return {
        "summary": {
            "total": total,
            "scanned": scanned_count,
            "total_available": total_available,
            "next_offset": next_offset_val,
            "has_more": has_more,
            "compliant": compliant_cnt,
            "needs_attention": warn_cnt,
            "non_compliant": fail_cnt,
            "average_score": avg_score,
            "truncated": truncated,
            "active_needing_attention": active_needing_attention,
            "companions_approved": companions_approved,
            "companions_stale": companions_stale,
            "archived_exempt": archived_exempt,
            "open_requests": open_requests,
        },
        "items": items,
    }


class AuditRemediateIn(BaseModel):
    source_type: str = Field(..., max_length=1000)
    source_id: int
    title: str = Field("", max_length=240)
    language: str = Field("", max_length=24)
    run_ocr: bool = True


_REMEDIATE_TARGET_TABLES: dict[str, tuple[str, str, bool]] = {
    "agenda_document": ("agenda_documents", "object_key", True),
    "agenda_packet": ("agendas", "uploaded_packet_key", False),
    "agenda_minutes": ("agendas", "uploaded_minutes_key", False),
    "notice": ("city_notices", "attachment_key", False),
    "codification": ("code_sections", "object_key", False),
    "record": ("repository_files", "object_key", True),
}


@router.post("/audit/remediate")
def remediate_stored_pdf(
    body: AuditRemediateIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    """Remediate a stored PDF via staged object key and return before/after scores."""
    require_not_demo_mode("Remediating stored PDFs")
    from .agendas.helpers import _require_agenda_not_finalized

    with pool.connection() as conn:
        target = _resolve_single_target(conn, body.source_type, body.source_id)
        if target.get("agenda_id") is not None:
            _require_agenda_not_finalized(
                conn,
                int(target["agenda_id"]),
                conflict_detail="This agenda is finalized, so its stored PDF cannot be modified in place. Use Accessible HTML to publish a compliant companion instead.",
            )

    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_OCR_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF remediation jobs for this organization. Please retry shortly.")
    try:
        if not _PDF_OCR_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Too many concurrent PDF remediation jobs. Please retry shortly.")
        try:
            client = _storage()
            bucket = _bucket()
            raw = _read_bounded_storage_pdf(client, bucket, target["object_key"])

            remediated_bytes, before, after, actions = remediate_pdf_bytes(
                raw,
                title=body.title.strip() or target["default_title"],
                language=body.language,
                run_ocr=body.run_ocr,
            )
        finally:
            _PDF_OCR_SEMAPHORE.release()
    finally:
        _TENANT_OCR_LIMITER.release(tenant_slug)

    tbl, key_col, has_size_sha = _REMEDIATE_TARGET_TABLES[body.source_type]
    new_digest = hashlib.sha256(remediated_bytes).hexdigest()
    stripped_orig = strip_tenant_prefix(target["object_key"])
    parent_dir = stripped_orig.rsplit("/", 1)[0] if "/" in stripped_orig else "remediated"
    base_name = os.path.basename(stripped_orig) or "document.pdf"
    new_key = tenant_object_key(f"{parent_dir}/{uuid.uuid4().hex[:12]}_{base_name}")

    old_key = ""
    should_delete_old = False
    with staged_object(
        client,
        bucket,
        new_key,
        io.BytesIO(remediated_bytes),
        length=len(remediated_bytes),
        content_type="application/pdf",
    ):
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                sql.SQL("SELECT {} FROM {} WHERE id = %s FOR UPDATE").format(
                    sql.Identifier(key_col), sql.Identifier(tbl)
                ),
                (body.source_id,),
            ).fetchone()
            if not row or not row[0]:
                raise HTTPException(status_code=404, detail="Stored PDF record not found")
            old_key = row[0].lstrip("/")
            if old_key != target["object_key"]:
                raise HTTPException(status_code=409, detail="This PDF was replaced while it was being fixed. Run the fix again on the new file.")
            if target.get("agenda_id") is not None:
                _require_agenda_not_finalized(conn, int(target["agenda_id"]))
            if has_size_sha:
                conn.execute(
                    sql.SQL("UPDATE {} SET {} = %s, size_bytes = %s, sha256 = %s WHERE id = %s").format(
                        sql.Identifier(tbl), sql.Identifier(key_col)
                    ),
                    (new_key, len(remediated_bytes), new_digest, body.source_id),
                )
            else:
                conn.execute(
                    sql.SQL("UPDATE {} SET {} = %s WHERE id = %s").format(
                        sql.Identifier(tbl), sql.Identifier(key_col)
                    ),
                    (new_key, body.source_id),
                )
            if old_key and old_key != new_key:
                remaining_ref = conn.execute(
                    sql.SQL("SELECT 1 FROM {} WHERE ltrim({}, '/') = %s LIMIT 1").format(
                        sql.Identifier(tbl), sql.Identifier(key_col)
                    ),
                    (old_key,),
                ).fetchone()
                should_delete_old = remaining_ref is None
            from .pdf_companions import mark_companion_stale_if_changed

            mark_companion_stale_if_changed(conn, body.source_type, body.source_id, new_digest)
            is_tagged = bool(after.get("is_tagged"))
            scope_note = "tagged" if is_tagged else "metadata/OCR only, untagged"
            record_audit(
                user["username"],
                "pdf.remediate",
                body.source_type,
                str(body.source_id),
                f"Remediated {body.source_type} #{body.source_id} ({before['score']}% -> {after['score']}%, {scope_note})",
                conn=conn,
            )

    if should_delete_old:
        _remove_storage_objects([old_key])

    is_tagged = bool(after.get("is_tagged"))
    return {
        "source_type": body.source_type,
        "source_id": body.source_id,
        "object_key": new_key,
        "is_tagged": is_tagged,
        "remediation_scope": "full" if is_tagged else "metadata_ocr_only",
        "before": before,
        "after": after,
        "actions_taken": actions,
    }


@router.get("/audit/{source_type}/{source_id}/html")
def stored_pdf_accessible_html(
    source_type: str,
    source_id: int,
    _: dict = Depends(require_permission("settings.manage")),
):
    """Return an accessible semantic HTML companion view for a stored PDF."""
    with pool.connection() as conn:
        target = _resolve_single_target(conn, source_type, source_id)
    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_OCR_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF conversion jobs for this organization. Please retry shortly.")
    try:
        if not _PDF_OCR_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Too many concurrent PDF conversion jobs. Please retry shortly.")
        try:
            raw = _read_bounded_storage_pdf(_storage(), _bucket(), target["object_key"])
            return pdf_to_accessible_html(raw, title=target["default_title"])
        finally:
            _PDF_OCR_SEMAPHORE.release()
    finally:
        _TENANT_OCR_LIMITER.release(tenant_slug)
