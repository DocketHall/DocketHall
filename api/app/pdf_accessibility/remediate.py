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

"""PDF WCAG 2.1 AA / ADA remediation, accessible HTML conversion, and the routes for stored files."""
import base64
from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
import html
import io
import logging
import os
import re
from typing import Annotated, Any, NamedTuple
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..db import pool
from ..registry.module_parts import StoredPdfKind
from ..storage import (
    PDF_TO_CHECK, document_bucket, document_storage, open_stored_file, read_upload, staged_object, StoredFileResponse,
)
from ..tenancy import get_current_tenant_slug, strip_tenant_prefix, tenant_object_key
from ..pdf import check as pdf_check
from ..pdf.access import require_document_staff
from ..pdf.check_report import is_placeholder_title, named_pages
from ..pdf.ocr import extract_pdf_document
from ..pdf.limits import _PDF_OCR_SEMAPHORE, _TENANT_OCR_LIMITER
from ..processes.separate_process import PdfJobError, UnreadablePdfError, run_job
from .language_tag import LanguageTag
from ..db.rows import Conn
from . import stored_files
from .stored_audit import _audit_report, _check_slot, _load_audit_context, _scan_audit_targets
from .stored_files import is_key_in_current_tenant, original_bytes, repaired_from, resolve_single_target, stored_pdf_kind
from .web_versions import remember_conversion, unsure_word_warnings
from .status import mark_companion_stale_if_changed, require_source_permission, source_types_for, what_a_change_withdraws
from ..saving.ask_first import ask_first
from .answers import PdfAuditOut, ConvertedDocumentOut, RepairedPdfOut, UploadRemediationOut

logger = logging.getLogger(__name__)
router = APIRouter()

_REPAIR_WORKER = "app.pdf_accessibility.repair_worker"


def _run_repair_job(job: str, pdf_bytes: bytes, **options: Any) -> tuple[Any, bytes]:
    """One step of repairing or converting a PDF, in a separate process with limits."""
    try:
        return run_job(_REPAIR_WORKER, job, pdf_bytes, **options)
    except PdfJobError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except UnreadablePdfError as exc:
        raise HTTPException(status_code=400, detail="Unable to parse PDF document") from exc


def _described(pdf_bytes: bytes, verb: str) -> dict[str, Any]:
    """The page count and language of a PDF that can be worked on."""
    if not pdf_bytes or not pdf_bytes.lstrip()[:8].startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File is not a valid PDF document")
    about, _ = _run_repair_job("describe", pdf_bytes)
    if about["encrypted"]:
        raise HTTPException(
            status_code=400,
            detail=f"Encrypted PDFs cannot be {verb} automatically. Save a copy without a password or restrictions and use that.",
        )
    if about["pages"] > 500:
        raise HTTPException(status_code=413, detail="PDF exceeds maximum supported page count (500 pages)")
    return about


def source_gaps(pdf_bytes: bytes) -> list[dict[str, str]]:
    """What a web version cannot be trusted to carry over, for a person to handle one by one.

    Computed from the file alone (no OCR), so conversion and approval always agree.
    """
    return _run_repair_job("source_gaps", pdf_bytes)[0]


def _apply_ocr_text_layer(
    pdf_bytes: bytes, language: str = "", warnings: list[str] | None = None, tagged: bool = False
) -> tuple[bytes, list[int], list[int]]:
    """Overlay invisible selectable OCR text onto pages lacking extractable text, and onto scans with a typed stamp.

    New words are outside the tags of a ``tagged`` file, so there the labels of a drawing are not worth adding.
    Returns the PDF, the 1-based pages that gained text, and the pages still without readable text.
    The caller must hold the OCR slot.
    """
    extracted = extract_pdf_document(
        pdf_bytes, enable_ocr=True, ocr_slot_held=True, language=language, with_words=True
    )
    unread = extracted.get("unread_pages") or []
    # A page that OCR could not read may still have a page number; writing that again would not make it searchable
    pages_data = ["" if n in unread else text for n, text in enumerate(extracted.get("pages_text") or [], 1)]
    words_by_page = extracted.get("ocr_words") or {}
    add_to = set(extracted.get("added_to_pages") or [])
    labels = add_to & set(extracted.get("stamped_pages") or []) - set(extracted.get("scan_pages") or []) if tagged else set()
    words_by_page = {idx: words for idx, words in words_by_page.items() if idx + 1 not in labels}
    if warnings is not None and labels:
        warnings.append(
            f"The picture on {named_pages(sorted(labels))} has a few words that were not added, because they would be "
            "outside the document's tags. Check that the description of the picture gives them."
        )
    if warnings is not None and extracted.get("low_confidence_pages"):
        warnings.append(
            f"OCR was not sure of the text on {named_pages(extracted['low_confidence_pages'])}. "
            "Compare them with the original."
        )
    if warnings is not None:
        warnings.extend(extracted.get("notes") or [])
    if not any((text or "").strip() for text in pages_data):
        return pdf_bytes, [], sorted(set(unread))
    pages, out = _run_repair_job(
        "add_text_layer", pdf_bytes, pages_text=pages_data, words={str(idx): words for idx, words in words_by_page.items()},
        add_to=sorted(add_to),
    )
    return out or pdf_bytes, pages["added"], sorted({*unread, *pages["missing"]})


def remediate_pdf_bytes(
    pdf_bytes: bytes,
    title: str = "",
    language: str = "",
    run_ocr: bool = True,
    fallback_title: str = "",
) -> tuple[bytes, dict[str, Any], dict[str, Any], list[str]]:
    """Remediate PDF accessibility metadata, and optionally add an OCR text layer.

    An empty ``language`` keeps what the document declares, and is never guessed. An empty ``title`` keeps the file's own,
    and ``fallback_title`` is for a file without a usable one. The bytes come back as they were when there was nothing to
    change. A digitally signed file is refused, because any change breaks its signature.
    """
    about = _described(pdf_bytes, "remediated")
    if about.get("signed"):
        raise HTTPException(
            status_code=400,
            detail="This PDF has a digital signature, and a change would break it, so it was not changed. "
            "Fix the original document and sign it again.",
        )
    before = pdf_check.check_pdf_compliance(pdf_bytes, filename=title or "document.pdf")
    working_bytes = pdf_bytes
    actions: list[str] = []
    text_added = False

    text_check = next((c for c in before.get("checks", []) if c.get("id") == "text"), None)
    if run_ocr and text_check and (text_check.get("status") == "fail" or before.get("barely_typed_pages")):
        try:
            declared = (language or "").strip() or about["language"]
            ocr_warnings: list[str] = []
            working_bytes, ocr_pages, missing_pages = _apply_ocr_text_layer(
                working_bytes, language=declared, warnings=ocr_warnings, tagged=bool(before.get("is_tagged"))
            )
            actions.extend(ocr_warnings)
            if ocr_pages:
                text_added = True
                actions.append(
                    f"Added searchable OCR text layer to {named_pages(ocr_pages)}. "
                    "The text can then be searched, but that does not make it accessible."
                    + (" The text is outside the document's tags, so a screen reader may skip it." if before.get("is_tagged") else "")
                )
            if missing_pages:
                actions.append(f"{named_pages(missing_pages, 'still has', 'still have', word='Page')} no readable text, which needs manual work")
        except Exception:
            logger.warning("OCR text-layer remediation failed", exc_info=True)
            actions.append("OCR could not be completed, so scanned pages still have no searchable text")

    done, remediated_bytes = _run_repair_job(
        "update_details", working_bytes, title=title or "", language=language or "", fallback_title=fallback_title
    )
    if not text_added and not done["actions"]:
        return pdf_bytes, before, before, actions
    if len(remediated_bytes) > PDF_TO_CHECK.max_bytes:
        raise HTTPException(status_code=413, detail=f"The repaired file would not be {PDF_TO_CHECK.size}, so the file was not changed")
    actions.extend(done["actions"])
    after = pdf_check.check_pdf_compliance(remediated_bytes, filename=done["title"])
    if not after.get("is_tagged"):
        actions.insert(
            0,
            "Metadata and OCR only — document is not tagged (/MarkInfo /StructTreeRoot absent). Screen readers still lack headings, lists, and table structure.",
        )
    return remediated_bytes, before, after, actions


def _titles_from(label: str) -> dict[str, str]:
    """How a stored item's name is used. One that is only a file name must not replace the title that the PDF has."""
    return {"fallback_title": label} if is_placeholder_title(label) else {"title": label}


def pdf_to_accessible_html(
    pdf_bytes: bytes, title: str = "", original: bytes | None = None, fallback_title: str = ""
) -> dict[str, Any]:
    """Convert a PDF into a draft web version: from its tags when it has them, page text otherwise.

    Without a ``title`` the page is called what the PDF calls itself, or ``fallback_title`` when that says nothing.
    ``original`` is the file before it was repaired. It is read instead, because a repaired scan carries hidden OCR
    text and no longer looks like a scan. The caller must hold the OCR slot.
    """
    about = _described(pdf_bytes, "converted")
    doc_lang = about["language"].strip()[:24]
    source = original or pdf_bytes
    try:
        extracted = extract_pdf_document(source, enable_ocr=True, ocr_slot_held=True, language=doc_lang)
    except PdfJobError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except UnreadablePdfError as exc:
        raise HTTPException(status_code=400, detail="Unable to parse PDF document") from exc
    unread_pages = extracted.get("unread_pages") or []
    pages = extracted.get("pages_text") or []
    own_title = "" if is_placeholder_title(about["title"]) else about["title"]
    doc_title = title.strip() or own_title or fallback_title.strip() or "Accessible Document View"

    structured_pages: list[dict[str, Any]] = []
    sections: list[str] = []
    for idx, page_txt in enumerate(pages):
        pnum = idx + 1
        raw_txt = (page_txt or "").strip()
        if raw_txt:
            raw_paras = [para.strip() for para in raw_txt.split("\n\n") if para.strip()] or [raw_txt]
            body_html = "\n".join(f"<p>{html.escape(para).replace(chr(10), '<br />')}</p>" for para in raw_paras)
        else:
            raw_paras = []
            note = "The text on this page could not be read." if pnum in unread_pages else "No extractable text on this page."
            body_html = f"<p><em>{note}</em></p>"
        structured_pages.append({"page": pnum, "paragraphs": raw_paras})
        sections.append(f'<section aria-label="Page {pnum}">\n  <h2>Page {pnum}</h2>\n  {body_html}\n</section>')

    warnings = list(extracted.get("warnings") or []) + unsure_word_warnings(extracted.get("unsure_words") or {})
    tagged_body = ""
    gaps: list[dict[str, str]] = []
    try:
        gaps = source_gaps(source)
        only_added = set(extracted.get("ocr_pages") or []) <= set(extracted.get("added_to_pages") or [])
        if not extracted.get("used_ocr") or only_added:
            tagged_body = _run_repair_job("tagged_body_html", source)[0]
            if tagged_body:
                # The tags do not hold the words of a stamped scan
                tagged_body = "\n".join([tagged_body, *(sections[n - 1] for n in extracted.get("scan_pages") or [] if pages[n - 1])])
    except Exception:
        logger.warning("Could not rebuild the document from its tags", exc_info=True)
        warnings.append("The document's structure could not be read, so only page text was converted.")
    if not tagged_body:
        warnings.append("This PDF has no usable tags, so headings, lists and tables were not recognised. Add them by hand.")

    full_html = (
        '<article class="accessible-pdf-doc">\n'
        f"<h1>{html.escape(doc_title)}</h1>\n"
        + (tagged_body or "\n".join(sections))
        + "\n</article>"
    )
    return {
        "title": doc_title,
        "page_count": len(pages),
        "language": doc_lang,
        "source_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "unread_pages": unread_pages,
        "warnings": warnings,
        "gaps": gaps,
        "from_tags": bool(tagged_body),
        "used_ocr": bool(extracted.get("used_ocr")),
        "html": full_html,
        "pages": structured_pages,
    }


def _remaining(report: dict[str, Any]) -> list[str]:
    """What the automatic checks still find. The tool only sets metadata and adds OCR text."""
    return [f"{c['label']}: {c['detail']}" for c in report.get("checks", []) if c["status"] != "pass"]


@contextmanager
def _ocr_slot(work: str) -> Iterator[None]:
    """One turn with OCR for this organization and this server, or a 429 when they are busy."""
    tenant_slug = get_current_tenant_slug()
    if not _TENANT_OCR_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail=f"Too many concurrent PDF {work} jobs for this organization. Please retry shortly.")
    try:
        if not _PDF_OCR_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail=f"Too many concurrent PDF {work} jobs. Please retry shortly.")
        try:
            yield
        finally:
            _PDF_OCR_SEMAPHORE.release()
    finally:
        _TENANT_OCR_LIMITER.release(tenant_slug)


@router.post("/remediate", response_model=UploadRemediationOut, response_model_exclude_unset=True)
async def remediate_uploaded_pdf(
    file: UploadFile = File(...),
    title: str = Form("", max_length=240),
    language: Annotated[LanguageTag, Form()] = "",
    run_ocr: bool = Form(True),
    _: dict = Depends(require_document_staff),
):
    """Remediate an uploaded PDF and return before/after compliance reports + remediated PDF."""
    # audit-exempt: stateless uploaded-PDF remediation
    require_not_demo_mode("Remediating PDFs")
    data = await read_upload(file, PDF_TO_CHECK)

    with _ocr_slot("remediation"):
        base_name = os.path.splitext(os.path.basename(file.filename or "document.pdf"))[0]
        remediated_bytes, before, after, actions = await run_in_threadpool(
            remediate_pdf_bytes, data, title=title.strip(), language=language, run_ocr=run_ocr, fallback_title=base_name
        )
        named_after_file = f'Set document /Title to "{base_name}"'
        if not title.strip() and named_after_file in actions:
            actions[actions.index(named_after_file)] = (
                f"{named_after_file}, the name of the file. If that does not say what the document is, type a title and run this again."
            )
        return {
            "filename": f"{base_name}_updated.pdf",
            "changed": remediated_bytes != data,
            "is_tagged": bool(after.get("is_tagged")),
            "remediation_scope": "metadata_ocr_only",
            "remaining_problems": _remaining(after),
            "before": before,
            "after": after,
            "actions_taken": actions,
            "pdf_base64": base64.b64encode(remediated_bytes).decode("ascii"),
        }


@router.post("/accessible-html", response_model=ConvertedDocumentOut, response_model_exclude_unset=True)
async def convert_uploaded_pdf_to_html(
    file: UploadFile = File(...),
    title: str = Form("", max_length=240),
    _: dict = Depends(require_document_staff),
):
    """Convert an uploaded PDF (with OCR fallback) into clean semantic HTML."""
    # audit-exempt: stateless uploaded-PDF HTML conversion
    require_not_demo_mode("Converting PDFs to web pages")
    data = await read_upload(file, PDF_TO_CHECK)
    with _ocr_slot("conversion"):
        base_name = os.path.splitext(os.path.basename(file.filename or "document.pdf"))[0]
        return await run_in_threadpool(pdf_to_accessible_html, data, title=title, fallback_title=base_name)


@router.get("/audit", response_model=PdfAuditOut, response_model_exclude_unset=True)
def audit_stored_pdfs(
    module: str = Query("all", max_length=64),
    status: str = Query("all", pattern="^(all|non_compliant|needs_attention|needs_review)$"),
    triage: str = Query("all", pattern="^(all|active|archive_candidate|archived_exempt|companion_approved|stale_companion)$"),
    limit: int = Query(50, ge=1, le=50),
    offset: int = Query(0, ge=0),
    user: dict = Depends(require_permission("settings.manage")),
):
    """Run the automatic checks on the stored files this person may open.

    Not listed: the packets, summaries, minutes and code book PDFs that DocketHall makes itself, which are tagged when
    they are made and replaced whenever their content changes, and notice files linked from another website, which the
    server does not fetch.
    """
    with _check_slot():
        with pool.connection() as conn:
            ctx = _load_audit_context(
                conn, module=module, status=status, triage=triage, limit=limit, offset=offset,
                source_types=source_types_for(user),
            )
        items, scanned_count, truncated = _scan_audit_targets(ctx, status, limit)

    return _audit_report(
        items, ctx, status=status, triage=triage, offset=offset, scanned_count=scanned_count, truncated=truncated
    )


class AuditRemediateIn(BaseModel):
    source_type: str = Field(..., max_length=1000)
    source_id: int
    title: str = Field("", max_length=240)
    language: LanguageTag = ""
    run_ocr: bool = True


def _ask_to_change(conn: Conn, body: AuditRemediateIn, name: str) -> tuple[bool, bool]:
    """Ask before a stored file is replaced. Answers whether that ends an approval, and an exemption."""
    approved, exempt = what_a_change_withdraws(conn, body.source_type, body.source_id)
    ask_first(
        "repair_pdf", f"Fix the stored file of “{name}”?", button="Fix the File", danger=True,
        because=[
            "The fixed file takes its place. The server keeps a copy of the file as it is now, but it cannot be put back from here.",
            "The approved web version goes offline, and the PDF is public, until somebody approves the web version again." if approved else "",
            "The exemption is removed, because it covers only the unchanged file." if exempt else "",
        ],
    )
    return approved, exempt


class _Repair(NamedTuple):
    """A repaired file that is about to replace the stored one, and what it was made from."""

    target: dict[str, Any]
    raw: bytes
    remediated: bytes
    new_key: str
    new_digest: str


def _new_object_key(object_key: str) -> str:
    """Where the repaired file goes: beside the old one, under a new name."""
    stripped_orig = strip_tenant_prefix(object_key)
    parent_dir = stripped_orig.rsplit("/", 1)[0] if "/" in stripped_orig else "remediated"
    base_name = os.path.basename(stripped_orig) or "document.pdf"
    return tenant_object_key(f"{parent_dir}/{uuid.uuid4().hex[:12]}_{base_name}")


def _replace_stored_file(
    conn: Conn, body: AuditRemediateIn, user: dict, kind: StoredPdfKind, repair: _Repair
) -> tuple[bool, bool]:
    """Point the record at the repaired file and keep the old one. Answers what the change withdrew."""
    old_key = kind.stored_in.key(conn, body.source_id, lock="FOR UPDATE").lstrip("/")
    if not old_key:
        raise HTTPException(status_code=404, detail="Stored PDF record not found")
    if old_key != repair.target["object_key"]:
        raise HTTPException(status_code=409, detail="This PDF was replaced while it was being fixed. Run the fix again on the new file.")
    kind.require_unlocked(conn, body.source_id)
    web_version_withdrawn, exemption_revoked = _ask_to_change(conn, body, repair.target["default_title"])
    kind.stored_in.replace(conn, body.source_id, repair.new_key, len(repair.remediated), repair.new_digest)
    # The file as it was received is kept: it may be the record copy
    conn.execute(
        "INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes, created_by, repaired_sha256) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (body.source_type, body.source_id, old_key, hashlib.sha256(repair.raw).hexdigest(), len(repair.raw), user["username"], repair.new_digest),
    )

    mark_companion_stale_if_changed(conn, body.source_type, body.source_id, repair.new_digest)
    return web_version_withdrawn, exemption_revoked


@router.post("/audit/remediate", response_model=RepairedPdfOut, response_model_exclude_unset=True)
def remediate_stored_pdf(
    body: AuditRemediateIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    """Remediate a stored PDF via staged object key and return before/after scores."""
    require_not_demo_mode("Remediating stored PDFs")
    require_source_permission(user, body.source_type)

    with pool.connection() as conn:
        target = resolve_single_target(conn, body.source_type, body.source_id)
        if not target["object_key"].lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Only PDF files can be updated here")
        kind = stored_pdf_kind(body.source_type)
        kind.require_unlocked(conn, body.source_id)

    with _ocr_slot("remediation"):
        client = document_storage()
        bucket = document_bucket()
        raw = stored_files.read_bounded_storage_pdf(bucket, target["object_key"])

        remediated_bytes, before, after, actions = remediate_pdf_bytes(
            raw,
            language=body.language,
            run_ocr=body.run_ocr,
            **({"title": body.title.strip()} if body.title.strip() else _titles_from(target["default_title"])),
        )

    result = {
        "source_type": body.source_type,
        "source_id": body.source_id,
        "is_tagged": bool(after.get("is_tagged")),
        "remediation_scope": "metadata_ocr_only",
        "remaining_problems": _remaining(after),
        "before": before,
        "after": after,
        "actions_taken": actions,
    }
    if remediated_bytes == raw:
        return {
            **result, "object_key": target["object_key"], "changed": False, "original_kept": False,
            "web_version_withdrawn": False, "exemption_revoked": False,
        }
    new_digest = hashlib.sha256(remediated_bytes).hexdigest()
    new_key = _new_object_key(target["object_key"])
    repair = _Repair(target=target, raw=raw, remediated=remediated_bytes, new_key=new_key, new_digest=new_digest)

    with (
        staged_object(
            client,
            bucket,
            new_key,
            io.BytesIO(remediated_bytes),
            length=len(remediated_bytes),
            content_type="application/pdf",
        ),
        pool.connection() as conn,
        conn.transaction(),
    ):
        web_version_withdrawn, exemption_revoked = _replace_stored_file(conn, body, user, kind, repair)
        scope_note = "metadata/OCR only, tagged" if after.get("is_tagged") else "metadata/OCR only, untagged"
        record_audit(
            user["username"],
            "pdf.remediate",
            body.source_type,
            str(body.source_id),
            f"Remediated {body.source_type} #{body.source_id} ({before['score']}% -> {after['score']}%, {scope_note})"
            + ("; web version withdrawn" if web_version_withdrawn else "")
            + ("; exemption removed" if exemption_revoked else ""),
            conn=conn,
        )

    return {
        **result, "object_key": new_key, "changed": True, "original_kept": True,
        "web_version_withdrawn": web_version_withdrawn, "exemption_revoked": exemption_revoked,
    }


def _staff_pdf_response(object_key: str, filename: str) -> StoredFileResponse:
    """In pieces, so that slow downloads of large files do not fill the memory."""
    stored = open_stored_file(
        object_key, PDF_TO_CHECK.max_bytes, missing="Stored PDF not found", too_large="Stored PDF exceeds 50 MB limit"
    )
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("._") or "document.pdf"
    return StoredFileResponse(
        stored,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/audit/{source_type}/{source_id}/file", response_class=Response)
def stored_pdf_file(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_permission("settings.manage")),
):
    """The stored PDF, for staff to read beside its web version."""
    require_source_permission(user, source_type)
    with pool.connection() as conn:
        target = resolve_single_target(conn, source_type, source_id)
    return _staff_pdf_response(target["object_key"], os.path.basename(target["object_key"]))


@router.get("/audit/{source_type}/{source_id}/original", response_class=Response)
def original_pdf_file(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_permission("settings.manage")),
):
    """The file as first received, before any title, language or OCR update."""
    require_source_permission(user, source_type)
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT object_key FROM pdf_original_versions WHERE source_type = %s AND source_id = %s ORDER BY id LIMIT 1",
            (source_type, source_id),
        ).fetchone()
        target = resolve_single_target(conn, source_type, source_id)
    if row:
        current = hashlib.sha256(stored_files.read_bounded_storage_pdf(document_bucket(), target["object_key"])).hexdigest()
        with pool.connection() as conn:
            earlier = repaired_from(conn, source_type, source_id, current)
        # A repair made before the chain was recorded has only the order to go by
        row = earlier[-1] if earlier else row
    if not row or not is_key_in_current_tenant(row["object_key"]):
        raise HTTPException(status_code=404, detail="No earlier version is stored for this document")
    return _staff_pdf_response(row["object_key"].lstrip("/"), f"original_{os.path.basename(row['object_key'])}")


@router.get(
    "/audit/{source_type}/{source_id}/html", response_model=ConvertedDocumentOut, response_model_exclude_unset=True,
)
def stored_pdf_accessible_html(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_permission("settings.manage")),
):
    """Convert a stored PDF into a draft web version. Nothing is published."""
    require_source_permission(user, source_type)
    with pool.connection() as conn:
        target = resolve_single_target(conn, source_type, source_id)
    with _ocr_slot("conversion"):
        raw = stored_files.read_bounded_storage_pdf(document_bucket(), target["object_key"])
        original = original_bytes(source_type, source_id, hashlib.sha256(raw).hexdigest())
        result = pdf_to_accessible_html(raw, original=original, **_titles_from(target["default_title"]))
    remember_conversion(source_type, source_id, result)
    return result
