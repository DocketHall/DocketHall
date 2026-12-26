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

"""Shared WeasyPrint PDF/UA-1 renderer for tagged, accessible platform-generated PDFs."""
from __future__ import annotations

import base64
import html
import io
import logging
import re
import textwrap
from collections.abc import Iterable, Iterator, Sequence

from .lists import has_typed_list, typed_html
from .typesetting import typeset

logger = logging.getLogger(__name__)


def esc(val: object) -> str:
    """HTML-escape any value for safe embedding in PDF/UA templates."""
    return html.escape(str(val if val is not None else ""))


def esc_lines(val: object) -> str:
    """``esc`` for text that somebody typed on several lines, keeping the lines."""
    return "<br/>".join(esc(line) for line in str(val if val is not None else "").splitlines())


_PLACEHOLDER_ALTS = {
    "", "alt", "alt text", "alternative text", "alternate text", "description", "diagram", "figure",
    "graphic", "image", "img", "photo", "photograph", "picture", "screenshot", "untitled",
}
_FILE_NAME_ALT_RE = re.compile(
    r"^(?:\S+\.(?:png|jpe?g|gif|webp|bmp|tiff?|svg|heic)|(?:img|dsc|dscn|image|photo|picture|screenshot)[-_ ]?\d+)$",
    re.IGNORECASE,
)


def is_placeholder_alt(text: str | None) -> bool:
    """True when image alt text is empty, a stock word or a file name, so it describes nothing."""
    clean = " ".join(str(text or "").split()).strip(" .[]").lower()
    return clean in _PLACEHOLDER_ALTS or bool(_FILE_NAME_ALT_RE.match(clean))


NO_DESCRIPTION_ALT = "Image without a description"


def _qr_png(text: str) -> bytes:
    """A picture, not a drawing: Chrome's PDF reader announces a picture's description and passes over a drawing."""
    # Imported here: slow to load.
    from PIL import Image
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel

    code = QRCode(None, QRErrorCorrectLevel.L)
    code.addData(text)
    code.make()
    modules, quiet = code.getModuleCount(), 4
    side = modules + 2 * quiet
    picture = Image.new("1", (side, side), 1)
    for row in range(modules):
        for column in range(modules):
            if code.isDark(row, column):
                picture.putpixel((column + quiet, row + quiet), 0)
    out = io.BytesIO()
    picture.resize((side * 8, side * 8), Image.Resampling.NEAREST).save(out, "PNG")
    return out.getvalue()


def qr_img_html(verify_url: str, alt: str, *, size_pt: int = 64) -> str:
    """A QR code as an <img> with real alt text (WeasyPrint ignores labels on inline SVG). Empty on failure."""
    try:
        data = base64.b64encode(_qr_png(verify_url)).decode("ascii")
    except Exception:
        logger.warning("Unable to draw verification QR code", exc_info=True)
        return ""
    return (
        f'<img src="data:image/png;base64,{data}" alt="{esc(alt)}" '
        f'style="width:{size_pt}pt;height:{size_pt}pt;flex-shrink:0;image-rendering:pixelated;" />'
    )


# A run of letters with nowhere to break, such as an email address, that could push a table off the page.
_LONG_WORD_RE = re.compile(r"[^\s<>-]{21,}")  # "<" and ">" are only the tags that esc_lines adds


def cell_text(text: str) -> str:
    """``esc_lines``, letting a very long word break. Only the word: on a whole long cell that is very slow."""
    return _LONG_WORD_RE.sub(lambda word: f'<span class="long">{word[0]}</span>', esc_lines(text))


def names_the_rows(first_column: Sequence[str]) -> bool:
    """Whether the first column of a table that somebody else made names its rows: words in each cell, no two alike."""
    cells = [cell.strip() for cell in first_column]
    return bool(cells) and len(set(cells)) == len(cells) and all(any(letter.isalpha() for letter in cell) for cell in cells)


def _td(value: object, tag: str = "td", attrs: str = "") -> str:
    """One cell. A short value such as a date or an amount stays on one line."""
    text = str(value if value is not None else "")
    words = text.split()
    if len(words) == 1 and len(words[0]) <= 16:
        attrs += ' class="whole"'
    content = typed_html(text) if "\n" in text.strip() and has_typed_list(text) else cell_text(text)
    return f"<{tag}{attrs}>{content}</{tag}>"


# A row that is taller than a page would lose the table's headers, and go on without its name on the next page.
_MOST_LINES_IN_A_ROW = 30
_LINES_IN_A_PIECE = 20
_LETTERS_ACROSS = 110  # on a line of the narrowest page
_NARROW_COLUMN = 20
_VALUE_COLUMN = 80  # beside the names of a table of names and values


def _lines_of(text: str, width: int) -> int:
    return sum(max(1, -(-len(line) // width)) for line in text.splitlines())


def _pieces(text: str, width: int) -> list[str]:
    """The text in pieces of a few lines each, cut between lines or words."""
    pieces: list[str] = []
    lines: list[str] = []
    for line in text.splitlines():
        parts = [line]
        if _lines_of(line, width) > _LINES_IN_A_PIECE:
            parts = textwrap.wrap(line, width * _LINES_IN_A_PIECE, break_on_hyphens=False)
        for at, part in enumerate(parts):
            if lines and (at or _lines_of("\n".join([*lines, part]), width) > _LINES_IN_A_PIECE):
                pieces.append("\n".join(lines))
                lines = []
            lines.append(part)
    return [*pieces, "\n".join(lines)]


def rows_that_fit(rows: Iterable[Sequence[object]], *, name_at: int = 0, value_width: int = 0) -> Iterator[list[str]]:
    """The rows, with a very tall one as several. Each of those repeats the row's name and says that it goes on."""
    for row in rows:
        texts = [str(cell if cell is not None else "") for cell in row]
        width = value_width or max(_NARROW_COLUMN, _LETTERS_ACROSS // len(texts))
        if all(len(text) <= width and "\n" not in text or _lines_of(text, width) <= _MOST_LINES_IN_A_ROW for text in texts):
            yield texts
            continue
        pieces = [[text] if at == name_at else _pieces(text, width) for at, text in enumerate(texts)]
        for number in range(max(map(len, pieces))):
            part = [cell[number] if number < len(cell) else "" for cell in pieces]
            part[name_at] = f"{texts[name_at]} (continued)" if number else texts[name_at]
            yield part


def columns_caption(first: int, last: int, total: int) -> str:
    """Names one part of a table that is too wide for the page."""
    which = f"Column {last}" if first == last else f"Columns {first} to {last}"
    return f"<caption>{which} of {total}</caption>"


def kv_table_html(rows: Iterable[tuple[str, object]], *, caption: str = "") -> str:
    """Render an accessible key/value table with scope='row' headers."""
    cap = f"<caption>{esc(caption)}</caption>" if caption else ""
    body = "".join(
        f'<tr><th scope="row">{cell_text(str(k))}</th>{_td(v)}</tr>'
        for k, v in rows_that_fit(rows, value_width=_VALUE_COLUMN)
    )
    return f'<table class="kv-table">{cap}<tbody>{body}</tbody></table>'


def blank(width: str, what: str) -> str:
    """A blank to sign or date on paper: a ruled line, tagged as a field called ``what``. Underscores are read aloud."""
    return f'<span data-tag="Form" title="{esc(what)}" style="display: inline-block; width: {width}; border-bottom: 0.75pt solid #000;">&#160;</span>'


def divider() -> str:
    """A rule between two facts on one line. A screen reader passes over it; it reads "|" as "vertical line"."""
    return ' <span style="display: inline-block; width: 0; height: 0.9em; vertical-align: -0.15em; margin: 0 5pt; border-left: 0.75pt solid #94a3b8;">&#160;</span> '


def data_table_html(
    headers: Sequence[str],
    rows: Iterable[Sequence[object]],
    *,
    caption: str = "",
    row_header: int = 0,
) -> str:
    """Render an accessible data table. Each column has a header, and the cell at ``row_header`` names its row."""
    cap = f"<caption>{esc(caption)}</caption>" if caption else ""
    head = "".join(_td(h, "th", ' scope="col"') for h in headers)
    body = "".join(
        "<tr>" + "".join(
            _td(cell, "th", ' scope="row"') if at == row_header else _td(cell) for at, cell in enumerate(row)
        ) + "</tr>"
        for row in rows_that_fit(rows, name_at=row_header)
    )
    return f'<table class="data-table">{cap}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def render_pdf_ua(
    title: str,
    body_html: str,
    *,
    lang: str = "en-US",
    landscape: bool = False,
    margin: str = "0.65in",
    extra_css: str = "",
    watermark_text: str = "",
    show_page_numbers: bool = True,
) -> bytes:
    """Render semantic HTML into a tagged PDF/UA-1 document with WeasyPrint."""
    size_rule = "letter landscape" if landscape else "letter portrait"
    page_counter = (
        '@bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 8pt; color: #334155; }'
        if show_page_numbers
        else ""
    )
    wm_html = f'<div class="draft-watermark" data-tag="Watermark">{esc(watermark_text)}</div>' if watermark_text else ""
    full_html = f"""<!doctype html>
<html lang="{esc(lang)}">
<head>
  <meta charset="utf-8" />
  <title>{esc(title or "Municipal Document")}</title>
  <style>
    @page {{
      size: {size_rule};
      margin: {margin};
      {page_counter}
    }}
    body {{
      font-family: "Liberation Sans", "DejaVu Sans", Arial, sans-serif;
      font-size: 9.5pt;
      line-height: 1.4;
      color: #0f172a;
      margin: 0;
      overflow-wrap: break-word;
    }}
    h1 {{ font-size: 16pt; line-height: 1.25; margin: 0 0 6pt; color: #0f172a; }}
    h2 {{ font-size: 12pt; line-height: 1.3; margin: 12pt 0 4pt; color: #1e3a8a; border-bottom: 1px solid #cbd5e1; padding-bottom: 2pt; }}
    h3 {{ font-size: 10.5pt; line-height: 1.3; margin: 8pt 0 3pt; color: #0f172a; }}
    p {{ margin: 0 0 5pt; }}
    ul, ol {{ margin: 3pt 0 7pt 16pt; padding: 0; }}
    li {{ margin-bottom: 2pt; }}
    .letterhead {{ font-size: 9pt; color: #334155; margin-bottom: 12pt; padding-bottom: 5pt; border-bottom: 1pt solid #1e3a8a; }}
    .letterhead strong {{ font-size: 13pt; color: #0f172a; }}
    .signature {{ margin-top: 20pt; }}
    .meta {{ font-size: 8.5pt; color: #334155; margin-bottom: 8pt; }}
    .subtitle {{ font-size: 9.5pt; color: #1e293b; margin-bottom: 8pt; }}
    .small {{ font-size: 8pt; color: #334155; }}
    .section {{ margin-top: 10pt; }}
    .page-break {{ page-break-before: always; break-before: page; }}
    table {{ border-collapse: collapse; width: 100%; margin: 6pt 0 10pt; }}
    caption {{ caption-side: top; text-align: left; font-weight: bold; font-size: 9pt; color: #334155; margin-bottom: 3pt; }}
    th, td {{ border: 0.5pt solid #cbd5e1; padding: 4pt 6pt; text-align: left; vertical-align: top; font-size: 8.5pt; word-wrap: break-word; }}
    thead th {{ background: #1e3a8a; color: #ffffff; font-weight: bold; }}
    tr {{ break-inside: avoid; }}
    .whole {{ white-space: nowrap; }}
    .long {{ overflow-wrap: anywhere; }}
    .kv-table th {{ width: 28%; background: #f1f5f9; color: #0f172a; font-weight: bold; }}
    .data-table tbody th {{ font-weight: normal; }}
    .data-table tbody tr:nth-child(even) > * {{ background: #f8fafc; }}
    .total-row th, .total-row td {{ font-weight: bold; background: #e2e8f0; }}
    .box {{ border: 0.75pt solid #cbd5e1; border-radius: 3pt; padding: 7pt 9pt; margin: 6pt 0; background: #f8fafc; }}
    .draft-watermark {{
      position: fixed;
      top: 42%;
      left: 8%;
      width: 84%;
      text-align: center;
      font-size: 26pt;
      font-weight: bold;
      color: rgba(185, 28, 28, 0.2);
      transform: rotate(-32deg);
      z-index: -1;
    }}
    {extra_css}
  </style>
</head>
<body>
  {wm_html}
  {body_html}
</body>
</html>"""
    return typeset(full_html)
