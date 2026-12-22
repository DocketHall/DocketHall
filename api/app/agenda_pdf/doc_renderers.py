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
from collections.abc import Iterable, Iterator
import csv
import html
import io
from itertools import islice
import logging
import re
import zipfile
from defusedxml import ElementTree as ET

from openpyxl import load_workbook
from PIL import Image as PILImage
from pypdf import PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject

from ..pdf_ua import normalize_pdf_text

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
_MAX_TABLE_COLS = 10  # keeps columns readable on letter width
_MAX_SCANNED_ROWS = 5000  # blank rows count too
_MAX_TEXT_CHARS = 300_000
_MAX_TEXT_LINES = 10_000
_MAX_XML_NODES = 2_000_000
_SHORTENED_NOTE = "(Shortened here. Open the original attachment to read all of it.)"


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
    return _limit_text(_xml_paragraphs(ET.fromstring(xml_bytes), _W_NS))


def _xml_paragraphs(root, ns: str) -> Iterator[str]:
    """Text of each paragraph. Nested paragraphs are read again inside their parent, so the work is counted."""
    visited = 0
    for p in root.iter(f"{ns}p"):
        texts = []
        for node in p.iter():
            visited += 1
            if visited > _MAX_XML_NODES:
                raise ValueError("Document structure is too complex")
            if node.tag == f"{ns}t" and node.text:
                texts.append(node.text)
        line = "".join(texts).strip()
        if line:
            yield line


def _limit_text(blocks: Iterable[str]) -> list[str]:
    """Keep blocks of text up to the length and line limits, and say so when some of it is left out."""
    kept: list[str] = []
    chars = lines = 0
    for block in blocks:
        room = _MAX_TEXT_CHARS - chars
        block_lines = block.splitlines()
        if len(block) > room or lines + len(block_lines) > _MAX_TEXT_LINES:
            part = "\n".join(block[:room].splitlines()[:_MAX_TEXT_LINES - lines]).strip()
            if part:
                kept.append(part)
            kept.append(_SHORTENED_NOTE)
            break
        kept.append(block)
        chars += len(block)
        lines += max(1, len(block_lines))
    return kept


def _text_blocks(data: bytes) -> list[str]:
    """Paragraphs of a plain-text attachment, separated by blank lines."""
    text = data.decode("utf-8", errors="replace")
    return _limit_text(b.strip() for b in text.split("\n\n") if b.strip())


def _row_cells(row: Iterable) -> list[str]:
    return [str(c if c is not None else "")[:_MAX_CELL_CHARS] for c in islice(row, _MAX_TABLE_COLS)]


def _collect_table_rows(rows: Iterable[Iterable]) -> tuple[list[list[str]], bool]:
    """Rows with content, reading a limited number of them. The flag tells whether reading stopped early."""
    kept: list[list[str]] = []
    for scanned, row in enumerate(rows):
        if scanned >= _MAX_SCANNED_ROWS:
            return kept, True
        cells = _row_cells(row)
        if any(c.strip() for c in cells):
            if len(kept) >= _MAX_TABLE_ROWS:
                return kept, True
            kept.append(cells)
    return kept, False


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
    full_html = normalize_pdf_text(full_html)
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
    blocks = _text_blocks(data)
    parts = [f'<h1>{item["position"]}.{doc["position"]} {_esc(doc["title"])}</h1>']
    if not blocks:
        parts.append("<p>(Empty text attachment)</p>")
    else:
        for block in blocks:
            parts.append(f"<p>{_esc_multiline(block)}</p>")
    return _html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def _render_table_html(rows: list[list[str]], empty_msg: str, *, truncated: bool = False) -> str:
    trimmed = [r for r in rows if any(str(c or "").strip() for c in r)]
    if not trimmed:
        return f"<p>{_esc(empty_msg)}</p>"
    if len(trimmed) > _MAX_TABLE_ROWS:
        trimmed = trimmed[:_MAX_TABLE_ROWS]
        truncated = True
    trimmed = [_row_cells(r) for r in trimmed]
    max_cols = max(len(r) for r in trimmed)
    header = trimmed[0] + [""] * (max_cols - len(trimmed[0]))
    thead = "".join(f'<th scope="col">{_esc(c)}</th>' for c in header)
    body_rows = []
    for row in trimmed[1:]:
        padded = row + [""] * (max_cols - len(row))
        cells = "".join(f'<td>{_esc(c)}</td>' for c in padded)
        body_rows.append(f"<tr>{cells}</tr>")
    tbl = (
        '<table style="border-collapse:collapse;width:100%;margin:6pt 0;font-size:8pt;">'
        f"<thead><tr>{thead}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table>"
    )
    if truncated:
        tbl += f"<p>(Table truncated to first {len(trimmed)} rows)</p>"
    return tbl


def _render_xlsx_body_html(data: bytes, *, heading_tag: str = "h2") -> str:
    tag = heading_tag if heading_tag in ("h2", "h3", "h4") else "h2"
    parts: list[str] = []
    try:
        _validate_zip_archive_budget(data)
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        try:
            sheet_names = list(wb.sheetnames)
            sheets_truncated = len(sheet_names) > _MAX_SPREADSHEET_SHEETS
            for sheet_name in sheet_names[:_MAX_SPREADSHEET_SHEETS]:
                parts.append(f"<{tag}>{_esc(sheet_name)}</{tag}>")
                ws = wb[sheet_name]
                # Without these limits openpyxl fills in every missing row and column of a sparse sheet
                rows, rows_truncated = _collect_table_rows(
                    ws.iter_rows(max_row=_MAX_SCANNED_ROWS + 1, max_col=_MAX_TABLE_COLS, values_only=True)
                )
                parts.append(_render_table_html(rows, "(Empty sheet)", truncated=rows_truncated))
            if sheets_truncated:
                parts.append(f"<p>(Workbook truncated to first {_MAX_SPREADSHEET_SHEETS} sheets)</p>")
        finally:
            wb.close()
    except Exception:
        logger.warning("Unable to read XLSX attachment for agenda PDF", exc_info=True)
        parts.append("<p>[Unable to read XLSX attachment]</p>")
    return "\n".join(parts)


def _render_xlsx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {_esc(doc["title"])}</h1>',
        f'<p class="meta">Spreadsheet: {_esc(doc["filename"])}</p>',
        _render_xlsx_body_html(data, heading_tag="h2"),
    ]
    return _html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def _render_csv_body_html(data: bytes) -> str:
    text = data.decode("utf-8", errors="replace")
    rows, rows_truncated = _collect_table_rows(csv.reader(io.StringIO(text)))
    return _render_table_html(rows, "(Empty CSV)", truncated=rows_truncated)


def _render_csv_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {_esc(doc["title"])}</h1>',
        f'<p class="meta">CSV file: {_esc(doc["filename"])}</p>',
        _render_csv_body_html(data),
    ]
    return _html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def _render_pptx_body_html(data: bytes, *, heading_tag: str = "h2") -> str:
    _A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    tag = heading_tag if heading_tag in ("h2", "h3", "h4") else "h2"
    parts: list[str] = []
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
                parts.append("<p>(No slides found)</p>")
            for idx, name in enumerate(slides, start=1):
                parts.append(f"<{tag}>Slide {idx}</{tag}>")
                root = ET.fromstring(_read_zip_xml(zf, name))
                lines = _limit_text(_xml_paragraphs(root, _A_NS))
                if not lines:
                    parts.append("<p>(No text on slide)</p>")
                else:
                    parts.append("<ul>" + "".join(f"<li>{_esc(ln)}</li>" for ln in lines) + "</ul>")
            if slides_truncated:
                parts.append(f"<p>(Presentation truncated to first {_MAX_PPTX_SLIDES} slides)</p>")
    except Exception:
        logger.warning("Unable to read PPTX attachment for agenda PDF", exc_info=True)
        parts.append("<p>[Unable to read PPTX attachment]</p>")
    return "\n".join(parts)


def _render_pptx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {_esc(doc["title"])}</h1>',
        f'<p class="meta">Presentation: {_esc(doc["filename"])}</p>',
        _render_pptx_body_html(data, heading_tag="h2"),
    ]
    return _html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def _render_image_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {_esc(doc["title"])}</h1>',
        f'<p class="meta">Image: {_esc(doc["filename"])}</p>',
    ]
    try:
        b64 = _image_bytes_to_png_b64(data)
        alt = _esc(doc["title"] or doc["filename"] or "Attached image")
        parts.append(f'<p><img src="data:image/png;base64,{b64}" alt="{alt}" style="max-width:6.8in;max-height:8.2in;" /></p>')
    except Exception:
        logger.warning("Unable to embed image attachment for agenda PDF", exc_info=True)
        parts.append("<p>[Unable to embed image attachment]</p>")
    return _html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def _render_note_pdf(heading: str, message: str) -> bytes:
    body = f"<h1>{_esc(heading)}</h1><p>{_esc(message)}</p>"
    return _html_to_pdf_bytes(body, title=heading, include_page_numbers=False)


