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

import re

from ...pdf.lists import NestedLists
from ...pdf.ua import NO_DESCRIPTION_ALT, esc, is_placeholder_alt
from .pictures import picture_html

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


def _code_paragraph_indent_level(line: str, state: dict[str, str | int]) -> int:  # noqa: C901
    """Return hanging-indent level (0-3) for municipal code outline paragraphs."""
    # Check multi-character roman numerals before single-letter alpha (e.g. 'ii.' vs 'a.')
    m_roman = _CODE_ROMAN_RE.match(line)
    if m_roman:
        roman_num = m_roman.group(1).lower()
        if len(roman_num) > 1:
            state["last_level"] = 2
            return 2
        if roman_num == "i" and state.get("last_alpha") != "h" and int(state.get("last_level", 0)) >= 1:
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
    if roman := _CODE_PAREN_ROMAN_RE.match(line):
        roman_num = roman.group(1).lower()
        if len(roman_num) > 1 or (roman_num == "i" and state.get("last_alpha") != "h" and int(state.get("last_level", 0)) >= 1):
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


def _table_html(lines: list[str], i: int) -> tuple[str, int]:
    """The table whose heading row is line ``i``, and the line after it. Rows are as wide as the heading."""
    headers = _split_md_table_row(lines[i])
    i += 2
    rows: list[list[str]] = []
    while i < len(lines) and "|" in lines[i]:
        cells = _split_md_table_row(lines[i])
        rows.append((cells + [""] * (len(headers) - len(cells)))[: len(headers)])
        i += 1
    thead = "".join(f'<th scope="col">{esc(h)}</th>' for h in headers)
    tbody = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in row) + "</tr>" for row in rows)
    return f'<table class="data-table"><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>', i


def _figure_html(url: str, alt: str) -> str:
    """The picture, or its description when it cannot be drawn."""
    drawn = picture_html(url, alt)
    if drawn is not None:
        return drawn
    return f"<p><em>[Figure: {esc(NO_DESCRIPTION_ALT if is_placeholder_alt(alt) else alt)}]</em></p>"


def code_body_html(body: str | None) -> list[str]:
    out: list[str] = []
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
            table, i = _table_html(lines, i)
            out.append(table)
            continue
        i += 1
        if image := _MD_IMAGE_LINE_RE.match(line):
            lists.close()
            out.append(_figure_html(image.group(2).strip(), image.group(1).strip()))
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
