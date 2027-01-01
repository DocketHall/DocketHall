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

from ....values.civic_time import clock_in_words
from ....values.dates import in_words, shown_date
from ....pdf.check_office import slide_parts
from ....pdf.lists import typed_html
from ....pdf.typesetting import typeset
from ....pdf.ua import columns_caption, divider, names_the_rows, rows_that_fit
from ..office_files import MAX_PART_BYTES, check_unpacked_size
from .legislative import INLINE_LEGISLATIVE_CSS
from .markdown_html import render_markdown_body_html
from .office_html import Budget, docx_html
from .pptx_html import pptx_slide_html

logger = logging.getLogger(__name__)

PILImage.MAX_IMAGE_PIXELS = 25_000_000
_MAX_IMAGE_DIM = (2000, 2000)

_MAX_PPTX_SLIDES = 150
_MAX_SPREADSHEET_SHEETS = 10
_MAX_TABLE_ROWS = 1000
_MAX_CELL_CHARS = 1000
_MAX_CELL_LINES = 20  # past this the rest of a cell runs on as one line
_MAX_TABLE_COLS = 60
_MAX_TABLE_CELLS = 10_000  # per table, and per Word or PowerPoint file
_MAX_WORKBOOK_CELLS = 20_000  # in all its sheets: a cell takes about 20 KB of memory to typeset
_MAX_SCANNED_ROWS = 5000  # blank rows count too
_MAX_TEXT_CHARS = 300_000
_MAX_TEXT_LINES = 10_000
_MAX_XML_NODES = 2_000_000
_MAX_IMAGE_CHARS = 30_000_000  # pictures copied out of one Word or PowerPoint file, as base64
_SHORTENED_NOTE = "(Shortened here. Open the original attachment to read all of it.)"
_LONG_DESCRIPTION_CHARS = 150
_COLS_PER_TABLE = 8
_CUT = " [cut]"


def _read_zip_xml(zf: zipfile.ZipFile, name: str) -> bytes:
    info = zf.getinfo(name)
    if info.file_size > MAX_PART_BYTES:
        raise ValueError(f"XML member {name} exceeds maximum allowed size")
    with zf.open(info, "r") as fh:
        raw = fh.read(MAX_PART_BYTES + 1)
    if len(raw) > MAX_PART_BYTES:
        raise ValueError(f"XML member {name} exceeds maximum allowed size")
    return raw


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
    cells = (str(c if c is not None else "") for c in islice(row, _MAX_TABLE_COLS))
    return [c if len(c) <= _MAX_CELL_CHARS else c[:_MAX_CELL_CHARS] + _CUT for c in cells]


def _collect_table_rows(rows: Iterable[Iterable], most_cells: int | None = None) -> tuple[list[list[str]], bool]:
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
            if (len(kept) + 1) * width > min(_MAX_TABLE_CELLS, most_cells or _MAX_TABLE_CELLS):
                return kept, True
            kept.append(cells)
    return kept, False


def render_docx_body_html(data: bytes, *, heading_tag: str = "h2") -> str:
    """Convert a .docx keeping headings, lists, tables with header rows and image alt text."""
    top = int(heading_tag[1]) if heading_tag in ("h2", "h3", "h4") else 2
    try:
        check_unpacked_size(data)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return docx_html(zf, _read_zip_xml, _image_bytes_to_png_b64, top_level=top, budget=_office_budget())
    except Exception:
        logger.warning("Unable to read DOCX contents for agenda PDF", exc_info=True)
        return "<p>[Unable to read DOCX contents. Ask the City Clerk for the original file.]</p>"


def escape_html(text: str) -> str:
    return html.escape(text, quote=True)


def esc_multiline(text: str) -> str:
    return "<br/>".join(escape_html(line) for line in text.splitlines())


DRAFT_MINUTES = "DRAFT MEETING MINUTES (PENDING APPROVAL)"


def html_to_pdf_bytes(
    body_html: str,
    title: str = "DocketHall Document",
    include_page_numbers: bool = True,
    watermark_draft: bool = False,
    lang: str = "en-US",
    page_number_prefix: str = "Page ",
) -> bytes:
    """Render semantic HTML to a Tagged PDF/UA-1 document using WeasyPrint."""
    clean_title = escape_html((title or "DocketHall Document").strip())
    escaped_prefix = page_number_prefix.replace("\\", "\\\\").replace('"', '\\"')
    page_footer = (
        f'@bottom-right {{ content: "{escaped_prefix}" counter(page) " of " counter(pages); font-size: 9pt; color: #475569; }}'
        if include_page_numbers else ""
    )
    # A mark across each page is not in the tags, so it says only what the first line of the minutes says too.
    watermark_html = f'<div class="draft-watermark" data-tag="Watermark">{DRAFT_MINUTES}</div>' if watermark_draft else ""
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
      overflow-wrap: break-word;
    }}
    h1 {{ font-size: 18pt; line-height: 1.25; margin: 0 0 6pt; color: #0f172a; }}
    h2 {{ font-size: 12.5pt; line-height: 1.3; margin: 14pt 0 4pt; color: #1e3a8a; border-bottom: 1px solid #cbd5e1; padding-bottom: 2pt; }}
    h3 {{ font-size: 11pt; line-height: 1.3; margin: 9pt 0 3pt; color: #0f172a; }}
    p {{ margin: 0 0 6pt; }}
    ul {{ margin: 4pt 0 8pt 16pt; padding: 0; }}
    ol {{ margin: 4pt 0 8pt 10pt; padding: 0; }}  /* its numbers are typed: they start where bullets do, so it does not look like a list inside the one above */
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
    .att-table tr.short {{ break-inside: avoid; }}
    .att-table tbody th {{ font-weight: normal; }}
    .att-table caption {{ text-align: left; font-weight: bold; }}
    .toc, .toc ul {{ list-style-type: none; }}
    .toc li {{ margin-bottom: 4pt; }}  /* room around each link to press it: WCAG 2.5.8 */
    .toc-page::after {{ content: " (page " target-counter(attr(data-to url), page) ")"; }}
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
    blockquote {{ border-left: 2pt solid #cbd5e1; margin: 6pt 0 6pt 12pt; padding: 2pt 0 2pt 8pt; color: #334155; }}
    pre {{ background: #f8fafc; border: 0.5pt solid #cbd5e1; padding: 6pt 8pt; font-size: 8.5pt; white-space: pre-wrap; overflow-wrap: anywhere; }}
    code {{ font-family: "Liberation Mono", "DejaVu Sans Mono", monospace; font-size: 9pt; }}
    hr {{ border: 0; border-top: 0.75pt solid #cbd5e1; margin: 10pt 0; }}
    .accessible-companion {{ border-top: 1pt solid #cbd5e1; margin-top: 10pt; padding-top: 8pt; }}
    .accessible-companion table {{ border-collapse: collapse; width: 100%; margin: 6pt 0; font-size: 8.5pt; }}
    .accessible-companion th, .accessible-companion td {{ border: 0.5pt solid #cbd5e1; padding: 2pt 4pt; text-align: left; vertical-align: top; overflow-wrap: anywhere; }}
    {INLINE_LEGISLATIVE_CSS}
  </style>
</head>
<body>
  {watermark_html}
  {body_html}
</body>
</html>"""
    return typeset(full_html)


def _image_bytes_to_png_b64(raw: bytes, max_dim: tuple[int, int] = _MAX_IMAGE_DIM) -> str:
    """Decode image bytes, downsample to print-safe dimensions, and return base64-encoded PNG."""
    with PILImage.open(io.BytesIO(raw)) as im:
        im.thumbnail(max_dim)
        buf = io.BytesIO()
        im.convert("RGBA").save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")


def _picture_uri(raw: bytes) -> str:
    """A photo stays a JPEG: as a PNG it is several times larger, and a packet would hold far fewer."""
    with PILImage.open(io.BytesIO(raw)) as im:
        if im.format in ("JPEG", "MPO"):
            im.thumbnail(_MAX_IMAGE_DIM)
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="JPEG", quality=85)
            return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"
    return f"data:image/png;base64,{_image_bytes_to_png_b64(raw)}"


def _logo_html(logo_bytes: bytes | None, city: str = "") -> str:
    if not logo_bytes:
        return ""
    try:
        b64 = _image_bytes_to_png_b64(logo_bytes)
        return f'<img class="logo" src="data:image/png;base64,{b64}" alt="{escape_html(f'Logo of {city}' if city else 'City logo')}" />'
    except Exception:
        logger.warning("Could not draw the city logo", exc_info=True)
        return ""


def agenda_header_html(agenda: dict, prefs: dict, logo_bytes: bytes | None) -> str:
    parts = [_logo_html(logo_bytes, prefs.get("city_name") or prefs.get("city_title") or "")]
    header_parts = [p for p in [prefs.get("city_name"), agenda.get("body")] if p]
    if header_parts:
        parts.append(f'<div class="kicker" data-tag="P">{escape_html(" — ".join(header_parts))}</div>')
    parts.append(f'<h1>{escape_html(agenda["title"])}</h1>')
    meta_parts = []
    if agenda.get("meeting_date"):
        meta_parts.append(f"<strong>Date:</strong> {escape_html(in_words(agenda['meeting_date']))}")
    mtime = clock_in_words(agenda.get("meeting_time") or prefs.get("meeting_time") or "")
    if mtime:
        meta_parts.append(f"<strong>Time:</strong> {escape_html(mtime)}")
    if prefs.get("meeting_location"):
        meta_parts.append(f"<strong>Location:</strong> {escape_html(prefs['meeting_location'])}")
    if agenda.get("finalized_at"):
        meta_parts.append(f"<strong>Finalized:</strong> {escape_html(shown_date(agenda.get('finalized_date') or agenda['finalized_at']))}")
    parts.append(f'<p class="meta">{divider().join(meta_parts) if meta_parts else "Agenda Packet"}</p>')
    if prefs.get("other_notes"):
        parts.append(typed_html(prefs["other_notes"], cls="notes"))
    return "\n".join(p for p in parts if p)


# One or two words, such as "Exhibit A" or "Staff report", say nothing without the matter they belong to
_SAYS_LITTLE = re.compile(r"\S+(\s+\S+)?")


def _file_title(item: dict, doc: dict) -> str:
    """The title of the PDF itself, which must tell it from other files. The page shows the title that staff gave."""
    about = (item.get("title") or "").strip()
    return f"{doc['title']} — {about}" if about and _SAYS_LITTLE.fullmatch(doc["title"].strip()) else doc["title"]


def render_docx_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        f'<p class="meta">Source file: {escape_html(doc["filename"])}</p>',
        render_docx_body_html(data, heading_tag="h2"),
    ]
    return html_to_pdf_bytes("\n".join(parts), title=_file_title(item, doc), include_page_numbers=False)


def render_text_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    blocks = text_blocks(data)
    parts = [f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>']
    if not blocks:
        parts.append("<p>(Empty text attachment)</p>")
    else:
        parts.extend(typed_html(block) for block in blocks)
    return html_to_pdf_bytes("\n".join(parts), title=_file_title(item, doc), include_page_numbers=False)


def render_markdown_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        render_markdown_body_html(data, heading_tag="h2"),
    ]
    return html_to_pdf_bytes("\n".join(parts), title=_file_title(item, doc), include_page_numbers=False)


def _cell_html(text: str) -> str:
    """The text of a spreadsheet cell, keeping the lines typed in it."""
    lines = text.strip().splitlines()
    if len(lines) > _MAX_CELL_LINES:
        lines[_MAX_CELL_LINES - 1:] = [" ".join(lines[_MAX_CELL_LINES - 1:])]
    return "<br/>".join(escape_html(line) for line in lines)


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
    parts = [f"<p>{_cell_html(' '.join(c for c in r if c.strip()))}</p>" for r in cells[:start]]
    header, body = cells[start], cells[start + 1:]
    if max_cols <= _COLS_PER_TABLE:
        groups = [list(range(max_cols))]
    else:
        step = _COLS_PER_TABLE - 1
        groups = [[0, *range(i, min(i + step, max_cols))] for i in range(1, max_cols, step)]
    if not body:  # names over nothing would make an empty table
        names = ", ".join(c for c in header if c.strip())
        parts.append(f"<p>{_cell_html(names)}</p><p>(No rows are shown under these column names.)</p>")
        groups = []
    for columns in groups:
        caption = columns_caption(columns[1] + 1, columns[-1] + 1, max_cols) if len(groups) > 1 else ""
        thead = "".join(f'<th scope="col">{_cell_html(header[i])}</th>' for i in columns)
        # A split table repeats the first column so that each part's rows have a name
        # Asked of the whole rows: the pieces of a tall row share its name
        named = len(groups) > 1 or names_the_rows([row[0] for row in body])
        tbody = "".join('<tr class="short">' + "".join(
            f'<th scope="row">{_cell_html(cell)}</th>' if at == 0 and named else f"<td>{_cell_html(cell)}</td>"
            for at, cell in enumerate(row)) + "</tr>" for row in rows_that_fit([r[i] for i in columns] for r in body))
        parts.append(
            f'<table class="att-table">{caption}<thead><tr>{thead}</tr></thead>'
            f"<tbody>{tbody}</tbody></table>"
        )
    if wider:
        parts.append(
            f"<p><strong>Only the first {_MAX_TABLE_COLS} columns are shown. "
            "Ask the City Clerk for the original file.</strong></p>"
        )
    if truncated:
        parts.append(f"<p>(Table truncated to first {len(trimmed)} rows)</p>")
    if any(c.endswith(_CUT) for r in cells for c in r):
        parts.append("<p>(Text marked [cut] is shortened here. Open the original attachment to read all of it.)</p>")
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
        check_unpacked_size(data)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            graphics = sum(1 for n in zf.namelist() if n.startswith(("xl/media/", "xl/charts/chart")))
        if graphics:
            parts.append(
                f"<p><strong>Not shown here: images or charts ({graphics}). "
                "Ask the City Clerk for the original file.</strong></p>"
            )
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        try:
            sheet_names = [ws.title for ws in wb.worksheets if ws.sheet_state == "visible"]
            sheets_truncated = len(sheet_names) > _MAX_SPREADSHEET_SHEETS
            cells_left = _MAX_WORKBOOK_CELLS
            for at, sheet_name in enumerate(sheet_names[:_MAX_SPREADSHEET_SHEETS]):
                if cells_left < _MAX_TABLE_COLS:  # not room for one row of the widest sheet
                    left_out = ", ".join(sheet_names[at:_MAX_SPREADSHEET_SHEETS])
                    parts.append(
                        f"<p><strong>Not shown here, because the workbook is too large: {escape_html(left_out)}. "
                        "Ask the City Clerk for the original file.</strong></p>"
                    )
                    break
                parts.append(f"<{tag}>{escape_html(sheet_name)}</{tag}>")
                ws = wb[sheet_name]
                # Without these limits openpyxl fills in every missing row and column of a sparse sheet
                with zipfile.ZipFile(io.BytesIO(data)) as zf:
                    hidden_rows, hidden_columns = _hidden_rows_and_columns(zf, ws._worksheet_path)
                rows, rows_truncated = _collect_table_rows(_visible_cells(
                    ws.iter_rows(max_row=_MAX_SCANNED_ROWS + 1, max_col=_MAX_TABLE_COLS, values_only=True),
                    hidden_rows, hidden_columns,
                ), cells_left)
                cells_left -= len(rows) * max((i + 1 for r in rows for i, c in enumerate(r) if c.strip()), default=0)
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
    return html_to_pdf_bytes("\n".join(parts), title=_file_title(item, doc), include_page_numbers=False)


def render_csv_body_html(data: bytes) -> str:
    text = data.decode("utf-8", errors="replace")
    rows, rows_truncated = _collect_table_rows(csv.reader(io.StringIO(text)))
    wider = any(
        any(c.strip() for c in row[_MAX_TABLE_COLS:])
        for row in islice(csv.reader(io.StringIO(text)), _MAX_SCANNED_ROWS)
    )
    return _render_table_html(rows, "(Empty CSV)", truncated=rows_truncated, wider=wider)


def render_csv_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    table = render_csv_body_html(data)
    caption = ' data-tag="Caption"' if "<table" in table else ""
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        f'<p class="meta"{caption}>CSV file: {escape_html(doc["filename"])}</p>',
        table,
    ]
    return html_to_pdf_bytes("\n".join(parts), title=_file_title(item, doc), include_page_numbers=False)


def render_pptx_body_html(data: bytes, *, heading_tag: str = "h2") -> str:
    tag = heading_tag if heading_tag in ("h2", "h3", "h4") else "h2"
    parts: list[str] = []
    try:
        check_unpacked_size(data)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            slides = slide_parts(names, lambda n: ET.fromstring(_read_zip_xml(zf, n)) if n in names else None)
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
    return html_to_pdf_bytes("\n".join(parts), title=_file_title(item, doc), include_page_numbers=False)


def image_attachment_html(doc: dict, data: bytes, style: str = "max-width:100%;max-height:8in;") -> str:
    """The attached picture with the staff-written description as its alt text."""
    source = _picture_uri(data)
    description = (doc.get("alt_text") or "").strip()
    alt = description or f"{doc.get('title') or doc.get('filename') or 'Attached image'} (no description provided)"
    out = f'<p><img src="{source}" alt="{escape_html(alt)}" style="{style}" /></p>'
    if len(description) > _LONG_DESCRIPTION_CHARS:  # maps and flyers: sighted readers benefit too
        out += typed_html(description, label="Description")
    return out


def render_image_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    try:
        picture, caption = image_attachment_html(doc, data, "max-width:6.8in;max-height:8.2in;"), ' data-tag="Caption"'
    except Exception:
        logger.warning("Unable to embed image attachment for agenda PDF", exc_info=True)
        picture, caption = "<p>[Unable to embed image attachment]</p>", ""
    parts = [
        f'<h1>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h1>',
        f'<p class="meta"{caption}>Image: {escape_html(doc["filename"])}</p>',
        picture,
    ]
    return html_to_pdf_bytes("\n".join(parts), title=_file_title(item, doc), include_page_numbers=False)
