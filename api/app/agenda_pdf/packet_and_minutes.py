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

"""Generate a combined PDF agenda packet (Table of Contents + items + supporting docs)."""
import csv
import io
import itertools
import logging
import os
import re
from typing import Callable

from PIL import Image as PILImage
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Link
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import Flowable, Image, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors

logger = logging.getLogger(__name__)
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MAX_PACKET_PAGES = 1500
_MAX_CSV_CELL_CHARS = 1000



from .doc_renderers import (
    _agenda_header_html,
    _esc,
    _esc_multiline,
    _extract_docx_paragraphs,
    _format_time,
    _html_to_pdf_bytes,
    _image_bytes_to_png_b64,
    _render_csv_pdf,
    _render_docx_pdf,
    _render_image_pdf,
    _render_item_cover,
    _render_note_pdf,
    _render_pptx_pdf,
    _render_text_pdf,
    _render_xlsx_pdf,
    apply_pdf_accessibility_metadata,
)

class _TocLinkFlowable(Flowable):
    """Wrap a single-row TOC Table and record its exact PDF page + rect for pypdf links."""

    def __init__(self, tbl: Table, target_page_0idx: int, records: list):
        super().__init__()
        self.tbl = tbl
        self.target_page_0idx = target_page_0idx
        self.records = records

    def wrap(self, availWidth, availHeight):
        self.width, self.height = self.tbl.wrap(availWidth, availHeight)
        return self.width, self.height

    def draw(self):
        self.tbl.drawOn(self.canv, 0, 0)
        m = getattr(self.canv, "_currentMatrix", (1, 0, 0, 1, 0, 0))
        tx, ty = float(m[4]), float(m[5])
        page_0idx = int(getattr(self.canv, "_pageNumber", 1)) - 1
        self.records.append((
            page_0idx,
            (tx, ty, tx + float(self.width), ty + float(self.height)),
            self.target_page_0idx,
        ))


def _rev_badge_markup(revision_status: str | None) -> str:
    if revision_status == "revised":
        return ' <font color="#b45309"><b>[REVISED]</b></font>'
    if revision_status == "addendum":
        return ' <font color="#1d4ed8"><b>[ADDENDUM]</b></font>'
    return ""


def _append_agenda_header(flow: list, agenda: dict, prefs: dict, logo_bytes: bytes | None, styles) -> None:
    city_s = ParagraphStyle("TocCity", parent=styles["Normal"], fontSize=12, fontName="Helvetica-Bold", textColor=colors.HexColor("#1e293b"), spaceAfter=4)
    h1 = ParagraphStyle("TocH1", parent=styles["Heading1"], fontSize=20, leading=24, spaceAfter=6)
    meta = ParagraphStyle("TocMeta", parent=styles["Normal"], fontSize=10.5, leading=14, textColor=colors.HexColor("#475569"), spaceAfter=4)
    notes_s = ParagraphStyle("TocNotes", parent=styles["Normal"], fontSize=10, leading=13.5, textColor=colors.HexColor("#334155"), spaceBefore=6, spaceAfter=12)

    if logo_bytes:
        try:
            with PILImage.open(io.BytesIO(logo_bytes)) as im:
                w_px, h_px = im.size
            max_w, max_h = 2.2 * inch, 1.1 * inch
            scale = min(max_w / max(1, w_px), max_h / max(1, h_px))
            logo_img = Image(io.BytesIO(logo_bytes), width=w_px * scale, height=h_px * scale)
            logo_img.hAlign = "LEFT"
            flow.append(logo_img)
            flow.append(Spacer(1, 8))
        except Exception:
            pass
    header_parts = [p for p in [prefs.get("city_name"), agenda.get("body")] if p]
    if header_parts:
        flow.append(Paragraph(_esc(" — ".join(header_parts)), city_s))
    flow.append(Paragraph(_esc(agenda["title"]), h1))

    meta_parts = []
    if agenda.get("meeting_date"):
        meta_parts.append(f"<b>Date:</b> {_esc(agenda['meeting_date'])}")
    mtime = _format_time(agenda.get("meeting_time") or prefs.get("meeting_time"))
    if mtime:
        meta_parts.append(f"<b>Time:</b> {_esc(mtime)}")
    if prefs.get("meeting_location"):
        meta_parts.append(f"<b>Location:</b> {_esc(prefs['meeting_location'])}")
    if agenda.get("finalized_at"):
        meta_parts.append(f"<b>Finalized:</b> {_esc(agenda['finalized_at'][:10])}")
    if meta_parts:
        flow.append(Paragraph(" &nbsp;|&nbsp; ".join(meta_parts), meta))
    else:
        flow.append(Paragraph("Agenda Packet", meta))

    if prefs.get("other_notes"):
        flow.append(Paragraph(_esc_multiline(prefs["other_notes"]), notes_s))


def _group_by_section(records: list[dict], *, key: str = "section") -> list[tuple[str, list[dict]]]:
    """Group items/entries by section name while preserving first-seen section order."""
    grouped: dict[str, list[dict]] = {}
    for rec in records:
        sec = (rec.get(key) or "").strip()
        grouped.setdefault(sec, []).append(rec)
    return list(grouped.items())


def _render_toc(
    agenda: dict,
    toc_entries: list[dict],
    prefs: dict,
    logo_bytes: bytes | None = None,
    link_records: list | None = None,
) -> bytes:
    styles = getSampleStyleSheet()
    h2 = ParagraphStyle("TocH2", parent=styles["Heading2"], fontSize=14, leading=18, spaceBefore=10, spaceAfter=10)
    sec_p = ParagraphStyle("TocSec", parent=styles["Normal"], fontSize=10, leading=13, fontName="Helvetica-Bold", textColor=colors.HexColor("#1e3a8a"), spaceBefore=10, spaceAfter=3)
    item_p = ParagraphStyle("TocItem", parent=styles["Normal"], fontSize=10.5, leading=13.5, fontName="Helvetica-Bold")
    doc_p = ParagraphStyle("TocDoc", parent=styles["Normal"], fontSize=9.5, leading=12.5, leftIndent=16, textColor=colors.HexColor("#334155"))
    pg_p = ParagraphStyle("TocPg", parent=styles["Normal"], fontSize=10, alignment=2)
    disc_h = ParagraphStyle("TocDiscH", parent=styles["Heading3"], fontSize=11, leading=14, textColor=colors.HexColor("#334155"), spaceBefore=18, spaceAfter=4)
    disc_p = ParagraphStyle("TocDiscP", parent=styles["Normal"], fontSize=9.5, leading=13, textColor=colors.HexColor("#475569"))

    flow = []
    _append_agenda_header(flow, agenda, prefs, logo_bytes, styles)
    flow.append(Paragraph("Table of Contents", h2))

    if not toc_entries:
        flow.append(Paragraph("No agenda items.", styles["Normal"]))
    else:
        # Group each item with its child doc entries, then group by section
        item_blocks: list[dict] = []
        for entry in toc_entries:
            if entry["kind"] == "item":
                item_blocks.append({"section": (entry.get("section") or "").strip(), "entries": [entry]})
            elif item_blocks:
                item_blocks[-1]["entries"].append(entry)
            else:
                item_blocks.append({"section": "", "entries": [entry]})

        for sec, blocks in _group_by_section(item_blocks):
            if sec:
                flow.append(Paragraph(_esc(sec.upper()), sec_p))
            for blk in blocks:
                for entry in blk["entries"]:
                    style = item_p if entry["kind"] == "item" else doc_p
                    badge = _rev_badge_markup(entry.get("revision_status")) if entry["kind"] == "item" else ""
                    pg_label = f"p. {entry['page']}" if entry.get("page") else "—"
                    row_tbl = Table(
                        [[Paragraph(_esc(entry["label"]) + badge, style), Paragraph(pg_label, pg_p)]],
                        colWidths=[6.15 * inch, 0.85 * inch],
                    )
                    row_tbl.setStyle(TableStyle([
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 2),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
                    ]))
                    if link_records is not None and (entry.get("page") or 0) >= 1:
                        flow.append(_TocLinkFlowable(row_tbl, entry["page"] - 1, link_records))
                    else:
                        flow.append(row_tbl)

    if prefs.get("footer_disclosures"):
        flow.append(Paragraph("Additional Notes &amp; Disclosures", disc_h))
        flow.append(Paragraph(_esc_multiline(prefs["footer_disclosures"]), disc_p))

    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate

    toc_buf = io.BytesIO()
    toc_doc = SimpleDocTemplate(
        toc_buf,
        pagesize=letter,
        title="Table of Contents",
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    toc_doc.build(flow)
    return toc_buf.getvalue()


def _render_agenda_summary(
    agenda: dict,
    prefs: dict,
    logo_bytes: bytes | None = None,
    include_page_numbers: bool = True,
) -> bytes:
    """Render an Agenda-Only Summary PDF as Tagged PDF/UA via WeasyPrint."""
    parts = [_agenda_header_html(agenda, prefs, logo_bytes)]
    items = agenda.get("items", [])
    if not items:
        parts.append("<p>No agenda items.</p>")
    else:
        for sec, sec_items in _group_by_section(items):
            if sec:
                parts.append(f'<h2>{_esc(sec)}</h2>')
            for item in sec_items:
                rev_html = ""
                if item.get("revision_status") == "revised":
                    rev_html = ' <span class="badge-rev">[REVISED]</span>'
                elif item.get("revision_status") == "addendum":
                    rev_html = ' <span class="badge-add">[ADDENDUM]</span>'
                parts.append('<div class="item-block">')
                parts.append(f'<h3>{item["position"]}. {_esc(item["title"])}{rev_html}</h3>')
                if item.get("description"):
                    parts.append(f'<p class="item-meta">{_esc_multiline(item["description"])}</p>')
                for lbl, key in (
                    ("Presenter", "presenter"),
                    ("Recommended Motion", "recommended_motion"),
                    ("Fiscal Impact", "fiscal_impact"),
                ):
                    if item.get(key):
                        parts.append(f'<p class="item-meta"><strong>{lbl}:</strong> {_esc_multiline(item[key])}</p>')
                docs = item.get("documents", [])
                if docs:
                    parts.append('<ul class="doc-list">')
                    for d in docs:
                        parts.append(f'<li>{item["position"]}.{d["position"]} {_esc(d["title"])} [{_esc(d["doc_type"])}]</li>')
                    parts.append("</ul>")
                parts.append("</div>")

    if prefs.get("footer_disclosures"):
        parts.append("<h2>Additional Notes &amp; Disclosures</h2>")
        parts.append(f'<p class="notes">{_esc_multiline(prefs["footer_disclosures"])}</p>')

    sum_title = f"{agenda.get('title') or 'Meeting Agenda'} — Summary"
    return _html_to_pdf_bytes("\n".join(parts), title=sum_title, include_page_numbers=include_page_numbers)


def _stamp_page_number(page, page_num: int, total_pages: int) -> None:
    """Overlay 'Page X of Y' onto the bottom-right corner of a PDF page."""
    w = float(page.mediabox.width)
    h = float(page.mediabox.height)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawRightString(w - 36, 20, f"Page {page_num} of {total_pages}")
    c.save()
    overlay = PdfReader(io.BytesIO(buf.getvalue())).pages[0]
    page.merge_page(overlay)


def _stamp_draft_watermark(page) -> None:
    """Overlay a diagonal semi-transparent red 'DRAFT' watermark onto a PDF page."""
    w = float(page.mediabox.width)
    h = float(page.mediabox.height)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.saveState()
    c.translate(w / 2.0, h / 2.0)
    c.rotate(42)
    c.setFont("Helvetica-Bold", 78)
    c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.18)
    c.drawCentredString(0, -24, "DRAFT")
    c.restoreState()
    c.save()
    overlay = PdfReader(io.BytesIO(buf.getvalue())).pages[0]
    page.merge_page(overlay)


def render_single_document_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    """Render any supported supporting document as a standalone PDF."""
    dtype = doc["doc_type"]
    if dtype == "PDF":
        return data
    if dtype == "TEXT":
        return _render_text_pdf(item, doc, data)
    if dtype == "XLSX":
        return _render_xlsx_pdf(item, doc, data)
    if dtype == "CSV":
        return _render_csv_pdf(item, doc, data)
    if dtype == "PPTX":
        return _render_pptx_pdf(item, doc, data)
    if dtype in ("PNG", "JPG"):
        return _render_image_pdf(item, doc, data)
    return _render_docx_pdf(item, doc, data)


def _render_full_html_packet(
    agenda: dict,
    prefs: dict,
    logo_bytes: bytes | None,
    fetch_doc_bytes: Callable[[str], bytes],
    include_item_cover_sheets: bool = True,
    include_page_numbers: bool = True,
) -> bytes:
    """Render an entire Agenda Packet (TOC + item covers + non-PDF attachments) as a single Tagged PDF/UA."""
    parts = [_agenda_header_html(agenda, prefs, logo_bytes)]
    items = agenda.get("items", [])

    parts.append("<h2>Table of Contents</h2>")
    if not items:
        parts.append("<p>No agenda items.</p>")
    else:
        for sec, sec_items in _group_by_section(items):
            if sec:
                parts.append(f'<h3 style="margin-top:12px;margin-bottom:4px;color:#1e3a8a;text-transform:uppercase;font-size:10.5pt;">{_esc(sec)}</h3>')
            parts.append("<ul>")
            for item in sec_items:
                parts.append(
                    f'<li><a href="#item-{item["position"]}">{item["position"]}. {_esc(item["title"])}</a>'
                )
                docs = item.get("documents", [])
                if docs:
                    parts.append("<ul>")
                    for d in docs:
                        parts.append(
                            f'<li><a href="#doc-{item["position"]}-{d["position"]}">'
                            f'{item["position"]}.{d["position"]} {_esc(d["title"])} [{_esc(d["doc_type"])}]</a></li>'
                        )
                    parts.append("</ul>")
                parts.append("</li>")
            parts.append("</ul>")

    if prefs.get("footer_disclosures"):
        parts.append("<h2>Additional Notes &amp; Disclosures</h2>")
        parts.append(f'<p class="notes">{_esc_multiline(prefs["footer_disclosures"])}</p>')

    for item in items:
        docs = item.get("documents", [])
        if include_item_cover_sheets:
            prefix_parts = [p for p in [prefs.get("city_name"), agenda.get("body")] if p]
            if item.get("section"):
                prefix_parts.append(item["section"])
            prefix = " — ".join(_esc(p) for p in prefix_parts)
            kicker = f"{prefix} — AGENDA ITEM {item['position']}" if prefix else f"AGENDA ITEM {item['position']}"
            parts.append(f'<section id="item-{item["position"]}" style="page-break-before: always;">')
            parts.append(f'<p class="kicker">{kicker}</p>')
            parts.append(f'<h2>{item["position"]}. {_esc(item["title"])}</h2>')
            if item.get("description"):
                parts.append(f'<p>{_esc_multiline(item["description"])}</p>')
            for lbl, key in (
                ("Presenter", "presenter"),
                ("Recommended Motion", "recommended_motion"),
                ("Fiscal Impact", "fiscal_impact"),
            ):
                if item.get(key):
                    parts.append(f'<p><strong>{lbl}:</strong> {_esc_multiline(item[key])}</p>')
            parts.append("</section>")

        for doc in docs:
            parts.append(f'<section id="doc-{item["position"]}-{doc["position"]}" style="page-break-before: always;">')
            parts.append(f'<h3>{item["position"]}.{doc["position"]} {_esc(doc["title"])}</h3>')
            try:
                raw = fetch_doc_bytes(doc["object_key"])
                dtype = doc["doc_type"]
                if dtype == "TEXT":
                    txt = raw.decode("utf-8", errors="replace")
                    for blk in [b.strip() for b in txt.split("\n\n") if b.strip()] or ["(Empty text attachment)"]:
                        parts.append(f"<p>{_esc_multiline(blk)}</p>")
                elif dtype in ("PNG", "JPG"):
                    b64 = _image_bytes_to_png_b64(raw)
                    parts.append(
                        f'<p><img src="data:image/png;base64,{b64}" alt="{_esc(doc["title"] or doc["filename"])}" '
                        'style="max-width: 100%; max-height: 8in;" /></p>'
                    )
                elif dtype == "CSV":
                    txt = raw.decode("utf-8", errors="replace")
                    rows = list(itertools.islice(csv.reader(io.StringIO(txt)), 200))
                    if rows:
                        parts.append('<table style="width: 100%; border-collapse: collapse; font-size: 8.5pt;">')
                        for r_idx, row in enumerate(rows):
                            tag = "th" if r_idx == 0 else "td"
                            cells = "".join(f'<{tag} style="border: 1px solid #cbd5e1; padding: 3pt 4pt; text-align: left;">{_esc(str(c)[:_MAX_CSV_CELL_CHARS])}</{tag}>' for c in row[:10])
                            parts.append(f"<tr>{cells}</tr>")
                        parts.append("</table>")
                else:
                    paras = _extract_docx_paragraphs(raw) if dtype == "DOCX" else []
                    if paras:
                        for p in paras:
                            parts.append(f"<p>{_esc(p)}</p>")
                    else:
                        parts.append(f'<p class="meta">Attachment: {_esc(doc["filename"])} ({_esc(dtype)})</p>')
            except Exception:
                logger.warning("Failed to embed attachment %s (%s) into HTML packet", doc.get("filename"), doc.get("doc_type"), exc_info=True)
                parts.append(f'<p class="meta">Could not embed {_esc(doc["doc_type"])} ({_esc(doc["filename"])})</p>')
            parts.append("</section>")

    pkt_title = f"{agenda.get('title') or 'Meeting Agenda'} — Packet"
    return _html_to_pdf_bytes("\n".join(parts), title=pkt_title, include_page_numbers=include_page_numbers)


def build_agenda_packet_pdf(
    agenda: dict,
    fetch_doc_bytes: Callable[[str], bytes],
    include_item_cover_sheets: bool = True,
    include_page_numbers: bool = True,
    preferences: dict | None = None,
    summary_only: bool = False,
) -> bytes:
    """Build a single PDF containing the Table of Contents and all items + docs in order."""
    prefs = preferences or {}
    logo_bytes: bytes | None = None
    if prefs.get("city_logo_key"):
        try:
            logo_bytes = fetch_doc_bytes(prefs["city_logo_key"])
        except Exception:
            logo_bytes = None

    if summary_only:
        return _render_agenda_summary(
            agenda,
            prefs,
            logo_bytes,
            include_page_numbers=include_page_numbers,
        )

    has_external_pdf = any(
        d.get("doc_type") in ("PDF", "XLSX", "PPTX")
        for item in agenda.get("items", [])
        for d in item.get("documents", [])
    )
    if not has_external_pdf:
        return _render_full_html_packet(
            agenda,
            prefs,
            logo_bytes,
            fetch_doc_bytes,
            include_item_cover_sheets=include_item_cover_sheets,
            include_page_numbers=include_page_numbers,
        )

    # 1. Build each item's pages and record relative page offsets.
    body_writer = PdfWriter()
    rel_entries: list[dict] = []  # {kind, label, rel_page, is_doc, section, revision_status}
    packet_truncated = False

    def _append_pages(pages) -> bool:
        nonlocal packet_truncated
        for page in pages:
            if len(body_writer.pages) >= _MAX_PACKET_PAGES:
                packet_truncated = True
                return False
            body_writer.add_page(page)
        return True

    merged_untagged_docs: list[str] = []
    for item in agenda.get("items", []):
        if packet_truncated:
            break
        docs = item.get("documents", [])
        rel_item_page = len(body_writer.pages) if (include_item_cover_sheets or docs) else None
        rel_entries.append({
            "kind": "item",
            "label": f"{item['position']}. {item['title']}",
            "rel_page": rel_item_page,
            "is_doc": False,
            "section": item.get("section", ""),
            "revision_status": item.get("revision_status", ""),
        })

        if include_item_cover_sheets:
            cover_reader = PdfReader(io.BytesIO(_render_item_cover(agenda, item, prefs)))
            if not _append_pages(cover_reader.pages):
                break

        for doc in docs:
            if packet_truncated:
                break
            rel_doc_page = len(body_writer.pages)
            rel_entries.append({
                "kind": "doc",
                "label": f"{item['position']}.{doc['position']} {doc['title']} [{doc['doc_type']}]",
                "rel_page": rel_doc_page,
                "is_doc": True,
            })

            try:
                raw = fetch_doc_bytes(doc["object_key"])
                if doc["doc_type"] == "PDF":
                    r = PdfReader(io.BytesIO(raw))
                    if len(r.pages) == 0:
                        raise ValueError("PDF has 0 pages")
                    raw_root = r.trailer.get("/Root")
                    root_obj = raw_root.get_object() if hasattr(raw_root, "get_object") else (raw_root or {})
                    mi = root_obj.get("/MarkInfo") if isinstance(root_obj, dict) else None
                    mi_obj = mi.get_object() if hasattr(mi, "get_object") else (mi or {})
                    if not (isinstance(mi_obj, dict) and mi_obj.get("/Marked") and "/StructTreeRoot" in root_obj):
                        merged_untagged_docs.append(str(doc.get("filename") or doc.get("title") or "attachment.pdf"))
                    _append_pages(r.pages)
                elif doc["doc_type"] == "TEXT":
                    sub_pdf = _render_text_pdf(item, doc, raw)
                    _append_pages(PdfReader(io.BytesIO(sub_pdf)).pages)
                elif doc["doc_type"] == "XLSX":
                    sub_pdf = _render_xlsx_pdf(item, doc, raw)
                    _append_pages(PdfReader(io.BytesIO(sub_pdf)).pages)
                elif doc["doc_type"] == "CSV":
                    sub_pdf = _render_csv_pdf(item, doc, raw)
                    _append_pages(PdfReader(io.BytesIO(sub_pdf)).pages)
                elif doc["doc_type"] == "PPTX":
                    sub_pdf = _render_pptx_pdf(item, doc, raw)
                    _append_pages(PdfReader(io.BytesIO(sub_pdf)).pages)
                elif doc["doc_type"] in ("PNG", "JPG"):
                    sub_pdf = _render_image_pdf(item, doc, raw)
                    _append_pages(PdfReader(io.BytesIO(sub_pdf)).pages)
                else:
                    docx_pdf = _render_docx_pdf(item, doc, raw)
                    _append_pages(PdfReader(io.BytesIO(docx_pdf)).pages)
            except Exception:
                logger.warning(
                    "Failed to embed attachment %s (%s) into agenda packet PDF",
                    doc.get("filename"),
                    doc.get("doc_type"),
                    exc_info=True,
                )
                err_r = PdfReader(io.BytesIO(_render_note_pdf(
                    f"{item['position']}.{doc['position']} {doc['title']}",
                    f"Could not embed {doc['doc_type']} ({doc['filename']})",
                )))
                _append_pages(err_r.pages)

    if merged_untagged_docs:
        logger.info(
            "Agenda packet %s merges %d untagged PDF attachment(s); combined packet is not fully PDF/UA tagged: %s",
            agenda.get("id"),
            len(merged_untagged_docs),
            ", ".join(merged_untagged_docs[:5]),
        )
    if packet_truncated:
        trunc_r = PdfReader(io.BytesIO(_render_note_pdf(
            "Packet Truncated",
            f"This agenda packet reached the maximum limit of {_MAX_PACKET_PAGES} pages. "
            "Additional attachments can be downloaded individually from the agenda page.",
        )))
        for page in trunc_r.pages:
            body_writer.add_page(page)

    # 2. Measure TOC page count, then render TOC with exact 1-based page numbers and clickable links.
    dummy_toc = [
        {
            "kind": e["kind"],
            "label": e["label"],
            "page": 999,
            "section": e.get("section", ""),
            "revision_status": e.get("revision_status", ""),
        }
        for e in rel_entries
    ]
    toc_page_count = len(PdfReader(io.BytesIO(_render_toc(agenda, dummy_toc, prefs, logo_bytes))).pages)

    final_toc_entries = [
        {
            "kind": e["kind"],
            "label": e["label"],
            "page": (toc_page_count + e["rel_page"] + 1) if e["rel_page"] is not None else None,
            "section": e.get("section", ""),
            "revision_status": e.get("revision_status", ""),
        }
        for e in rel_entries
    ]
    link_records: list = []
    toc_bytes = _render_toc(agenda, final_toc_entries, prefs, logo_bytes, link_records)
    toc_reader = PdfReader(io.BytesIO(toc_bytes))
    actual_toc_pages = len(toc_reader.pages)
    if actual_toc_pages != toc_page_count:
        final_toc_entries = [
            {
                "kind": e["kind"],
                "label": e["label"],
                "page": (actual_toc_pages + e["rel_page"] + 1) if e["rel_page"] is not None else None,
                "section": e.get("section", ""),
                "revision_status": e.get("revision_status", ""),
            }
            for e in rel_entries
        ]
        link_records = []
        toc_reader = PdfReader(io.BytesIO(_render_toc(agenda, final_toc_entries, prefs, logo_bytes, link_records)))

    # 3. Combine TOC + body pages, stamp page numbers if enabled, add bookmarks and TOC links.
    final_writer = PdfWriter()
    for page in toc_reader.pages:
        final_writer.add_page(page)
    for page in body_writer.pages:
        final_writer.add_page(page)

    if include_page_numbers:
        total_pages = len(final_writer.pages)
        for idx, page in enumerate(final_writer.pages, start=1):
            _stamp_page_number(page, idx, total_pages)

    for src_pg, rect, dst_pg in link_records:
        if 0 <= src_pg < len(final_writer.pages) and 0 <= dst_pg < len(final_writer.pages):
            final_writer.add_annotation(
                page_number=src_pg,
                annotation=Link(rect=rect, target_page_index=dst_pg),
            )

    parent_bookmark = None
    for e in rel_entries:
        page_idx = (len(toc_reader.pages) + e["rel_page"]) if e["rel_page"] is not None else 0
        if not e["is_doc"]:
            parent_bookmark = final_writer.add_outline_item(e["label"], page_idx)
        else:
            final_writer.add_outline_item(e["label"], page_idx, parent=parent_bookmark)

    apply_pdf_accessibility_metadata(final_writer, f"{agenda.get('title') or 'Meeting Agenda'} — Packet")
    out = io.BytesIO()
    final_writer.write(out)
    return out.getvalue()


def _resolve_minutes_base_url() -> str:
    """Resolve the public base URL for minutes verification QR codes, respecting multi-tenant hosts."""
    app_base = (os.environ.get("APP_BASE_URL") or "").strip().rstrip("/")
    try:
        from ..tenancy import get_current_tenant_slug, is_multi_tenant
        if not is_multi_tenant():
            return app_base
        slug = (get_current_tenant_slug() or "default").strip().lower()
        if slug == "default":
            return app_base
        scheme = "http" if app_base.lower().startswith("http://") else "https"
        try:
            from ..db import raw_connection
            with raw_connection() as conn:
                row = conn.execute(
                    "SELECT custom_domain FROM public.platform_tenants WHERE slug = %s AND status = 'active'",
                    (slug,),
                ).fetchone()
            if row and (row[0] or "").strip():
                return f"{scheme}://{row[0].strip().lower()}"
        except Exception:
            logger.debug("Could not query tenant custom_domain for minutes QR URL", exc_info=True)
        base_domain = os.environ.get("TENANT_BASE_DOMAIN", "").strip().lower().lstrip(".")
        if base_domain:
            return f"{scheme}://{slug.replace('_', '-')}.{base_domain}"
        return ""
    except Exception:
        return app_base


def build_minutes_pdf(
    agenda: dict,
    fetch_doc_bytes: Callable[[str], bytes],
    include_page_numbers: bool = True,
    preferences: dict | None = None,
    watermark_draft: bool = False,
) -> bytes:
    """Build a formatted Meeting Minutes Tagged PDF/UA via WeasyPrint."""
    prefs = preferences or {}
    logo_bytes: bytes | None = None
    if prefs.get("city_logo_key"):
        try:
            logo_bytes = fetch_doc_bytes(prefs["city_logo_key"])
        except Exception:
            logo_bytes = None

    kicker_text = "DRAFT MEETING MINUTES (PENDING APPROVAL)" if watermark_draft else "MEETING MINUTES (APPROVED)"
    parts = [
        f'<p class="kicker" style="color: #1d4ed8;">{_esc(kicker_text)}</p>',
        _agenda_header_html(agenda, prefs, logo_bytes),
    ]

    if agenda.get("minutes_attendance"):
        parts.append("<h2>Attendance &amp; Roll Call</h2>")
        parts.append(f'<p>{_esc_multiline(agenda["minutes_attendance"])}</p>')
    if agenda.get("minutes_notes"):
        parts.append("<h2>General Meeting Notes</h2>")
        parts.append(f'<p>{_esc_multiline(agenda["minutes_notes"])}</p>')

    items = agenda.get("items", [])
    if not items:
        parts.append("<p>No agenda items recorded.</p>")
    else:
        last_sec = None
        for item in items:
            sec = (item.get("section") or "").strip()
            if sec and sec != last_sec:
                parts.append(f'<h2>{_esc(sec)}</h2>')
            last_sec = sec
            parts.append('<div class="item-block">')
            parts.append(f'<h3>{item["position"]}. {_esc(item["title"])}</h3>')

            action_parts = []
            if item.get("minutes_action"):
                action_parts.append(f"<strong>Action:</strong> {_esc(item['minutes_action'])}")
            if item.get("minutes_motion_by"):
                m_str = _esc(item["minutes_motion_by"])
                if item.get("minutes_second_by"):
                    m_str += f" (Second: {_esc(item['minutes_second_by'])})"
                action_parts.append(f"<strong>Motion:</strong> {m_str}")
            elif item.get("minutes_second_by"):
                action_parts.append(f"<strong>Second:</strong> {_esc(item['minutes_second_by'])}")
            if item.get("minutes_vote"):
                action_parts.append(f"<strong>Vote:</strong> {_esc(item['minutes_vote'])}")
            if action_parts:
                parts.append(f'<p class="item-meta">{" &nbsp;|&nbsp; ".join(action_parts)}</p>')
            if item.get("minutes_notes"):
                parts.append(f'<p class="item-meta">{_esc_multiline(item["minutes_notes"])}</p>')
            elif not action_parts:
                parts.append('<p class="item-meta"><em>No action or notes recorded.</em></p>')
            parts.append("</div>")

    if not watermark_draft:
        import base64
        from reportlab.graphics import renderSVG
        from reportlab.graphics.barcode import qr as _rl_qr
        from reportlab.graphics.shapes import Drawing

        aid = agenda.get("id")
        base_url = _resolve_minutes_base_url()
        verify_url = f"{base_url}/agendas/{aid}" if (base_url and aid) else (f"/agendas/{aid}" if aid else "")
        city_label = _esc(prefs.get("city_title") or "Municipality")
        qr_img_html = ""
        if verify_url:
            try:
                d = Drawing(72, 72)
                w = _rl_qr.QrCodeWidget(verify_url)
                b = w.getBounds()
                bw = max(1.0, b[2] - b[0])
                bh = max(1.0, b[3] - b[1])
                d = Drawing(72, 72, transform=[72.0 / bw, 0, 0, 72.0 / bh, 0, 0])
                d.add(w)
                svg_bytes = renderSVG.drawToString(d).encode("utf-8")
                b64 = base64.b64encode(svg_bytes).decode("ascii")
                qr_img_html = f'<img src="data:image/svg+xml;base64,{b64}" alt="Verification QR" style="width:72px;height:72px;" />'
            except Exception:
                qr_img_html = ""
        verify_line = f'<p class="item-meta">Verify online: {_esc(verify_url)}</p>' if verify_url else ""
        parts.append(
            '<div style="margin-top: 24px; padding: 12px 14px; border: 1px solid #cbd5e1; border-radius: 6px; background: #f8fafc; display: flex; justify-content: space-between; align-items: center; gap: 16px;">'
            '<div>'
            '<p style="margin: 0 0 4px;"><strong>Official Clerk Attestation</strong></p>'
            f'<p class="item-meta">Approved public minutes for {city_label} (Meeting ID #{_esc(str(aid or ""))}).</p>'
            '<p class="item-meta" style="margin-top: 8px;">Attested by Municipal Clerk: ________________________________</p>'
            f'{verify_line}'
            '</div>'
            f'{qr_img_html}'
            '</div>'
        )

    min_title = f"{agenda.get('title') or 'Meeting'} — Minutes"
    return _html_to_pdf_bytes(
        "\n".join(parts),
        title=min_title,
        include_page_numbers=include_page_numbers,
        watermark_draft=watermark_draft,
    )


def render_legislative_document_pdf(
    *,
    city_name: str,
    doc_kind: str,
    doc_number: str,
    title: str,
    body: str,
    meeting_date: str = "",
    effective_date: str = "",
    signatory_primary: str = "Mayor",
    signatory_secondary: str = "City Clerk",
) -> bytes:
    """Render a formal municipal Resolution, Ordinance, Proclamation, or Memo as a Tagged PDF."""
    kind_labels = {
        "resolution": "RESOLUTION",
        "ordinance": "ORDINANCE",
        "proclamation": "PROCLAMATION",
        "memo": "MEMORANDUM",
    }
    kind_label = kind_labels.get((doc_kind or "").lower(), "DOCUMENT")
    city_esc = _esc((city_name or "Municipality").strip())
    num_esc = _esc(doc_number.strip())
    title_esc = _esc(title.strip())

    meta_bits = []
    if meeting_date.strip():
        meta_bits.append(f"Meeting Date: {_esc(meeting_date.strip())}")
    if effective_date.strip():
        meta_bits.append(f"Effective Date: {_esc(effective_date.strip())}")
    meta_html = (
        f'<p style="color:#475569;font-size:9.5pt;margin:4pt 0 14pt;">{" &nbsp;|&nbsp; ".join(meta_bits)}</p>'
        if meta_bits
        else ""
    )

    heading_line = f"{kind_label} NO. {num_esc}" if num_esc else kind_label
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]

    def _fmt_para(raw_p: str) -> str:
        s = raw_p.strip()
        centered = False
        if s.lower().startswith("[center]"):
            centered = True
            s = s[8:]
            if s.lower().endswith("[/center]"):
                s = s[:-9]
            s = s.strip()
        escaped = _esc_multiline(s)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        align = "center" if centered else "justify"
        return f'<p style="margin:0 0 10pt;text-align:{align};">{escaped}</p>'

    body_html = "\n".join(_fmt_para(p) for p in paragraphs)

    sig_html = ""
    if (doc_kind or "").lower() != "memo":
        sig_html = (
            '<div style="margin-top:28pt;display:flex;justify-content:space-between;gap:24pt;page-break-inside:avoid;">'
            '<div style="flex:1;">'
            '<div style="border-bottom:1px solid #334155;height:24pt;"></div>'
            f'<p style="margin:4pt 0 0;font-size:9.5pt;"><strong>{_esc(signatory_primary or "Mayor")}</strong></p>'
            '</div>'
            '<div style="flex:1;">'
            '<div style="border-bottom:1px solid #334155;height:24pt;"></div>'
            f'<p style="margin:4pt 0 0;font-size:9.5pt;"><strong>Attest: {_esc(signatory_secondary or "City Clerk")}</strong></p>'
            '</div>'
            '</div>'
        )

    hdr_align = "left" if (doc_kind or "").lower() == "memo" else "center"
    if meta_bits and hdr_align == "center":
        meta_html = f'<p style="color:#475569;font-size:9.5pt;margin:4pt 0 14pt;text-align:center;">{" &nbsp;|&nbsp; ".join(meta_bits)}</p>'
    parts = [
        f'<p style="text-transform:uppercase;letter-spacing:1.2px;font-size:9.5pt;color:#1e3a8a;font-weight:700;margin:0 0 4pt;text-align:{hdr_align};">{city_esc}</p>',
        f'<h1 style="font-size:15pt;margin:0 0 4pt;text-align:{hdr_align};">{_esc(heading_line)}</h1>',
        f'<h2 style="font-size:12pt;border-bottom:1px solid #cbd5e1;padding-bottom:6pt;margin:0 0 8pt;color:#0f172a;text-align:{hdr_align};">{title_esc}</h2>',
        meta_html,
        body_html,
        sig_html,
    ]
    full_title = f"{heading_line} — {title.strip()}" if num_esc else title.strip()
    return _html_to_pdf_bytes("\n".join(parts), title=full_title, include_page_numbers=True)
