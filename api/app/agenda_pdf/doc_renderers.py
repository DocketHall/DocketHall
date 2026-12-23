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
from collections.abc import Iterable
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

from ..pdf.ua import normalize_pdf_text, restricted_weasyprint_url_fetcher
from .office_html import Budget, docx_html, pptx_slide_html

logger = logging.getLogger(__name__)

PILImage.MAX_IMAGE_PIXELS = 25_000_000
_MAX_IMAGE_DIM = (2000, 2000)

_MAX_XML_MEMBER_BYTES = 10 * 1024 * 1024
_MAX_ZIP_TOTAL_BYTES = 25 * 1024 * 1024
_MAX_ZIP_MEMBERS = 500
_MAX_PPTX_SLIDES = 150
_MAX_SPREADSHEET_SHEETS = 10
_MAX_TABLE_ROWS = 1000
_MAX_CELL_CHARS = 1000
_MAX_TABLE_COLS = 60
_MAX_TABLE_CELLS = 10_000  # per table, and per Word or PowerPoint file
_MAX_SCANNED_ROWS = 5000  # blank rows count too
_MAX_TEXT_CHARS = 300_000
_MAX_TEXT_LINES = 10_000
_MAX_XML_NODES = 2_000_000
_MAX_IMAGE_CHARS = 30_000_000  # pictures copied out of one Word or PowerPoint file, as base64
_SHORTENED_NOTE = "(Shortened here. Open the original attachment to read all of it.)"
_LONG_DESCRIPTION_CHARS = 150
_COLS_PER_TABLE = 8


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


def _office_budget() -> Budget:
    return Budget(
        nodes=_MAX_XML_NODES, chars=_MAX_TEXT_CHARS, lines=_MAX_TEXT_LINES, cells=_MAX_TABLE_CELLS,
        image_chars=_MAX_IMAGE_CHARS, note=_SHORTENED_NOTE,
    )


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


def text_blocks(data: bytes) -> list[str]:
    """Paragraphs of a plain-text attachment, separated by blank lines."""
    text = data.decode("utf-8", errors="replace")
    return _limit_text(b.strip() for b in text.split("\n\n") if b.strip())


def _row_cells(row: Iterable) -> list[str]:
    return [str(c if c is not None else "")[:_MAX_CELL_CHARS] for c in islice(row, _MAX_TABLE_COLS)]


def _collect_table_rows(rows: Iterable[Iterable]) -> tuple[list[list[str]], bool]:
    """Rows with content, reading a limited number of them. The flag tells whether reading stopped early."""
    kept: list[list[str]] = []
    width = 0
    for scanned, row in enumerate(rows):
        if scanned >= _MAX_SCANNED_ROWS:
            return kept, True
        cells = _row_cells(row)
        if any(c.strip() for c in cells):
            if len(kept) >= _MAX_TABLE_ROWS:
                return kept, True
            width = max(width, max(i + 1 for i, c in enumerate(cells) if c.strip()))
            if (len(kept) + 1) * width > _MAX_TABLE_CELLS:
                return kept, True
            kept.append(cells)
    return kept, False


def render_docx_body_html(data: bytes, *, heading_tag: str = "h2") -> str:
    """Convert a .docx keeping headings, lists, tables with header rows and image alt text."""
    top = int(heading_tag[1]) if heading_tag in ("h2", "h3", "h4") else 2
    try:
        _validate_zip_archive_budget(data)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return docx_html(zf, _read_zip_xml, _image_bytes_to_png_b64, top_level=top, budget=_office_budget())
    except Exception:
        logger.warning("Unable to read DOCX contents for agenda PDF", exc_info=True)
        return "<p>[Unable to read DOCX contents. Ask the City Clerk for the original file.]</p>"


def escape_html(text: str) -> str:
    return html.escape(text, quote=True)


def esc_multiline(text: str) -> str:
    return "<br/>".join(escape_html(line) for line in text.splitlines())


def _format_time(val: str | None) -> str:
    s = (val or "").strip()
    if len(s) == 5 and s[2] == ":" and s[:2].isdigit() and s[3:].isdigit():
        hh, mm = int(s[:2]), int(s[3:])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            ampm = "AM" if hh < 12 else "PM"
            h12 = hh % 12 or 12
            return f"{h12}:{mm:02d} {ampm}"
    return s


def html_to_pdf_bytes(
    body_html: str,
    title: str = "DocketHall Document",
    include_page_numbers: bool = True,
    watermark_draft: bool = False,
    lang: str = "en-US",
) -> bytes:
    """Render semantic HTML to a Tagged PDF/UA-1 document using WeasyPrint."""
    clean_title = escape_html((title or "DocketHall Document").strip())
    page_footer = (
        '@bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 9pt; color: #475569; }'
        if include_page_numbers else ""
    )
    watermark_html = '<div class="draft-watermark">DRAFT — UNAPPROVED MINUTES</div>' if watermark_draft else ""
    full_html = f"""<!DOCTYPE html>
<html lang="{escape_html(lang)}">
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
    .att-table {{ border-collapse: collapse; width: 100%; margin: 6pt 0; font-size: 8pt; table-layout: auto; }}
    .att-table th, .att-table td {{ border: 0.5pt solid #cbd5e1; padding: 2pt 4pt; text-align: left; vertical-align: top; overflow-wrap: anywhere; }}
    .att-table p {{ margin: 0; }}
    .att-table caption {{ text-align: left; font-weight: bold; }}
    .toc a::after {{ content: " (page " target-counter(attr(href url), page) ")"; }}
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
    # Imported here: slow to load.
    from weasyprint import HTML
    full_html = normalize_pdf_text(full_html)
    return HTML(string=full_html, url_fetcher=restricted_weasyprint_url_fetcher).write_pdf(pdf_variant="pdf/ua-1")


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
        logger.warning("Could not draw the city logo", exc_info=True)
        return ""


def agenda_header_html(agenda: dict, prefs: dict, logo_bytes: bytes | None) -> str:
    parts = [_logo_html(logo_bytes)]
    header_parts = [p for p in [prefs.get("city_name"), agenda.get("body")] if p]
    if header_parts:
        parts.append(f'<div class="kicker">{escape_html(" — ".join(header_parts))}</div>')
    parts.append(f'<h1>{escape_html(agenda["title"])}</h1>')
    meta_parts = []
    if agenda.get("meeting_date"):
        meta_parts.append(f"<strong>Date:</strong> {escape_html(agenda['meeting_date'])}")
    mtime = _format_time(agenda.get("meeting_time") or prefs.get("meeting_time"))
    if mtime:
        meta_parts.append(f"<strong>Time:</strong> {escape_html(mtime)}")
    if prefs.get("meeting_location"):
        meta_parts.append(f"<strong>Location:</strong> {escape_html(prefs['meeting_location'])}")
    if agenda.get("finalized_at"):
        meta_parts.append(f"<strong>Finalized:</strong> {escape_html(agenda.get('finalized_date') or agenda['finalized_at'][:10])}")
    parts.append(f'<p class="meta">{" &nbsp;|&nbsp; ".join(meta_parts) if meta_parts else "Agenda Packet"}</p>')
    if prefs.get("other_notes"):
        parts.append(f'<p class="notes">{esc_multiline(prefs["other_notes"])}</p>')
    return "\n".join(p for p in parts if p)


def render_docx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        f'<p class="meta">Source file: {escape_html(doc["filename"])}</p>',
        render_docx_body_html(data, heading_tag="h2"),
    ]
    return html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def render_text_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    blocks = text_blocks(data)
    parts = [f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>']
    if not blocks:
        parts.append("<p>(Empty text attachment)</p>")
    else:
        for block in blocks:
            parts.append(f"<p>{esc_multiline(block)}</p>")
    return html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def _header_row_index(rows: list[list[str]]) -> int:
    """Skip report titles above a table: the header is the first row with most of its cells filled."""
    counts = [sum(1 for c in r if c.strip()) for r in rows[:20]]
    needed = max(2, -(-max(counts) * 3 // 5))
    return next((i for i, n in enumerate(counts) if n >= needed), 0)


def _render_table_html(
    rows: list[list[str]], empty_msg: str, *, truncated: bool = False, wider: bool = False
) -> str:
    """Render every column that was read; wide tables are split, repeating the first column in each part."""
    trimmed = [r for r in rows if any(str(c or "").strip() for c in r)]
    if not trimmed:
        return f"<p>{escape_html(empty_msg)}</p>"
    if len(trimmed) > _MAX_TABLE_ROWS:
        trimmed = trimmed[:_MAX_TABLE_ROWS]
        truncated = True
    trimmed = [_row_cells(r) for r in trimmed]
    max_cols = max(i + 1 for r in trimmed for i, c in enumerate(r) if c.strip())
    cells = [r[:max_cols] + [""] * max(0, max_cols - len(r)) for r in trimmed]
    start = _header_row_index(cells)
    parts = [f"<p>{escape_html(' '.join(c for c in r if c.strip()))}</p>" for r in cells[:start]]
    header, body = cells[start], cells[start + 1:]

    if max_cols <= _COLS_PER_TABLE:
        groups = [list(range(max_cols))]
    else:
        step = _COLS_PER_TABLE - 1
        groups = [[0, *range(i, min(i + step, max_cols))] for i in range(1, max_cols, step)]
    for columns in groups:
        caption = (
            f"<caption>Columns {columns[1] + 1} to {columns[-1] + 1} of {max_cols}</caption>"
            if len(groups) > 1 else ""
        )
        thead = "".join(f'<th scope="col">{escape_html(header[i])}</th>' for i in columns)
        tbody = "".join("<tr>" + "".join(f"<td>{escape_html(row[i])}</td>" for i in columns) + "</tr>" for row in body)
        parts.append(
            f'<table class="att-table">{caption}<thead><tr>{thead}</tr></thead>'
            + (f"<tbody>{tbody}</tbody>" if tbody else "")
            + "</table>"
        )
    if wider:
        parts.append(
            f"<p><strong>Only the first {_MAX_TABLE_COLS} columns are shown. "
            "Ask the City Clerk for the original file.</strong></p>"
        )
    if truncated:
        parts.append(f"<p>(Table truncated to first {len(trimmed)} rows)</p>")
    return "".join(parts)


def _hidden_rows_and_columns(zf: zipfile.ZipFile, part: str) -> tuple[set[int], set[int]]:
    """Row and column numbers hidden on a worksheet. openpyxl does not give them when it reads row by row."""
    rows: set[int] = set()
    columns: set[int] = set()
    number = 0
    with zf.open(part) as fh:
        for event, el in ET.iterparse(fh, events=("start", "end")):
            name = el.tag.rsplit("}", 1)[-1]
            if event == "end":
                el.clear()
                continue
            if name not in ("row", "col"):
                continue
            hidden = (el.get("hidden") or "").lower() in ("1", "true")
            if name == "col" and hidden:
                columns.update(range(int(el.get("min") or 1), min(int(el.get("max") or 1), _MAX_TABLE_COLS) + 1))
            elif name == "row":
                number = int(el.get("r") or number + 1)
                if number > _MAX_SCANNED_ROWS + 1:
                    break
                if hidden:
                    rows.add(number)
    return rows, columns


def _visible_cells(rows: Iterable[tuple], hidden_rows: set[int], hidden_columns: set[int]) -> Iterable[Iterable]:
    for number, row in enumerate(rows, start=1):
        if number in hidden_rows:
            yield ()
        elif hidden_columns:
            yield [c for i, c in enumerate(row, start=1) if i not in hidden_columns]
        else:
            yield row


def render_xlsx_body_html(data: bytes, *, heading_tag: str = "h2") -> str:
    tag = heading_tag if heading_tag in ("h2", "h3", "h4") else "h2"
    parts: list[str] = []
    try:
        _validate_zip_archive_budget(data)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            graphics = sum(1 for n in zf.namelist() if n.startswith(("xl/media/", "xl/charts/chart")))
        if graphics:
            parts.append(
                f"<p><strong>Not shown here: {graphics} image(s) or chart(s). "
                "Ask the City Clerk for the original file.</strong></p>"
            )
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        try:
            sheet_names = [ws.title for ws in wb.worksheets if ws.sheet_state == "visible"]
            sheets_truncated = len(sheet_names) > _MAX_SPREADSHEET_SHEETS
            for sheet_name in sheet_names[:_MAX_SPREADSHEET_SHEETS]:
                parts.append(f"<{tag}>{escape_html(sheet_name)}</{tag}>")
                ws = wb[sheet_name]
                # Without these limits openpyxl fills in every missing row and column of a sparse sheet
                with zipfile.ZipFile(io.BytesIO(data)) as zf:
                    hidden_rows, hidden_columns = _hidden_rows_and_columns(zf, ws._worksheet_path)
                rows, rows_truncated = _collect_table_rows(_visible_cells(
                    ws.iter_rows(max_row=_MAX_SCANNED_ROWS + 1, max_col=_MAX_TABLE_COLS, values_only=True),
                    hidden_rows, hidden_columns,
                ))
                wider = (ws.max_column or 0) > _MAX_TABLE_COLS
                parts.append(_render_table_html(rows, "(Empty sheet)", truncated=rows_truncated, wider=wider))
            if sheets_truncated:
                parts.append(f"<p>(Workbook truncated to first {_MAX_SPREADSHEET_SHEETS} sheets)</p>")
        finally:
            wb.close()
    except Exception:
        logger.warning("Unable to read XLSX attachment for agenda PDF", exc_info=True)
        parts.append("<p>[Unable to read XLSX attachment]</p>")
    return "\n".join(parts)


def render_xlsx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        f'<p class="meta">Spreadsheet: {escape_html(doc["filename"])}</p>',
        render_xlsx_body_html(data, heading_tag="h2"),
    ]
    return html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def render_csv_body_html(data: bytes) -> str:
    text = data.decode("utf-8", errors="replace")
    rows, rows_truncated = _collect_table_rows(csv.reader(io.StringIO(text)))
    wider = any(
        any(c.strip() for c in row[_MAX_TABLE_COLS:])
        for row in islice(csv.reader(io.StringIO(text)), _MAX_SCANNED_ROWS)
    )
    return _render_table_html(rows, "(Empty CSV)", truncated=rows_truncated, wider=wider)


def render_csv_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        f'<p class="meta">CSV file: {escape_html(doc["filename"])}</p>',
        render_csv_body_html(data),
    ]
    return html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def render_pptx_body_html(data: bytes, *, heading_tag: str = "h2") -> str:
    tag = heading_tag if heading_tag in ("h2", "h3", "h4") else "h2"
    parts: list[str] = []
    try:
        _validate_zip_archive_budget(data)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            slides = sorted(
                (n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)),
                key=lambda s: int(s.removeprefix("ppt/slides/slide").removesuffix(".xml")),
            )
            slides_truncated = len(slides) > _MAX_PPTX_SLIDES
            slides = slides[:_MAX_PPTX_SLIDES]
            if not slides:
                parts.append("<p>(No slides found)</p>")
            parts.extend(pptx_slide_html(
                zf, _read_zip_xml, _image_bytes_to_png_b64, slides, heading_tag=tag, budget=_office_budget()
            ))
            if slides_truncated:
                parts.append(f"<p>(Presentation truncated to first {_MAX_PPTX_SLIDES} slides)</p>")
    except Exception:
        logger.warning("Unable to read PPTX attachment for agenda PDF", exc_info=True)
        parts.append("<p>[Unable to read PPTX attachment]</p>")
    return "\n".join(parts)


def render_pptx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        f'<p class="meta">Presentation: {escape_html(doc["filename"])}</p>',
        render_pptx_body_html(data, heading_tag="h2"),
    ]
    return html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)


def image_attachment_html(doc: dict, data: bytes, style: str = "max-width:100%;max-height:8in;") -> str:
    """The attached picture with the staff-written description as its alt text."""
    b64 = _image_bytes_to_png_b64(data)
    description = (doc.get("alt_text") or "").strip()
    alt = description or f"{doc.get('title') or doc.get('filename') or 'Attached image'} (no description provided)"
    out = f'<p><img src="data:image/png;base64,{b64}" alt="{escape_html(alt)}" style="{style}" /></p>'
    if len(description) > _LONG_DESCRIPTION_CHARS:  # maps and flyers: sighted readers benefit too
        out += f"<p><strong>Description:</strong> {esc_multiline(description)}</p>"
    return out


def render_image_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        f'<p class="meta">Image: {escape_html(doc["filename"])}</p>',
    ]
    try:
        parts.append(image_attachment_html(doc, data, "max-width:6.8in;max-height:8.2in;"))
    except Exception:
        logger.warning("Unable to embed image attachment for agenda PDF", exc_info=True)
        parts.append("<p>[Unable to embed image attachment]</p>")
    return html_to_pdf_bytes("\n".join(parts), title=doc["title"], include_page_numbers=False)
