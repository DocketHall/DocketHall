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

"""The text of a code section as HTML for a PDF: outline paragraphs, Markdown tables and pictures."""
from __future__ import annotations

import logging
import re
import time

from ...pdf.lists import NestedLists
from ...pdf.ua import NO_DESCRIPTION_ALT, cell_text, columns_caption, esc, is_placeholder_alt, names_the_rows, rows_that_fit
from ...processes.render_limits import RenderFailed
from .pictures import picture_html

logger = logging.getLogger(__name__)

# Far above real tables: a large zoning use table has about 40 columns and a few hundred rows.
MAX_TABLE_COLUMNS = 100
MAX_TABLE_CELLS = 100_000  # in all the tables of one section
# For one PDF, however many sections are in it. Pictures count towards its size too.
MAX_DOCUMENT_CHARS = 100_000_000
MAX_DOCUMENT_PICTURES = 1000
# Each takes about 26 KB of memory to typeset, and the whole API has 1.5 GB. Tables past this are named, not printed.
MAX_DOCUMENT_TABLE_CELLS = 30_000
MAX_PICTURE_SECONDS = 120
# A table with more columns than this is printed in parts.
_COLUMNS_ON_A_PAGE = 10
_COLUMNS_PER_PART = 8

_MD_IMAGE_LINE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)\)$")
_MD_TABLE_SEP_RE = re.compile(r"^\|?[\s:-]+\|[\s|:-]*$")

_CODE_TOP_NUM_RE = re.compile(r"^(\d+)\.\s+")
_CODE_ALPHA_RE = re.compile(r"^([a-z])\.\s+")
_CODE_ROMAN_RE = re.compile(r"^(i{1,3}|iv|vi{0,3}|ix|x)\.\s+", re.IGNORECASE)
_CODE_UPPER_RE = re.compile(r"^([A-Z])\.\s+")
_CODE_PAREN_NUM_RE = re.compile(r"^\((\d+)\)\s+")
_CODE_PAREN_ALPHA_RE = re.compile(r"^\(([a-z])\)\s+")
_CODE_PAREN_UPPER_RE = re.compile(r"^\(([A-Z])\)\s+")
_CODE_PAREN_ROMAN_RE = re.compile(r"^\((i{1,3}|iv|vi{0,3}|ix|x)\)\s+", re.IGNORECASE)
_CODE_BULLET_RE = re.compile(r"^[•\-\*]\s+")


def _is_nested_roman(marker: str, state: dict[str, str | int]) -> bool:
    """A roman numeral, not the letter that looks like it (e.g. "i." after "h.")."""
    roman_num = marker.lower()
    return len(roman_num) > 1 or (
        roman_num == "i" and state.get("last_alpha") != "h" and int(state.get("last_level", 0)) >= 1
    )


def _code_paragraph_indent_level(line: str, state: dict[str, str | int]) -> int:
    """Return hanging-indent level (0-3) for municipal code outline paragraphs."""
    # Check multi-character roman numerals before single-letter alpha (e.g. 'ii.' vs 'a.')
    m_roman = _CODE_ROMAN_RE.match(line)
    if m_roman and _is_nested_roman(m_roman.group(1), state):
        state["last_level"] = 2
        return 2


    if _CODE_TOP_NUM_RE.match(line):
        state["last_level"] = 0
        state["last_alpha"] = ""
        return 0
    m_alpha = _CODE_ALPHA_RE.match(line)
    if m_alpha:
        state["last_alpha"] = m_alpha.group(1)
        state["last_level"] = 1
        return 1
    if _CODE_UPPER_RE.match(line):
        state["last_level"] = 2
        return 2
    if _CODE_PAREN_NUM_RE.match(line):
        lvl = 0 if int(state.get("last_level", 0)) == 0 else 2
        state["last_level"] = lvl
        return lvl
    roman = _CODE_PAREN_ROMAN_RE.match(line)
    if roman and _is_nested_roman(roman.group(1), state):
        state["last_level"] = 2
        return 2
    m_pa = _CODE_PAREN_ALPHA_RE.match(line)
    if m_pa:
        state["last_alpha"] = m_pa.group(1)
        state["last_level"] = 1
        return 1
    if _CODE_PAREN_UPPER_RE.match(line):
        state["last_level"] = 2
        return 2
    if _CODE_BULLET_RE.match(line):
        return min(3, max(1, int(state.get("last_level", 0)) + 1))
    return int(state.get("last_level", 0))


_CODE_MARKER_RES = (
    _CODE_TOP_NUM_RE, _CODE_ALPHA_RE, _CODE_ROMAN_RE, _CODE_UPPER_RE, _CODE_PAREN_NUM_RE,
    _CODE_PAREN_ALPHA_RE, _CODE_PAREN_UPPER_RE, _CODE_PAREN_ROMAN_RE, _CODE_BULLET_RE,
)


def _split_md_table_row(line: str) -> list[str]:
    trimmed = line.strip()
    if trimmed.startswith("|"):
        trimmed = trimmed[1:]
    if trimmed.endswith("|"):
        trimmed = trimmed[:-1]
    return [cell.strip() for cell in trimmed.split("|")]


def _starts_table(lines: list[str], i: int) -> bool:
    return "|" in lines[i] and i + 1 < len(lines) and bool(_MD_TABLE_SEP_RE.match(lines[i + 1].strip()))


def table_problem(body: str | None) -> str | None:
    """Why the tables in this text are too big to print, in words for the person who wrote it."""
    lines = (body or "").splitlines()
    cells = 0
    i = 0
    while i < len(lines):
        if not _starts_table(lines, i):
            i += 1
            continue
        heading = lines[i].strip()
        columns = len(_split_md_table_row(heading))
        if columns > MAX_TABLE_COLUMNS:
            return f'The table that starts "{heading[:60]}" has {columns:,} columns. A table can have at most {MAX_TABLE_COLUMNS}.'
        i += 2
        rows = 1
        while i < len(lines) and "|" in lines[i]:
            rows += 1
            i += 1
        cells += columns * rows
    if cells > MAX_TABLE_CELLS:
        return f"The tables have {cells:,} cells in all. One section can have at most {MAX_TABLE_CELLS:,}."
    return None


class PrintedSize:
    """How much the sections of one PDF have added up to. Raises ``RenderFailed`` when it is too much."""

    def __init__(self) -> None:
        self._chars = 0
        self._pictures = 0
        self._picture_seconds = 0.0
        self._drawn: dict[tuple[str, str], str] = {}
        self._cells = 0
        self.where = ""  # the section being printed, when the PDF has more than one
        self.left_out: dict[str, None] = {}  # the sections with a table that is not printed, in order

    def table_note(self, lines: list[str], i: int) -> tuple[str, int] | None:
        """None when the table at line ``i`` fits. Otherwise what to print in its place, and the line after it."""
        heading = lines[i].strip()
        columns = len(_split_md_table_row(heading))
        end = _table_end(lines, i)
        # A table printed in parts repeats its first column in each.
        repeats = (columns - 2) // (_COLUMNS_PER_PART - 1) if columns > _COLUMNS_ON_A_PAGE else 0
        cells = (columns + repeats) * (end - i - 1)
        if columns <= MAX_TABLE_COLUMNS and self._cells + cells <= MAX_DOCUMENT_TABLE_CELLS:
            self._cells += cells
            return None
        if self.where:
            self.left_out[self.where] = None
        logger.warning("Table left out of a City Code PDF: %d columns, %d cells", columns, cells)
        note = (
            f'<p><strong>Table not printed here, because it would make this PDF too big: the table that starts "'
            f'{esc(heading[:60])}", with {columns:,} columns and {end - i - 2:,} rows.</strong> '
            "Read it in the City Code on the city website.</p>"
        )
        return note, end

    def add(self, chars: int) -> None:
        self._chars += chars
        if self._chars > MAX_DOCUMENT_CHARS:
            raise _too_big(f"its text and pictures come to more than {MAX_DOCUMENT_CHARS:,} characters")

    def figure(self, url: str, alt: str) -> str:
        """The picture as HTML. One that is used again is not read again."""
        self._pictures += 1
        if self._pictures > MAX_DOCUMENT_PICTURES:
            raise _too_big(f"it has more than {MAX_DOCUMENT_PICTURES:,} pictures")
        if self._picture_seconds > MAX_PICTURE_SECONDS:
            raise _too_big(f"its pictures took over {MAX_PICTURE_SECONDS} seconds to prepare")
        if (url, alt) not in self._drawn:
            started = time.monotonic()
            self._drawn[(url, alt)] = _figure_html(url, alt)
            self._picture_seconds += time.monotonic() - started
        return self._drawn[(url, alt)]


class _Pieces(list[str]):
    """HTML being put together. Each piece counts towards the size of the PDF as it is added."""

    def __init__(self, size: PrintedSize) -> None:
        super().__init__()
        self._size = size

    def append(self, html: str) -> None:
        self._size.add(len(html))
        super().append(html)


def _too_big(why: str) -> RenderFailed:
    logger.warning("City Code PDF not made: %s", why)
    return RenderFailed(f"The document is too big to print: {why}")


def _table_end(lines: list[str], i: int) -> int:
    """The line after the table whose heading row is line ``i``."""
    i += 2
    while i < len(lines) and "|" in lines[i]:
        i += 1
    return i


def _table_html(lines: list[str], i: int) -> tuple[str, int]:
    """The table whose heading row is line ``i``, and the line after it. Rows are as wide as the heading."""
    headers = _split_md_table_row(lines[i])
    i += 2
    rows: list[list[str]] = []
    while i < len(lines) and "|" in lines[i]:
        cells = _split_md_table_row(lines[i])
        rows.append((cells + [""] * (len(headers) - len(cells)))[: len(headers)])
        i += 1
    columns = list(range(len(headers)))
    groups = [columns]
    if len(columns) > _COLUMNS_ON_A_PAGE:  # each part repeats the first column, so it can be understood alone
        step = _COLUMNS_PER_PART - 1
        groups = [[0, *columns[at:at + step]] for at in range(1, len(columns), step)]
    # Asked of the whole rows, as the pieces of a tall row share its name. In a table split into parts it always does
    named = len(groups) > 1 or (len(headers) > 1 and names_the_rows([row[0] for row in rows]))
    out = []
    for group in groups:
        split = len(groups) > 1
        caption = columns_caption(group[1] + 1, group[-1] + 1, len(headers)) if split else ""
        thead = "".join(f'<th scope="col">{cell_text(headers[c])}</th>' for c in group)
        tbody = "".join("<tr>" + "".join(
            f'<th scope="row">{cell_text(cell)}</th>' if at == 0 and named else f"<td>{cell_text(cell)}</td>" for at, cell in enumerate(row)
        ) + "</tr>" for row in rows_that_fit([row[c] for c in group] for row in rows))
        out.append(f'<table class="data-table">{caption}<thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>')
    return "".join(out), i


def _figure_html(url: str, alt: str) -> str:
    """The picture, or its description when it cannot be drawn."""
    drawn = picture_html(url, alt)
    if drawn is not None:
        return drawn
    return f"<p><em>[Figure: {esc(NO_DESCRIPTION_ALT if is_placeholder_alt(alt) else alt)}]</em></p>"


def code_body_html(body: str | None, size: PrintedSize | None = None) -> list[str]:
    """The text as HTML. Pass the same ``size`` for every section of one PDF."""
    size = size or PrintedSize()
    out = _Pieces(size)
    lists = NestedLists(out)  # outline paragraphs; the legal numbering stays as typed
    state: dict[str, str | int] = {"last_level": 0, "last_alpha": ""}
    lines = (body or "").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if _starts_table(lines, i):
            lists.close()
            table, i = size.table_note(lines, i) or _table_html(lines, i)
            out.append(table)
            continue
        i += 1
        if image := _MD_IMAGE_LINE_RE.match(line):
            lists.close()
            out.append(size.figure(image.group(2).strip(), image.group(1).strip()))
            continue
        level = _code_paragraph_indent_level(line, state)
        if any(rx.match(line) for rx in _CODE_MARKER_RES):
            lists.add(level, "ol", esc(line))
            continue
        if level == 0 or not lists.stack:  # otherwise it continues the item above
            lists.close()
        out.append(f"<p>{esc(line)}</p>")
    lists.close()
    return out
