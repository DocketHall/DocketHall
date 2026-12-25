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

"""Turns paragraphs that a conversion broke with <br> into paragraphs and bulleted lists."""
from __future__ import annotations

import html
import re

from .safe_html import TAG_STRIP_RE

_BR_SPLIT_RE = re.compile(r"<br\s*/?>", re.I)
_BULLET_MARKERS = frozenset({"▪", "•", "●", "■", "‣", "⁃"})
_SUB_BULLET_MARKERS = frozenset({"o", "◦", "○", "▫", "□"})
_P_TAG_RE = re.compile(r"<(/?)p(?=[\s>])[^<>]*>", re.I)


def _is_continuation_line(prev_plain: str, cur_plain: str, open_parens: int) -> bool:
    if not prev_plain or not cur_plain:
        return False
    if cur_plain in _BULLET_MARKERS or cur_plain in _SUB_BULLET_MARKERS:
        return False
    if prev_plain.endswith((",", "-", "–", "—")):
        return True
    return open_parens > 0


def _wrapped_lines(inner_html: str) -> list[str]:
    """The lines of a paragraph that was broken with <br>, with those that only continue a line joined to it."""
    raw_lines = [ln.strip() for ln in _BR_SPLIT_RE.split(inner_html)]
    # Step 1: collapse dangling punctuation lines (e.g., "Email" / ":")
    line_parts: list[list[str]] = []
    for ln in raw_lines:
        if not ln:
            continue
        if ln in (":", ";", ",", ".") and line_parts:
            line_parts[-1].append(ln)
        else:
            line_parts.append([ln])

    # Step 2: merge wrapped continuation lines (unclosed parens, trailing commas). Lines are collected and
    # joined once, with the open-parenthesis count carried along, so a long list is not re-read per line.
    merged_parts: list[list[str]] = []
    prev_plain = ""
    open_parens = 0
    for parts in line_parts:
        ln = "".join(parts)
        plain = html.unescape(TAG_STRIP_RE.sub("", ln)).strip()
        if (
            merged_parts
            and prev_plain not in _BULLET_MARKERS
            and prev_plain not in _SUB_BULLET_MARKERS
            and _is_continuation_line(prev_plain, plain, open_parens)
        ):
            merged_parts[-1].append(ln)
        else:
            merged_parts.append([ln])
            open_parens = 0
        prev_plain = plain
        open_parens += plain.count("(") - plain.count(")")
    return [" ".join(parts) for parts in merged_parts]


class _Blocks:
    """Paragraphs and bulleted lists, built from one line at a time."""

    def __init__(self) -> None:
        self.out: list[str] = []
        self.para_buf: list[str] = []
        self.in_ul = False
        self.in_sub_ul = False
        self.li_open = False

    def flush_para(self) -> None:
        if self.para_buf:
            self.out.append(f"<p>{'<br />'.join(self.para_buf)}</p>")
            self.para_buf.clear()

    def close_sub_ul(self) -> None:
        if self.in_sub_ul:
            self.out.append("</ul>")
            self.in_sub_ul = False

    def close_li(self) -> None:
        self.close_sub_ul()
        if self.li_open:
            self.out.append("</li>")
            self.li_open = False

    def close_ul(self) -> None:
        self.close_li()
        if self.in_ul:
            self.out.append("</ul>")
            self.in_ul = False

    def bullet(self, text: str) -> None:
        self.flush_para()
        self.close_li()
        if not self.in_ul:
            self.out.append("<ul>")
            self.in_ul = True
        self.out.append(f"<li>{text}")
        self.li_open = True

    def sub_bullet(self, text: str) -> None:
        """An item under the open one. Without one it is an ordinary item."""
        self.flush_para()
        if not self.in_ul:
            self.out.append("<ul>")
            self.in_ul = True
        elif self.li_open and not self.in_sub_ul:
            self.out.append("<ul>")
            self.in_sub_ul = True
        self.out.append(f"<li>{text}</li>")

    def line(self, text: str, plain: str) -> None:
        """A line without a bullet, which ends any list."""
        if self.in_ul:
            self.close_ul()
        # Separate heading-like label lines (ending in ":") cleanly into their own paragraph
        if plain.endswith(":") and self.para_buf:
            self.flush_para()
        self.para_buf.append(text)


def _format_br_paragraph(inner_html: str) -> str:
    if not _BR_SPLIT_RE.search(inner_html):
        return f"<p>{inner_html}</p>"
    merged = _wrapped_lines(inner_html)
    blocks = _Blocks()
    i = 0
    while i < len(merged):
        plain = html.unescape(TAG_STRIP_RE.sub("", merged[i])).strip()
        marker = plain in _BULLET_MARKERS or plain in _SUB_BULLET_MARKERS
        if marker and i + 1 < len(merged):
            add = blocks.bullet if plain in _BULLET_MARKERS else blocks.sub_bullet
            add(merged[i + 1])
            i += 2
            continue
        blocks.line(merged[i], plain)
        i += 1

    blocks.close_ul()
    blocks.flush_para()
    return "\n".join(blocks.out)


def rewrite_paragraphs(body: str) -> str:
    """Reformat each <p> block of sanitized HTML in one pass. Other tags starting with "p", like <pre>, are kept."""
    out: list[str] = []
    copied = 0
    inner_start: int | None = None
    for tag in _P_TAG_RE.finditer(body):
        if not tag.group(1):
            if inner_start is None:
                out.append(body[copied:tag.start()])
                inner_start = tag.end()
        elif inner_start is not None:
            out.append(_format_br_paragraph(body[inner_start:tag.start()]))
            copied = tag.end()
            inner_start = None
    if inner_start is None:
        out.append(body[copied:])
    else:
        out.append(f"<p>{body[inner_start:]}")
    return "".join(out)
