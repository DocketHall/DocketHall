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
import base64
import csv
import html
import io
import logging
import re
import zipfile
from defusedxml import ElementTree as ET

from openpyxl import load_workbook
from PIL import Image as PILImage
from pypdf import PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib import colors

logger = logging.getLogger(__name__)

PILImage.MAX_IMAGE_PIXELS = 25_000_000
_MAX_IMAGE_DIM = (2000, 2000)

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MAX_XML_MEMBER_BYTES = 10 * 1024 * 1024
_MAX_ZIP_TOTAL_BYTES = 25 * 1024 * 1024
_MAX_ZIP_MEMBERS = 500
_MAX_PPTX_SLIDES = 150
_MAX_SPREADSHEET_SHEETS = 10
_MAX_TABLE_ROWS = 1000
_MAX_CELL_CHARS = 1000


def _read_zip_xml(zf: zipfile.ZipFile, name: str) -> bytes:
    info = zf.getinfo(name)
    if info.file_size > _MAX_XML_MEMBER_BYTES:
        raise ValueError(f"XML member {name} exceeds maximum allowed size")
    with zf.open(info, "r") as fh:
        raw = fh.read(_MAX_XML_MEMBER_BYTES + 1)
    if len(raw) > _MAX_XML_MEMBER_BYTES:
        raise ValueError(f"XML member {name} exceeds maximum allowed size")
    return raw


def _validate_zip_archive_budget(
    data: bytes,
    max_member_bytes: int = _MAX_XML_MEMBER_BYTES,
    max_total_bytes: int = _MAX_ZIP_TOTAL_BYTES,
    max_members: int = _MAX_ZIP_MEMBERS,
) -> None:
    """Verify actual decompressed member and total sizes before handing a ZIP/XLSX to openpyxl."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        infos = zf.infolist()
        if len(infos) > max_members:
            raise ValueError("Archive contains too many entries")
        total = 0
        for info in infos:
            if info.is_dir():
                continue
            if info.file_size > max_member_bytes:
                raise ValueError(f"Archive member {info.filename} exceeds maximum allowed size")
            remaining = min(max_member_bytes, max_total_bytes - total)
            if remaining < 0:
                raise ValueError("Archive decompressed size exceeds maximum allowed budget")
            with zf.open(info, "r") as fh:
                chunk = fh.read(remaining + 1)
            if len(chunk) > max_member_bytes or total + len(chunk) > max_total_bytes:
                raise ValueError(f"Archive member {info.filename} exceeds decompressed size budget")
            total += len(chunk)


def _extract_docx_paragraphs(data: bytes) -> list[str]:
    """Extract plain text paragraphs from a .docx ZIP archive."""
    _validate_zip_archive_budget(data)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        xml_bytes = _read_zip_xml(zf, "word/document.xml")
    root = ET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for p in root.iter(f"{_W_NS}p"):
        texts = [t.text for t in p.iter(f"{_W_NS}t") if t.text]
        line = "".join(texts).strip()
        if line:
            paragraphs.append(line)
    return paragraphs


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _esc_multiline(text: str) -> str:
    return "<br/>".join(_esc(line) for line in text.splitlines())


def _format_time(val: str | None) -> str:
    s = (val or "").strip()
    if len(s) == 5 and s[2] == ":" and s[:2].isdigit() and s[3:].isdigit():
        hh, mm = int(s[:2]), int(s[3:])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            ampm = "AM" if hh < 12 else "PM"
            h12 = hh % 12 or 12
            return f"{h12}:{mm:02d} {ampm}"
    return s


def apply_pdf_accessibility_metadata(writer: PdfWriter, title: str, lang: str = "en-US") -> None:
    """Attach PDF /Title, /DisplayDocTitle, and /Lang metadata for WCAG 2.4.2 & 3.1.1."""
    clean_title = (title or "DocketHall Document").strip()
    writer.add_metadata({"/Title": clean_title})
    writer._root_object.update({
        NameObject("/Lang"): TextStringObject(lang),
        NameObject("/ViewerPreferences"): DictionaryObject({
            NameObject("/DisplayDocTitle"): BooleanObject(True),
        }),
    })


def _html_to_pdf_bytes(
    body_html: str,
    title: str = "DocketHall Document",
    include_page_numbers: bool = True,
    watermark_draft: bool = False,
    lang: str = "en-US",
) -> bytes:
    """Render semantic HTML to a Tagged PDF/UA-1 document using WeasyPrint."""
    clean_title = _esc((title or "DocketHall Document").strip())
    page_footer = (
        '@bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 9pt; color: #475569; }'
        if include_page_numbers else ""
    )
    watermark_html = '<div class="draft-watermark">DRAFT — UNAPPROVED MINUTES</div>' if watermark_draft else ""
    full_html = f"""<!DOCTYPE html>
<html lang="{_esc(lang)}">
<head>
  <meta charset="utf-8" />
  <title>{clean_title}</title>
  <style>
    @page {{
      size: letter;
      margin: 0.75in;
      {page_footer}
    }}
    body {{
      font-family: "Liberation Sans", "DejaVu Sans", Arial, sans-serif;
      font-size: 10.5pt;
      line-height: 1.45;
      color: #1f2933;
      margin: 0;
    }}
    h1 {{ font-size: 18pt; line-height: 1.25; margin: 0 0 6pt; color: #0f172a; }}
    h2 {{ font-size: 12.5pt; line-height: 1.3; margin: 14pt 0 4pt; color: #1e3a8a; border-bottom: 1px solid #cbd5e1; padding-bottom: 2pt; }}
    h3 {{ font-size: 11pt; line-height: 1.3; margin: 9pt 0 3pt; color: #0f172a; }}
    p {{ margin: 0 0 6pt; }}
    ul {{ margin: 4pt 0 8pt 16pt; padding: 0; }}
    li {{ margin-bottom: 2pt; }}
    .kicker {{ font-size: 10.5pt; font-weight: bold; color: #1e293b; margin-bottom: 4pt; }}
    .meta {{ font-size: 9.5pt; color: #475569; margin-bottom: 10pt; }}
    .notes {{ font-size: 9.5pt; color: #334155; margin-bottom: 10pt; }}
    .item-block {{ margin-bottom: 10pt; }}
    .item-meta {{ margin-left: 12pt; font-size: 9.5pt; color: #334155; }}
    .doc-list {{ margin-left: 20pt; font-size: 9pt; color: #475569; }}
    .badge-rev {{ color: #b45309; font-weight: bold; }}
    .badge-add {{ color: #1d4ed8; font-weight: bold; }}
    .logo {{ max-width: 2.2in; max-height: 1.1in; margin-bottom: 6pt; }}
    .draft-watermark {{
      position: fixed;
      top: 42%;
      left: 8%;
      width: 84%;
      text-align: center;
      font-size: 26pt;
      font-weight: bold;
      color: rgba(185, 28, 28, 0.22);
      transform: rotate(-32deg);
      z-index: -1;
    }}
  </style>
</head>
<body>
  {watermark_html}
  {body_html}
</body>
</html>"""
    from weasyprint import HTML
    return HTML(string=full_html, url_fetcher=_restricted_weasyprint_url_fetcher).write_pdf(pdf_variant="pdf/ua-1")


def _restricted_weasyprint_url_fetcher(url: str, *args, **kwargs):
    """Allow only inline data:image/ URIs during WeasyPrint PDF rendering; block file:// and network fetches."""
    clean = str(url or "").strip()
    if clean.lower().startswith("data:image/"):
        from weasyprint import URLFetcher
        return URLFetcher(allowed_protocols=("data",)).fetch(clean, *args, **kwargs)
    raise ValueError(f"Blocked external or file URL in PDF rendering: {clean[:80]}")


_restricted_weasyprint_url_fetcher._fail_on_errors = False


def _image_bytes_to_png_b64(raw: bytes, max_dim: tuple[int, int] = _MAX_IMAGE_DIM) -> str:
    """Decode image bytes, downsample to print-safe dimensions, and return base64-encoded PNG."""
    with PILImage.open(io.BytesIO(raw)) as im:
        im.thumbnail(max_dim)
        buf = io.BytesIO()
        im.convert("RGBA").save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")


def _logo_html(logo_bytes: bytes | None) -> str:
    if not logo_bytes:
        return ""
    try:
        b64 = _image_bytes_to_png_b64(logo_bytes)
        return f'<img class="logo" src="data:image/png;base64,{b64}" alt="City Logo" />'
    except Exception:
        return ""


def _agenda_header_html(agenda: dict, prefs: dict, logo_bytes: bytes | None) -> str:
    parts = [_logo_html(logo_bytes)]
    header_parts = [p for p in [prefs.get("city_name"), agenda.get("body")] if p]
    if header_parts:
        parts.append(f'<div class="kicker">{_esc(" — ".join(header_parts))}</div>')
    parts.append(f'<h1>{_esc(agenda["title"])}</h1>')
    meta_parts = []
    if agenda.get("meeting_date"):
        meta_parts.append(f"<strong>Date:</strong> {_esc(agenda['meeting_date'])}")
    mtime = _format_time(agenda.get("meeting_time") or prefs.get("meeting_time"))
    if mtime:
        meta_parts.append(f"<strong>Time:</strong> {_esc(mtime)}")
    if prefs.get("meeting_location"):
        meta_parts.append(f"<strong>Location:</strong> {_esc(prefs['meeting_location'])}")
    if agenda.get("finalized_at"):
        meta_parts.append(f"<strong>Finalized:</strong> {_esc(agenda['finalized_at'][:10])}")
    parts.append(f'<p class="meta">{" &nbsp;|&nbsp; ".join(meta_parts) if meta_parts else "Agenda Packet"}</p>')
    if prefs.get("other_notes"):
        parts.append(f'<p class="notes">{_esc_multiline(prefs["other_notes"])}</p>')
    return "\n".join(p for p in parts if p)


def _render_flowables(flowables: list, title: str = "DocketHall Document") -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        title=title,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    doc.build(flowables)
    return buf.getvalue()


def _render_item_cover(agenda: dict, item: dict, prefs: dict) -> bytes:
    prefix_parts = [p for p in [prefs.get("city_name"), agenda.get("body")] if p]
    if item.get("section"):
        prefix_parts.append(item["section"])
    prefix = " — ".join(_esc(p) for p in prefix_parts)
    kicker = f"{prefix} — AGENDA ITEM {item['position']}" if prefix else f"AGENDA ITEM {item['position']}"
    rev_tag = ""
    if item.get("revision_status") == "revised":
        rev_tag = ' <span class="badge-rev">[REVISED]</span>'
    elif item.get("revision_status") == "addendum":
        rev_tag = ' <span class="badge-add">[ADDENDUM]</span>'
    parts = [
        f'<p class="kicker" style="margin-top: 0.6in;">{kicker}</p>',
        f'<h1>{_esc(item["title"])}{rev_tag}</h1>',
    ]
    if item.get("description"):
        parts.append(f'<p>{_esc_multiline(item["description"])}</p>')
    for lbl, key in (
        ("Presenter", "presenter"),
        ("Recommended Motion", "recommended_motion"),
        ("Fiscal Impact", "fiscal_impact"),
    ):
        if item.get(key):
            parts.append(f'<p><strong>{_esc(lbl)}:</strong> {_esc_multiline(item[key])}</p>')
    docs = item.get("documents", [])
    if docs:
        parts.append("<h2>Supporting Documents</h2><ul>")
        for d in docs:
            parts.append(f'<li>{item["position"]}.{d["position"]} {_esc(d["title"])} [{_esc(d["doc_type"])}]</li>')
        parts.append("</ul>")
    else:
        parts.append("<p>No supporting documents attached.</p>")
    return _html_to_pdf_bytes("\n".join(parts), title=f"Item {item['position']}: {item['title']}", include_page_numbers=False)


def _render_docx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {_esc(doc["title"])}</h1>',
        f'<p class="meta">Source file: {_esc(doc["filename"])}</p>',
    ]
    try:
        paras = _extract_docx_paragraphs(data)
    except Exception:
        logger.warning("Unable to read DOCX contents for agenda PDF", exc_info=True)
        paras = ["[Unable to read DOCX contents]"]
    if not paras:
        parts.append("<p>(Empty document)</p>")
    else:
        for p in paras:
            parts.append(f"<p>{_esc(p)}</p>")
    return _html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def _render_text_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    text = data.decode("utf-8", errors="replace")
    blocks = [b.strip() for b in text.split("\n\n") if b.strip()]
    parts = [f'<h1>{item["position"]}.{doc["position"]} {_esc(doc["title"])}</h1>']
    if not blocks:
        parts.append("<p>(Empty text attachment)</p>")
    else:
        for block in blocks:
            parts.append(f"<p>{_esc_multiline(block)}</p>")
    return _html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def _render_table_rows(flow: list, rows: list[list[str]], empty_msg: str, *, truncated: bool = False) -> None:
    styles = getSampleStyleSheet()
    cell_s = ParagraphStyle("TblCell", parent=styles["Normal"], fontSize=8.5, leading=10.5)
    hdr_s = ParagraphStyle("TblHdr", parent=styles["Normal"], fontSize=8.5, leading=10.5, fontName="Helvetica-Bold")
    trimmed = [r for r in rows if any(str(c or "").strip() for c in r)]
    if not trimmed:
        flow.append(Paragraph(empty_msg, styles["Normal"]))
        return
    if len(trimmed) > _MAX_TABLE_ROWS:
        trimmed = trimmed[:_MAX_TABLE_ROWS]
        truncated = True
    max_cols = max(len(r) for r in trimmed)
    max_cols = min(max_cols, 10)  # keep columns readable on letter width
    col_w = (7.0 * inch) / max(1, max_cols)
    tbl_data = []
    for r_idx, row in enumerate(trimmed):
        st = hdr_s if r_idx == 0 else cell_s
        padded = list(row[:max_cols]) + [""] * max(0, max_cols - len(row))
        tbl_data.append([
            Paragraph(_esc(str(c if c is not None else "")[:_MAX_CELL_CHARS]), st)
            for c in padded
        ])
    tbl = Table(tbl_data, colWidths=[col_w] * max_cols, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    flow.append(tbl)
    if truncated:
        flow.append(Spacer(1, 6))
        flow.append(Paragraph(f"(Table truncated to first {_MAX_TABLE_ROWS} rows)", styles["Normal"]))


def _render_xlsx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    styles = getSampleStyleSheet()
    hdr = ParagraphStyle("XlsHdr", parent=styles["Heading2"], fontSize=14, leading=18, spaceAfter=4)
    meta = ParagraphStyle("XlsMeta", parent=styles["Normal"], fontSize=9, textColor=colors.grey, spaceAfter=10)
    sh_s = ParagraphStyle("XlsSheet", parent=styles["Heading3"], fontSize=11, spaceBefore=10, spaceAfter=6)
    flow = [
        Paragraph(f"{item['position']}.{doc['position']} {_esc(doc['title'])}", hdr),
        Paragraph(f"Spreadsheet: {_esc(doc['filename'])}", meta),
    ]
    try:
        _validate_zip_archive_budget(data)
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        try:
            sheet_names = list(wb.sheetnames)
            sheets_truncated = len(sheet_names) > _MAX_SPREADSHEET_SHEETS
            for sheet_name in sheet_names[:_MAX_SPREADSHEET_SHEETS]:
                flow.append(Paragraph(_esc(sheet_name), sh_s))
                ws = wb[sheet_name]
                rows = []
                rows_truncated = False
                for r in ws.iter_rows(values_only=True):
                    if any(str(c or "").strip() for c in r):
                        if len(rows) >= _MAX_TABLE_ROWS:
                            rows_truncated = True
                            break
                        rows.append(list(r))
                _render_table_rows(flow, rows, "(Empty sheet)", truncated=rows_truncated)
            if sheets_truncated:
                flow.append(Spacer(1, 6))
                flow.append(Paragraph(f"(Workbook truncated to first {_MAX_SPREADSHEET_SHEETS} sheets)", styles["Normal"]))
        finally:
            wb.close()
    except Exception:
        logger.warning("Unable to read XLSX attachment for agenda PDF", exc_info=True)
        flow.append(Paragraph("[Unable to read XLSX attachment]", styles["Normal"]))
    return _render_flowables(flow)


def _render_csv_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    styles = getSampleStyleSheet()
    hdr = ParagraphStyle("CsvHdr", parent=styles["Heading2"], fontSize=14, leading=18, spaceAfter=4)
    meta = ParagraphStyle("CsvMeta", parent=styles["Normal"], fontSize=9, textColor=colors.grey, spaceAfter=10)
    flow = [
        Paragraph(f"{item['position']}.{doc['position']} {_esc(doc['title'])}", hdr),
        Paragraph(f"CSV file: {_esc(doc['filename'])}", meta),
    ]
    text = data.decode("utf-8", errors="replace")
    rows = []
    rows_truncated = False
    for r in csv.reader(io.StringIO(text)):
        if any(str(c or "").strip() for c in r):
            if len(rows) >= _MAX_TABLE_ROWS:
                rows_truncated = True
                break
            rows.append(r)
    _render_table_rows(flow, rows, "(Empty CSV)", truncated=rows_truncated)
    return _render_flowables(flow)


def _render_pptx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    _A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    styles = getSampleStyleSheet()
    hdr = ParagraphStyle("PptHdr", parent=styles["Heading2"], fontSize=14, leading=18, spaceAfter=4)
    meta = ParagraphStyle("PptMeta", parent=styles["Normal"], fontSize=9, textColor=colors.grey, spaceAfter=12)
    sl_h = ParagraphStyle("PptSlide", parent=styles["Heading3"], fontSize=11.5, spaceBefore=10, spaceAfter=4)
    p_s = ParagraphStyle("PptPara", parent=styles["Normal"], fontSize=10, leading=14, leftIndent=12, spaceAfter=4)
    flow = [
        Paragraph(f"{item['position']}.{doc['position']} {_esc(doc['title'])}", hdr),
        Paragraph(f"Presentation: {_esc(doc['filename'])}", meta),
    ]
    try:
        _validate_zip_archive_budget(data)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            slides = sorted(
                (n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)),
                key=lambda s: int(re.search(r"(\d+)\.xml$", s).group(1)),
            )
            slides_truncated = len(slides) > _MAX_PPTX_SLIDES
            slides = slides[:_MAX_PPTX_SLIDES]
            if not slides:
                flow.append(Paragraph("(No slides found)", styles["Normal"]))
            for idx, name in enumerate(slides, start=1):
                flow.append(Paragraph(f"Slide {idx}", sl_h))
                root = ET.fromstring(_read_zip_xml(zf, name))
                lines = []
                for p in root.iter(f"{_A_NS}p"):
                    txt = "".join(t.text for t in p.iter(f"{_A_NS}t") if t.text).strip()
                    if txt:
                        lines.append(txt)
                if not lines:
                    flow.append(Paragraph("(No text on slide)", p_s))
                else:
                    for ln in lines:
                        flow.append(Paragraph(_esc(ln), p_s))
            if slides_truncated:
                flow.append(Spacer(1, 6))
                flow.append(Paragraph(f"(Presentation truncated to first {_MAX_PPTX_SLIDES} slides)", styles["Normal"]))
    except Exception:
        logger.warning("Unable to read PPTX attachment for agenda PDF", exc_info=True)
        flow.append(Paragraph("[Unable to read PPTX attachment]", styles["Normal"]))
    return _render_flowables(flow)


def _render_image_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    styles = getSampleStyleSheet()
    hdr = ParagraphStyle("ImgHdr", parent=styles["Heading2"], fontSize=14, leading=18, spaceAfter=4)
    meta = ParagraphStyle("ImgMeta", parent=styles["Normal"], fontSize=9, textColor=colors.grey, spaceAfter=12)
    flow = [
        Paragraph(f"{item['position']}.{doc['position']} {_esc(doc['title'])}", hdr),
        Paragraph(f"Image: {_esc(doc['filename'])}", meta),
    ]
    try:
        with PILImage.open(io.BytesIO(data)) as im:
            im.thumbnail(_MAX_IMAGE_DIM)
            w_px, h_px = im.size
            buf = io.BytesIO()
            im.convert("RGBA").save(buf, format="PNG")
            buf.seek(0)
        max_w, max_h = 6.8 * inch, 8.2 * inch
        scale = min(max_w / max(1, w_px), max_h / max(1, h_px))
        flow.append(Image(buf, width=w_px * scale, height=h_px * scale))
    except Exception:
        logger.warning("Unable to embed image attachment for agenda PDF", exc_info=True)
        flow.append(Paragraph("[Unable to embed image attachment]", styles["Normal"]))
    return _render_flowables(flow)


def _render_note_pdf(heading: str, message: str) -> bytes:
    styles = getSampleStyleSheet()
    return _render_flowables([
        Paragraph(_esc(heading), styles["Heading2"]),
        Spacer(1, 8),
        Paragraph(_esc(message), styles["Normal"]),
    ])


