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
import re
import time
from typing import Any, NamedTuple
import uuid

import pymupdf as fitz
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from psycopg import sql
from psycopg.errors import UndefinedTable
from pydantic import BaseModel, Field
from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject

from ..agendas.schema import document_bucket, document_storage
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..codification_parser.ocr_and_clean import extract_pdf_document, format_page_list
from ..db import pool
from ..registry import is_module_enabled
from ..storage import staged_object
from ..tenancy import get_current_tenant_slug, strip_tenant_prefix, tenant_object_key
from .. import storage
from . import check as pdf_check
from ..agendas.helpers import is_council_finalized, require_agenda_not_finalized
from .check import (
    NEEDS_REVIEW,
    _TENANT_CHECK_LIMITER,
    analyze_structure,
    check_office_compliance,
    image_only_pages,
    is_placeholder_alt,
    table_needs_headers,
)
from .limits import _PDF_OCR_SEMAPHORE, _TENANT_OCR_LIMITER
from .status import mark_companion_stale_if_changed, setup_warnings
from ..rows import Conn

logger = logging.getLogger(__name__)
router = APIRouter()

_MAX_PDF_BYTES = 50 * 1024 * 1024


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


def _insert_positioned_words(page, words: list[dict]) -> bool:
    """Write each recognised word invisibly where it appears, in reading order."""
    font = fitz.Font("helv")
    written = False
    for word in words:
        width, height = word["x1"] - word["x0"], word["y1"] - word["y0"]
        length = font.text_length(word["text"], fontsize=1)
        if width <= 0 or height <= 0 or length <= 0:
            continue
        size = max(1.0, height * 0.9)
        # OCR boxes are in the coordinates of the page as displayed; text is written unrotated
        start = fitz.Point(word["x0"], word["y1"] - height * 0.18)
        origin = start * page.derotation_matrix
        scale = max(0.1, min(10.0, width / (length * size)))
        rotation = page.rotation
        stretch = fitz.Matrix(scale, 1) if rotation in (0, 180) else fitz.Matrix(1, scale)
        page.insert_text(
            origin, word["text"] + " ", fontsize=size, fontname="helv", render_mode=3,
            rotate=rotation, morph=(origin, stretch),
        )
        written = True
    return written


def _apply_ocr_text_layer(
    pdf_bytes: bytes, language: str = "", warnings: list[str] | None = None
) -> tuple[bytes, list[int], list[int]]:
    """Overlay invisible selectable OCR text onto pages lacking extractable text.

    Returns the PDF, the 1-based pages that gained text, and the pages still without readable text.
    The caller must hold the OCR slot.
    """
    extracted = extract_pdf_document(
        pdf_bytes, enable_ocr=True, ocr_slot_held=True, language=language, with_words=True
    )
    pages_data = extracted.get("pages_text") or []
    words_by_page = extracted.get("ocr_words") or {}
    if warnings is not None and extracted.get("low_confidence_pages"):
        warnings.append(
            f"OCR was not sure of the text on page(s) {format_page_list(extracted['low_confidence_pages'])}. "
            "Compare them with the original."
        )
    missing = set(extracted.get("unread_pages") or [])
    added: list[int] = []

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        for idx, page in enumerate(doc.pages()):
            page_txt = (pages_data[idx] or "").strip() if idx < len(pages_data) else ""
            if not page_txt or len((page.get_text("text") or "").strip()) >= _MIN_SEARCHABLE_CHARS:
                continue
            words = words_by_page.get(idx)
            if _insert_positioned_words(page, words) if words else _insert_hidden_text(page, page_txt):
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


def remediate_pdf_bytes(  # noqa: C901, PLR0912, PLR0915
    pdf_bytes: bytes,
    title: str = "",
    language: str = "",
    run_ocr: bool = True,
    add_bookmarks: bool = True,
) -> tuple[bytes, dict[str, Any], dict[str, Any], list[str]]:
    """Remediate PDF accessibility metadata, optional OCR text layer, and page bookmarks.

    An empty ``language`` keeps the language the document already declares.
    """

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

    before = pdf_check.check_pdf_compliance(pdf_bytes, filename=title or "document.pdf")
    working_bytes = pdf_bytes
    actions: list[str] = []

    text_check = next((c for c in before.get("checks", []) if c.get("id") == "text"), None)
    if run_ocr and text_check and text_check.get("status") in ("fail", "warn"):
        try:
            declared = (language or "").strip() or str(reader_check.root_object.get("/Lang") or "")
            ocr_warnings: list[str] = []
            working_bytes, ocr_pages, missing_pages = _apply_ocr_text_layer(
                working_bytes, language=declared, warnings=ocr_warnings
            )
            actions.extend(ocr_warnings)
            if ocr_pages:
                actions.append(
                    f"Added searchable OCR text layer to page(s) {format_page_list(ocr_pages)}. "
                    "This makes them searchable, not accessible."
                )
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

    existing_meta: dict = reader.metadata or {}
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
    if vp is not None and hasattr(vp, "get_object"):
        vp = vp.get_object()
    vp_dict = vp if isinstance(vp, DictionaryObject) else DictionaryObject()
    if not vp_dict.get("/DisplayDocTitle"):
        vp_dict[NameObject("/DisplayDocTitle")] = BooleanObject(True)
        root_obj[NameObject("/ViewerPreferences")] = vp_dict
        actions.append("Enabled DisplayDocTitle window preference")

    raw_root = reader.trailer.get("/Root")
    has_outlines = False
    try:
        resolved_root = raw_root.get_object() if raw_root is not None and hasattr(raw_root, "get_object") else raw_root
        has_outlines = isinstance(resolved_root, dict) and ("/Outlines" in resolved_root)
    except Exception:
        logger.debug("Could not read the document outline", exc_info=True)
        has_outlines = False

    if add_bookmarks and len(reader.pages) > 1 and not has_outlines:
        cap = min(len(reader.pages), 200)
        for idx in range(cap):
            writer.add_outline_item(title=f"Page {idx + 1}", page_number=idx)
        actions.append(f"Added {cap} page navigation bookmark(s)")

    out_buf = io.BytesIO()
    writer.write(out_buf)
    remediated_bytes = out_buf.getvalue()
    after = pdf_check.check_pdf_compliance(remediated_bytes, filename=clean_title)
    if not after.get("is_tagged"):
        actions.insert(
            0,
            "Metadata and OCR only — document is not tagged (/MarkInfo /StructTreeRoot absent). Screen readers still lack headings, lists, and table structure.",
        )
    return remediated_bytes, before, after, actions


_MAX_EMBEDDED_IMAGE_BYTES = 600_000  # base64; leaves room for the text within the web version's size limit
_MAX_WEB_VERSION_PAGES = 500
_MAX_IMAGE_SIDE = 900
_MAX_TABLE_SCAN_PAGES = 60


def _meaningful_images(page) -> int:
    """Raster pictures big enough to carry information (not rules, bullets or spacers)."""
    area = abs(page.rect.width * page.rect.height) or 1
    count = 0
    for info in page.get_image_info():
        box = fitz.Rect(info["bbox"])
        if box.width >= 32 and box.height >= 32 and abs(box.get_area()) / area > 0.005:
            count += 1
    return count


def _figures_by_page(figures: list[dict]) -> dict[int, list[dict]]:
    """Grouped once, so a document with very many figures is not searched again for every page."""
    grouped: dict[int, list[dict]] = {}
    for figure in figures:
        grouped.setdefault(figure["page"], []).append(figure)
    return grouped


def source_gaps(pdf_bytes: bytes) -> list[dict[str, str]]:  # noqa: C901, PLR0912
    """What a web version cannot be trusted to carry over, for a person to handle one by one.

    Computed from the file alone (no OCR), so conversion and approval always agree.
    """

    gaps: list[dict[str, str]] = []

    def add(gap_id: str, message: str) -> None:
        gaps.append({"id": gap_id, "message": message})

    reader = PdfReader(io.BytesIO(pdf_bytes))
    if reader.is_encrypted:
        return gaps
    if len(reader.pages) > _MAX_WEB_VERSION_PAGES:
        add("too-long", f"The PDF has more than {_MAX_WEB_VERSION_PAGES} pages. Compare the whole web version with it by hand.")
        return gaps
    root = reader.root_object
    tagged = "/StructTreeRoot" in root
    structure: dict[str, Any] = analyze_structure(reader) if tagged else {"content_refs": 0, "figures": [], "tables": []}
    tagged = tagged and bool(structure["content_refs"])
    pictures = set(image_only_pages(pdf_bytes)[0])
    for number in sorted(pictures):
        add(f"page-{number}", f"Page {number} is a picture. Check that all of its text and images are in the web version.")
    by_page = _figures_by_page(structure["figures"]) if tagged else {}
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(doc, 1):
            if number in pictures:
                continue
            images = _meaningful_images(page)
            if tagged:
                figures = by_page.get(number, [])
                described = [f for f in figures if f["alt"] and not is_placeholder_alt(f["alt"])]
                if len(figures) > len(described):
                    add(f"figures-{number}",
                        f"Page {number}: {len(figures) - len(described)} image(s) have no usable description. Add them with a description.")
                if len(described) > images:
                    add(f"drawings-{number}",
                        f"Page {number}: a chart or drawing was not copied. Check that its description says what it shows.")
                if images > len(figures):
                    add(f"images-{number}", f"Page {number}: an image outside the tags was not converted.")
            else:
                if images:
                    add(f"images-{number}", f"Page {number}: {images} image(s) were not converted. Add them with a description, or confirm they are decoration.")
                if number <= _MAX_TABLE_SCAN_PAGES and page.get_drawings():
                    try:
                        found = [t for t in page.find_tables(strategy="lines_strict").tables if t.row_count >= 2 and t.col_count >= 2]
                    except Exception:
                        logger.debug("Could not find tables on a page", exc_info=True)
                        found = []
                    if found:
                        add(f"tables-{number}", f"Page {number}: {len(found)} table(s) were not converted. Rebuild each with header cells.")
    if tagged:
        for index, table in enumerate(structure["tables"], 1):
            if not table["headers"] and table_needs_headers(table):
                add(f"table-{index}", f"Page {table['page'] or '?'}: a table has no header cells. Mark its header cells.")
    return gaps


def _data_image(block: dict, budget: list[int]) -> str:
    """A downscaled JPEG data URI for an image block, or '' when it cannot be embedded."""
    try:
        pix = fitz.Pixmap(block["image"])
        if pix.alpha or (pix.colorspace and pix.colorspace.n not in (1, 3)):
            pix = fitz.Pixmap(fitz.csRGB, pix, 0) if pix.alpha else fitz.Pixmap(fitz.csRGB, pix)
        while max(pix.width, pix.height) > _MAX_IMAGE_SIDE:
            pix.shrink(1)
        data = base64.b64encode(pix.tobytes("jpeg", jpg_quality=75)).decode("ascii")
    except Exception:
        logger.debug("Could not copy an image from the PDF", exc_info=True)
        return ""
    if len(data) > budget[0]:
        return ""
    budget[0] -= len(data)
    return f"data:image/jpeg;base64,{data}"


def _block_text(block: dict) -> str:
    out = ""
    for line in block.get("lines", []):
        text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
        if not text:
            continue
        out = out[:-1] + text if out.endswith("-") and text[:1].islower() else f"{out} {text}".strip()
    return out


def _plain_of(block: dict) -> str:
    if block.get("type") == 0:
        return _block_text(block)
    return " ".join(t for t in (_plain_of(b) for b in block.get("blocks", [])) if t)


def _std_role(block: dict) -> str:
    return str(block.get("std") or block.get("raw") or "")


def _tagged_block_html(block: dict, ctx: dict) -> str:  # noqa: C901, PLR0912, PLR0915
    """HTML for one MuPDF structure or text block, keeping the roles the PDF's tags give."""
    if block.get("type") == 0:
        return html.escape(_block_text(block))
    if block.get("type") == 1:
        return ""
    role = _std_role(block)
    children = block.get("blocks", [])

    def inner() -> str:
        return " ".join(part for part in (_tagged_block_html(c, ctx) for c in children) if part).strip()

    if role == "Figure":
        alts = ctx["alts"]
        alt = alts.pop(0) if alts else ""
        image = next((c for c in children if c.get("type") == 1), None)
        if image is None and ctx["images"]:
            image = ctx["images"].pop(0)
        elif image is not None and image in ctx["images"]:
            ctx["images"].remove(image)
        src = _data_image(image, ctx["budget"]) if image and alt else ""
        if src:
            return f'<figure><img src="{src}" alt="{html.escape(alt, quote=True)}"></figure>'
        label = html.escape(alt) if alt else "no description"
        return f"<figure><figcaption>Image not copied: {label}</figcaption></figure>"
    if role == "L":
        items = [c for c in children if c.get("type") == 2 and _std_role(c) == "LI"]
        labels = [_plain_of(g) for i in items for g in i.get("blocks", []) if _std_role(g) == "Lbl"]
        tag = "ol" if labels and all(re.match(r"^\(?[0-9A-Za-z]{1,4}[.)]", x.strip()) for x in labels) else "ul"
        body = inner()
        return f"<{tag}>{body}</{tag}>" if body else ""
    if role == "LI":
        parts = [_tagged_block_html(c, ctx) for c in children if _std_role(c) != "Lbl" or c.get("type") != 2]
        body = " ".join(p for p in parts if p)
        return f"<li>{body}</li>" if body else ""
    if role == "TR":
        cells = []
        for child in children:
            cell = _std_role(child)
            if cell not in ("TH", "TD"):
                continue
            text = _tagged_block_html(child, ctx)
            if cell == "TH":
                cells.append(f'<th scope="{ctx["scope"]}">{text}</th>')
            else:
                cells.append(f"<td>{text}</td>")
        return f"<tr>{''.join(cells)}</tr>" if cells else ""
    if role == "Table":
        previous = ctx["scope"]
        rows = [c for c in children if _std_role(c) == "TR"]
        parts = []
        for child in children:
            child_role = _std_role(child)
            if child_role in ("THead", "TBody", "TFoot"):
                ctx["scope"] = "col" if child_role == "THead" else "row"
            elif child_role == "TR":
                first = rows and child is rows[0]
                all_headers = all(_std_role(c) == "TH" for c in child.get("blocks", []) if c.get("type") == 2)
                ctx["scope"] = "col" if first and all_headers else "row"
            parts.append(_tagged_block_html(child, ctx))
        ctx["scope"] = previous
        body = "".join(parts)
        return f"<table>{body}</table>" if body else ""
    body = inner()
    if not body:
        return ""
    if role in ("H", "Title"):
        return f"<h2>{body}</h2>"
    if re.fullmatch(r"H[1-6]", role):
        level = min(6, int(role[1]) + 1)  # the page title is the only h1
        return f"<h{level}>{body}</h{level}>"
    wrappers = {"P": "p", "THead": "thead", "TBody": "tbody", "TFoot": "tfoot", "Caption": "caption", "BlockQuote": "blockquote"}
    wrapper = wrappers.get(role)
    return f"<{wrapper}>{body}</{wrapper}>" if wrapper else body


def _tagged_body_html(pdf_bytes: bytes) -> str:
    """The document rebuilt from its tag tree, or '' when there is no usable tree."""

    reader = PdfReader(io.BytesIO(pdf_bytes))
    if "/StructTreeRoot" not in reader.root_object:
        return ""
    structure = analyze_structure(reader)
    if not structure["content_refs"]:
        return ""
    budget = [_MAX_EMBEDDED_IMAGE_BYTES]
    by_page = _figures_by_page(structure["figures"])
    parts: list[str] = []
    flags = fitz.TEXTFLAGS_DICT | fitz.TEXT_COLLECT_STRUCTURE
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(doc, 1):
            blocks = page.get_text("dict", flags=flags).get("blocks", [])
            ctx = {
                "alts": [(f["alt"] or "").strip() for f in by_page.get(number, [])],
                "images": [b for b in page.get_text("dict").get("blocks", []) if b.get("type") == 1],
                "scope": "col",
                "budget": budget,
            }
            # Text outside every tag is kept as a paragraph rather than lost
            for block in blocks:
                if re.fullmatch(r"Page \d+( of \d+)?", _plain_of(block).strip()):
                    continue  # a running page number, not content
                part = _tagged_block_html(block, ctx)
                if not part:
                    continue
                parts.append(part if block.get("type") == 2 else f"<p>{part}</p>")
            for alt in ctx["alts"]:  # figures with nothing for the page text to report (vector drawings)
                label = html.escape(alt) if alt else "no description"
                parts.append(f"<figure><figcaption>Image not copied: {label}</figcaption></figure>")
    return re.sub(r"<p>\s*(<figure>(?:(?!</figure>).)*</figure>)\s*</p>", r"\1", "\n".join(parts), flags=re.S)


def pdf_to_accessible_html(pdf_bytes: bytes, title: str = "") -> dict[str, Any]:
    """Convert a PDF into a draft web version: from its tags when it has them, page text otherwise.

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

    extracted = extract_pdf_document(pdf_bytes, enable_ocr=True, ocr_slot_held=True, language=doc_lang)
    unread_pages = extracted.get("unread_pages") or []
    pages = extracted.get("pages_text") or []
    doc_title = (title or "").strip() or "Accessible Document View"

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

    warnings = list(extracted.get("warnings") or [])
    tagged_body = ""
    gaps: list[dict[str, str]] = []
    try:
        gaps = source_gaps(pdf_bytes)
        if not extracted.get("used_ocr"):
            tagged_body = _tagged_body_html(pdf_bytes)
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


_SOURCE_TYPE_MODULE: dict[str, str] = {
    "agenda_document": "agendas",
    "agenda_packet": "agendas",
    "agenda_minutes": "agendas",
    "notice": "communications",
    "codification": "codification",
    "record": "records",
}


def _collect_audit_targets(conn: Conn, module_filter: str = "all", limit: int | None = 100) -> list[dict[str, Any]]:
    slug = get_current_tenant_slug() or "default"
    specs: list[tuple[str, str, str]] = [
        (
            "agenda_document",
            "Agendas",
            "SELECT d.id, d.object_key, COALESCE(NULLIF(d.title, ''), NULLIF(d.filename, ''), 'Agenda Document') AS label, "
            "COALESCE(d.filename, 'document.pdf') AS filename "
            "FROM agenda_documents d "
            "WHERE d.object_key <> '' AND (LOWER(d.filename) LIKE '%.pdf' OR d.content_type = 'application/pdf') "
            "ORDER BY d.id DESC",
        ),
        (
            "agenda_packet",
            "Agendas",
            "SELECT id, uploaded_packet_key AS object_key, title || ' — Packet' AS label, 'packet.pdf' AS filename "
            "FROM agendas WHERE uploaded_packet_key <> '' ORDER BY id DESC",
        ),
        (
            "agenda_minutes",
            "Agendas",
            "SELECT id, uploaded_minutes_key AS object_key, title || ' — Minutes' AS label, 'minutes.pdf' AS filename "
            "FROM agendas WHERE uploaded_minutes_key <> '' ORDER BY id DESC",
        ),
        (
            "notice",
            "City Notices",
            "SELECT id, attachment_key AS object_key, title AS label, COALESCE(NULLIF(attachment_filename, ''), 'notice.pdf') AS filename "
            "FROM city_notices WHERE attachment_key <> '' "
            "AND LOWER(attachment_key) ~ '[.](pdf|docx?|xlsx?|pptx?)$' ORDER BY id DESC",
        ),
        (
            "codification",
            "City Code",
            "SELECT id, object_key, '§' || section_number || ' — ' || title AS label, "
            "COALESCE(NULLIF(section_number, ''), 'code') || '.pdf' AS filename "
            "FROM code_sections WHERE object_key <> '' ORDER BY id DESC",
        ),
        (
            "record",
            "Records",
            "SELECT id, object_key, COALESCE(NULLIF(title, ''), filename) AS label, filename "
            "FROM repository_files WHERE object_key <> '' AND LOWER(filename) ~ '[.](pdf|docx?|xlsx?|pptx?)$' "
            "ORDER BY id DESC",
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
        for r in rows:
            sid, key, label, fname = r["id"], r["object_key"], r["label"], r["filename"]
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


def read_bounded_storage_pdf(bucket: str, object_key: str) -> bytes:

    obj = storage.get_object_or_404(bucket, object_key, detail="Stored PDF not found")
    try:
        raw = obj.read(_MAX_PDF_BYTES + 1)
    finally:
        obj.close()
        if hasattr(obj, "release_conn"):
            obj.release_conn()
    if len(raw) > _MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="Stored PDF exceeds 50 MB limit")
    return raw


def is_key_in_current_tenant(object_key: str) -> bool:
    clean_key = (object_key or "").lstrip("/")
    if not clean_key:
        return False
    slug = get_current_tenant_slug() or "default"
    if slug == "default" and clean_key.startswith("tenants/"):
        return False
    return not (slug != "default" and not clean_key.startswith(f"tenants/{slug}/"))


def resolve_single_target(conn: Conn, source_type: str, source_id: int) -> dict[str, Any]:
    queries = {
        "agenda_document": (
            "SELECT d.object_key, COALESCE(NULLIF(d.title, ''), NULLIF(d.filename, ''), 'Agenda Document') AS default_title, i.agenda_id "
            "FROM agenda_documents d LEFT JOIN agenda_items i ON i.id = d.agenda_item_id WHERE d.id = %s",
            "agenda_documents",
        ),
        "agenda_packet": (
            "SELECT uploaded_packet_key AS object_key, title || ' — Packet' AS default_title, id AS agenda_id "
            "FROM agendas WHERE id = %s",
            None,
        ),
        "agenda_minutes": (
            "SELECT uploaded_minutes_key AS object_key, title || ' — Minutes' AS default_title, id AS agenda_id "
            "FROM agendas WHERE id = %s",
            None,
        ),
        "notice": (
            "SELECT attachment_key AS object_key, title AS default_title, NULL AS agenda_id FROM city_notices WHERE id = %s",
            None,
        ),
        "codification": (
            "SELECT object_key, '§' || section_number || ' — ' || title AS default_title, NULL AS agenda_id "
            "FROM code_sections WHERE id = %s",
            None,
        ),
        "record": (
            "SELECT object_key, COALESCE(NULLIF(title, ''), filename) AS default_title, NULL AS agenda_id "
            "FROM repository_files WHERE id = %s",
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
    if not row or not row["object_key"] or not is_key_in_current_tenant(row["object_key"]):
        raise HTTPException(status_code=404, detail="Stored PDF record not found")
    return {
        "object_key": row["object_key"].lstrip("/"),
        "default_title": row["default_title"],
        "size_table": spec[1],
        "agenda_id": row["agenda_id"],
    }


def _remaining(report: dict[str, Any]) -> list[str]:
    """What the automatic checks still find. The tool only sets metadata and adds OCR text."""
    return [f"{c['label']}: {c['detail']}" for c in report.get("checks", []) if c["status"] != "pass"]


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
            return {
                "filename": f"{base_name}_updated.pdf",
                "is_tagged": bool(after.get("is_tagged")),
                "remediation_scope": "metadata_ocr_only",
                "remaining_problems": _remaining(after),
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


_OLD_OFFICE_EXTENSIONS = (".doc", ".xls", ".ppt")
_OFFICE_EXTENSIONS = (".docx", ".xlsx", ".pptx")


class _AuditContext(NamedTuple):
    """What the database says about the documents one audit request will scan."""

    targets: list[dict[str, Any]]
    total_available: int
    triage_map: dict[tuple[str, int], tuple[str, str]]
    companion_map: dict[tuple[str, int], tuple[str, str, str | None]]
    review_map: dict[tuple[str, int], tuple[str, str, str]]
    original_keys: set[tuple[str, int]]
    finalized_keys: set[tuple[str, int]]
    open_requests: int
    warnings: list


def _target_matches_triage(
    target: dict[str, Any],
    triage: str,
    triage_map: dict[tuple[str, int], tuple[str, str]],
    companion_map: dict[tuple[str, int], tuple[str, str, str | None]],
) -> bool:
    k = (str(target["source_type"]), int(target["source_id"]))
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


def _finalized_target_keys(conn: Conn, targets: list[dict[str, Any]]) -> set[tuple[str, int]]:

    finalized_keys: set[tuple[str, int]] = set()
    for t in targets:
        st = str(t["source_type"])
        sid = int(t["source_id"])
        if st in ("agenda_packet", "agenda_minutes"):
            if is_council_finalized(conn, sid):
                finalized_keys.add((st, sid))
        elif st == "agenda_document":
            ag_row = conn.execute(
                "SELECT i.agenda_id FROM agenda_documents d "
                "JOIN agenda_items i ON i.id = d.agenda_item_id WHERE d.id = %s",
                (sid,),
            ).fetchone()
            if ag_row and ag_row["agenda_id"] is not None and is_council_finalized(conn, int(ag_row["agenda_id"])):
                finalized_keys.add((st, sid))
    return finalized_keys


def _load_audit_context(conn: Conn, *, module: str, status: str, triage: str, limit: int, offset: int) -> _AuditContext:
    triage_map: dict[tuple[str, int], tuple[str, str]] = {}
    companion_map: dict[tuple[str, int], tuple[str, str, str | None]] = {}
    all_targets = _collect_audit_targets(conn, module_filter=module, limit=None)
    for r in conn.execute("SELECT source_type, source_id, triage_status, exempt_reason FROM pdf_triage_status").fetchall():
        triage_map[(str(r["source_type"]), int(r["source_id"]))] = (str(r["triage_status"]), str(r["exempt_reason"] or ""))
    for r in conn.execute("SELECT source_type, source_id, status, reviewed_by, reviewed_at FROM accessible_html_companions").fetchall():
        companion_map[(str(r["source_type"]), int(r["source_id"]))] = (str(r["status"]), str(r["reviewed_by"] or ""), r["reviewed_at"].isoformat() if r["reviewed_at"] else None)
    req_row = conn.execute(
        "SELECT COUNT(*) FROM pdf_remediation_requests WHERE status IN ('open', 'in_progress')"
    ).fetchone()
    open_requests = int(req_row[0]) if req_row else 0
    review_map = {
        (str(r["source_type"]), int(r["source_id"])): (str(r["source_sha256"]), str(r["reviewed_by"]), r["reviewed_at"].isoformat())
        for r in conn.execute(
            "SELECT source_type, source_id, source_sha256, reviewed_by, reviewed_at FROM pdf_human_reviews"
        ).fetchall()
    }

    original_keys = {
        (str(r["source_type"]), int(r["source_id"]))
        for r in conn.execute("SELECT source_type, source_id FROM pdf_original_versions").fetchall()
    }

    warnings = setup_warnings(conn)

    filtered_targets = (
        [t for t in all_targets if _target_matches_triage(t, triage, triage_map, companion_map)]
        if triage != "all" else all_targets
    )
    # offset counts documents scanned, so a status filter can page past the per-request byte limit
    targets = filtered_targets[offset : offset + limit] if status == "all" else filtered_targets[offset:]
    return _AuditContext(
        targets=targets,
        total_available=len(filtered_targets),
        triage_map=triage_map,
        companion_map=companion_map,
        review_map=review_map,
        original_keys=original_keys,
        finalized_keys=_finalized_target_keys(conn, targets),
        open_requests=open_requests,
        warnings=warnings,
    )


def _failed_read_report(filename: str, detail: str) -> dict[str, Any]:
    return {
        "filename": filename,
        "page_count": 0,
        "compliant": False,
        "summary": "Non-Compliant",
        "score": 0,
        "checks": [{"id": "read", "label": "PDF Read", "status": "fail", "detail": detail}],
    }


def _check_audit_target(bucket, target: dict[str, Any]) -> tuple[dict[str, Any], int, str]:
    """Read and check one stored document: its report, the bytes read, and its digest ("" if not checked)."""

    size = 0
    try:
        raw = read_bounded_storage_pdf(bucket, target["object_key"])
        size = len(raw)
        ext = os.path.splitext(target["filename"].lower())[1]
        if ext in _OLD_OFFICE_EXTENSIONS:
            rep = _unchecked_report(target["filename"], f"Old {ext} files cannot be checked. Republish as a web page or a current format.")
        elif ext in _OFFICE_EXTENSIONS:
            rep = check_office_compliance(raw, target["filename"])
        else:
            # Agenda labels are composed by the app, so only record-style titles are compared
            expected = "" if target["source_type"].startswith("agenda") else target["title"]
            rep = pdf_check.check_pdf_compliance(raw, filename=target["filename"], expected_title=expected)
        return rep, size, hashlib.sha256(raw).hexdigest()
    except HTTPException as exc:
        return _failed_read_report(target["filename"], str(exc.detail)), size, ""
    except Exception:
        logger.warning("Failed reading or checking stored PDF %s", target["object_key"], exc_info=True)
        return _failed_read_report(target["filename"], "Could not read or parse PDF"), size, ""


def _audit_item(target: dict[str, Any], rep: dict[str, Any], digest: str, ctx: _AuditContext) -> dict[str, Any]:
    """One row of the audit list: the report plus what is known about the document."""

    key = (str(target["source_type"]), int(target["source_id"]))
    tr_status, tr_reason = ctx.triage_map.get(key, ("active", ""))
    comp_status, comp_by, comp_at = ctx.companion_map.get(key, ("", "", None))
    is_resident_facing = str(target["source_type"]) in _RESIDENT_FACING_TYPES
    score_val = int(rep.get("score") or 0)
    priority_score = (
        (0 if tr_status == "archived_exempt" else 40)
        + (20 if is_resident_facing else 0)
        + (25 if comp_status == "stale" else (15 if comp_status != "approved" and rep.get("summary") != NEEDS_REVIEW else 0))
        + max(0, 100 - score_val)
    )
    return {
        **target,
        **rep,
        "triage_status": tr_status,
        "exempt_reason": tr_reason,
        "archived_label": "Archived reference document" if tr_status == "archived_exempt" else "",
        "companion_status": comp_status or None,
        "companion_reviewed_by": comp_by,
        "companion_reviewed_at": comp_at,
        "is_finalized": key in ctx.finalized_keys,
        "priority_score": priority_score,
        "is_pdf": not target["filename"].lower().endswith(_OFFICE_EXTENSIONS + _OLD_OFFICE_EXTENSIONS),
        "human_review": (
            {"reviewed_by": review[1], "reviewed_at": review[2]}
            if (review := ctx.review_map.get(key)) and review[0] == digest else None
        ),
        "has_original": key in ctx.original_keys,
    }


def _scan_audit_targets(ctx: _AuditContext, status: str, limit: int) -> tuple[list[dict[str, Any]], int, bool]:
    """Check documents until the page is full or a byte or time limit is reached.

    Returns the matching rows, how many documents were scanned, and whether a limit cut the scan short.
    """

    bucket = document_bucket()
    items: list[dict[str, Any]] = []
    bytes_read = 0
    scanned_count = 0
    truncated = False
    status_map = {
        "needs_review": NEEDS_REVIEW,
        "needs_attention": "Needs Attention",
        "non_compliant": "Non-Compliant",
    }
    want_summary = status_map.get(status)
    deadline = time.monotonic() + _MAX_AUDIT_SECONDS
    for t in ctx.targets:
        if bytes_read >= _MAX_AUDIT_TOTAL_BYTES or time.monotonic() > deadline:
            truncated = True
            break
        if len(items) >= limit:
            break
        scanned_count += 1
        rep, size, digest = _check_audit_target(bucket, t)
        bytes_read += size
        if want_summary is not None and rep.get("summary") != want_summary:
            continue
        items.append(_audit_item(t, rep, digest, ctx))
    return items, scanned_count, truncated


def _filter_audit_items(items: list[dict[str, Any]], status: str, triage: str) -> list[dict[str, Any]]:

    wanted_summary = {"needs_review": NEEDS_REVIEW, "needs_attention": "Needs Attention", "non_compliant": "Non-Compliant"}
    if status in wanted_summary:
        items = [it for it in items if it["summary"] == wanted_summary[status]]
    if triage in ("active", "archive_candidate", "archived_exempt"):
        items = [it for it in items if it["triage_status"] == triage]
    elif triage == "companion_approved":
        items = [it for it in items if it["companion_status"] == "approved"]
    elif triage == "stale_companion":
        items = [it for it in items if it["companion_status"] == "stale"]
    return items


def _audit_report(
    items: list[dict[str, Any]],
    ctx: _AuditContext,
    *,
    status: str,
    triage: str,
    offset: int,
    scanned_count: int,
    truncated: bool,
) -> dict[str, Any]:

    # These counts cover everything scanned, before the status and triage filters.
    total = len(items)
    review_cnt = sum(1 for it in items if it["summary"] == NEEDS_REVIEW)
    warn_cnt = sum(1 for it in items if it["summary"] == "Needs Attention")
    fail_cnt = sum(1 for it in items if it["summary"] == "Non-Compliant")
    active_needing_attention = sum(
        1 for it in items
        if it["triage_status"] == "active"
        and it["summary"] != NEEDS_REVIEW
        and it["companion_status"] != "approved"
    )
    companions_approved = sum(1 for it in items if it["companion_status"] == "approved")
    companions_stale = sum(1 for it in items if it["companion_status"] == "stale")
    archived_exempt = sum(1 for it in items if it["triage_status"] == "archived_exempt")
    avg_score = int(round(sum(it["score"] for it in items) / total)) if total else 100

    items = _filter_audit_items(items, status, triage)
    items.sort(key=lambda it: (-int(it.get("priority_score") or 0), it["score"], it["title"]))
    next_offset_val = (offset + scanned_count) if (offset + scanned_count) < ctx.total_available else None
    has_more = next_offset_val is not None
    return {
        "summary": {
            "total": total,
            "scanned": scanned_count,
            "total_available": ctx.total_available,
            "next_offset": next_offset_val,
            "has_more": has_more,
            "needs_review": review_cnt,
            "human_reviewed": sum(1 for it in items if it["human_review"]),
            "needs_attention": warn_cnt,
            "non_compliant": fail_cnt,
            "average_score": avg_score,
            "truncated": truncated,
            "active_needing_attention": active_needing_attention,
            "companions_approved": companions_approved,
            "companions_stale": companions_stale,
            "archived_exempt": archived_exempt,
            "open_requests": ctx.open_requests,
        },
        "items": items,
        "warnings": ctx.warnings,
    }


@router.get("/audit")
def audit_stored_pdfs(
    module: str = Query("all", max_length=64),
    status: str = Query("all", pattern="^(all|non_compliant|needs_attention|needs_review)$"),
    triage: str = Query("all", pattern="^(all|active|archive_candidate|archived_exempt|companion_approved|stale_companion)$"),
    limit: int = Query(50, ge=1, le=50),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("settings.manage")),
):
    """Scan stored PDFs across modules and return WCAG 2.1 AA / PDF/UA compliance scores."""

    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_CHECK_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=503, detail="PDF compliance checker is busy for this organization. Please retry shortly.")
    try:
        if not pdf_check._PDF_CHECK_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=503, detail="PDF compliance checker is busy. Please retry shortly.")
        try:
            with pool.connection() as conn:
                ctx = _load_audit_context(conn, module=module, status=status, triage=triage, limit=limit, offset=offset)
            items, scanned_count, truncated = _scan_audit_targets(ctx, status, limit)
        finally:
            pdf_check._PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)

    return _audit_report(
        items, ctx, status=status, triage=triage, offset=offset, scanned_count=scanned_count, truncated=truncated
    )


def _unchecked_report(filename: str, detail: str) -> dict[str, Any]:
    return {
        "filename": filename,
        "page_count": 0,
        "compliant": False,
        "summary": "Non-Compliant",
        "score": 0,
        "checks": [{"id": "read", "label": "File Format", "status": "fail", "detail": detail}],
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
def remediate_stored_pdf(  # noqa: PLR0915
    body: AuditRemediateIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    """Remediate a stored PDF via staged object key and return before/after scores."""
    require_not_demo_mode("Remediating stored PDFs")

    with pool.connection() as conn:
        target = resolve_single_target(conn, body.source_type, body.source_id)
        if not target["object_key"].lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Only PDF files can be updated here")
        if target.get("agenda_id") is not None:
            require_agenda_not_finalized(
                conn,
                int(target["agenda_id"]),
                conflict_detail="This agenda is finalized, so its stored PDF cannot be modified in place. Use Accessible HTML to publish a web version instead.",
            )

    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_OCR_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF remediation jobs for this organization. Please retry shortly.")
    try:
        if not _PDF_OCR_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Too many concurrent PDF remediation jobs. Please retry shortly.")
        try:
            client = document_storage()
            bucket = document_bucket()
            raw = read_bounded_storage_pdf(bucket, target["object_key"])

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

    with staged_object(  # noqa: SIM117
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
                require_agenda_not_finalized(conn, int(target["agenda_id"]))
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
            # The file as it was received is kept: it may be the record copy
            conn.execute(
                "INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes, created_by) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (body.source_type, body.source_id, old_key, hashlib.sha256(raw).hexdigest(), len(raw), user["username"]),
            )

            mark_companion_stale_if_changed(conn, body.source_type, body.source_id, new_digest)
            scope_note = "metadata/OCR only, tagged" if after.get("is_tagged") else "metadata/OCR only, untagged"
            record_audit(
                user["username"],
                "pdf.remediate",
                body.source_type,
                str(body.source_id),
                f"Remediated {body.source_type} #{body.source_id} ({before['score']}% -> {after['score']}%, {scope_note})",
                conn=conn,
            )

    return {
        "source_type": body.source_type,
        "source_id": body.source_id,
        "object_key": new_key,
        "is_tagged": bool(after.get("is_tagged")),
        "remediation_scope": "metadata_ocr_only",
        "remaining_problems": _remaining(after),
        "original_kept": True,
        "before": before,
        "after": after,
        "actions_taken": actions,
    }


def _staff_pdf_response(object_key: str, filename: str) -> Response:
    data = read_bounded_storage_pdf(document_bucket(), object_key)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("._") or "document.pdf"
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/audit/{source_type}/{source_id}/file")
def stored_pdf_file(
    source_type: str,
    source_id: int,
    _: dict = Depends(require_permission("settings.manage")),
):
    """The stored PDF, for staff to read beside its web version."""
    with pool.connection() as conn:
        target = resolve_single_target(conn, source_type, source_id)
    return _staff_pdf_response(target["object_key"], os.path.basename(target["object_key"]))


@router.get("/audit/{source_type}/{source_id}/original")
def original_pdf_file(
    source_type: str,
    source_id: int,
    _: dict = Depends(require_permission("settings.manage")),
):
    """The file as first received, before any title, language or OCR update."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT object_key FROM pdf_original_versions WHERE source_type = %s AND source_id = %s ORDER BY id LIMIT 1",
            (source_type, source_id),
        ).fetchone()
    if not row or not is_key_in_current_tenant(row["object_key"]):
        raise HTTPException(status_code=404, detail="No earlier version is stored for this document")
    return _staff_pdf_response(row["object_key"].lstrip("/"), f"original_{os.path.basename(row['object_key'])}")


@router.get("/audit/{source_type}/{source_id}/html")
def stored_pdf_accessible_html(
    source_type: str,
    source_id: int,
    _: dict = Depends(require_permission("settings.manage")),
):
    """Return an accessible semantic HTML companion view for a stored PDF."""
    with pool.connection() as conn:
        target = resolve_single_target(conn, source_type, source_id)
    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_OCR_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF conversion jobs for this organization. Please retry shortly.")
    try:
        if not _PDF_OCR_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Too many concurrent PDF conversion jobs. Please retry shortly.")
        try:
            raw = read_bounded_storage_pdf(document_bucket(), target["object_key"])
            return pdf_to_accessible_html(raw, title=target["default_title"])
        finally:
            _PDF_OCR_SEMAPHORE.release()
    finally:
        _TENANT_OCR_LIMITER.release(tenant_slug)
