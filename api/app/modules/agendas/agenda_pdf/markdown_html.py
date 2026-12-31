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

"""Convert Markdown (.md) agenda attachments into safe, semantic HTML for PDF/UA rendering."""
from __future__ import annotations

import html
import re

from ....pdf.lists import NestedLists

_MAX_TEXT_CHARS = 300_000
_MAX_TEXT_LINES = 10_000
_SHORTENED_NOTE = "(Shortened here. Open the original attachment to read all of it.)"

# None of these may try a line again from each of its characters, because anybody can have a file drawn while they wait.
_HEADING_RE = re.compile(r"^(#{1,6})\s+(\S.*)$")
_HR_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")
_FENCE_RE = re.compile(r"^\s*```")
_QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")
_LIST_RE = re.compile(r"^(\s*)(?:([-*+])|(\d{1,3}[.)]))\s+(\S.*)$")

_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
# An address may hold brackets in pairs. It holds no NUL, which stands for a piece that is already HTML.
_LINK_RE = re.compile(r"\[([^\[\]]+)\]\(((?:[^()\s\x00]|\([^()\s\x00]*\))+)\)")
_SET_ASIDE_RE = re.compile(r"\x00(\d+)\x00")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)|(?<!\w)_([^_\n]+)_(?!\w)")


def _safe_href(raw_url: str) -> str | None:
    url = raw_url.strip()
    if url.lower().startswith(("http://", "https://", "mailto:")):
        return html.escape(url, quote=True)
    return None


def _inline_md(text: str) -> str:
    """Escape text without NULs and apply inline Markdown (code spans, safe links, bold, italic)."""
    placeholders: list[str] = []

    def stash(fragment: str) -> str:
        idx = len(placeholders)
        placeholders.append(fragment)
        return f"\x00{idx}\x00"

    escaped = html.escape(text, quote=True)
    escaped = _CODE_SPAN_RE.sub(lambda m: stash(f"<code>{m.group(1)}</code>"), escaped)

    def _replace_link(m: re.Match[str]) -> str:
        label, url = m.group(1), html.unescape(m.group(2))
        href = _safe_href(url)
        return label if href is None else stash(f'<a href="{href}">{label}</a>')

    escaped = _LINK_RE.sub(_replace_link, escaped)
    escaped = _BOLD_RE.sub(lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", escaped)
    escaped = _ITALIC_RE.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", escaped)

    def put_back(text: str) -> str:
        # A link's words can hold a code span, which was set aside before the link was.
        return _SET_ASIDE_RE.sub(lambda m: put_back(placeholders[int(m.group(1))]), text)

    return put_back(escaped)


def _heading_words(raw: str) -> str:
    """A heading without the number signs that may close it."""
    words = raw.rstrip()
    return words.rstrip("#").rstrip() or words


class _MarkdownRenderer:
    """Line-by-line converter keeping heading hierarchy valid without skipping levels."""

    def __init__(self, base_level: int) -> None:
        self.base_level = base_level
        self.out: list[str] = []
        self.lists = NestedLists(self.out)
        self.para_lines: list[str] = []
        self.quote_lines: list[str] = []
        self.code_lines: list[str] = []
        self.in_code = False
        self.last_heading: int | None = None

    def _flush_para(self) -> None:
        if self.para_lines:
            self.out.append("<p>" + "<br/>".join(_inline_md(ln) for ln in self.para_lines) + "</p>")
            self.para_lines.clear()

    def _flush_quote(self) -> None:
        if self.quote_lines:
            self.out.append("<blockquote><p>" + "<br/>".join(_inline_md(ln) for ln in self.quote_lines) + "</p></blockquote>")
            self.quote_lines.clear()

    def _close_blocks(self) -> None:
        self._flush_para()
        self._flush_quote()
        self.lists.close()

    def _toggle_fence(self) -> None:
        self._close_blocks()
        if self.in_code:
            self.out.append("<pre><code>" + html.escape("\n".join(self.code_lines)) + "</code></pre>")
            self.code_lines.clear()
        self.in_code = not self.in_code

    def _add_heading(self, hashes: str, raw_title: str) -> None:
        self._close_blocks()
        target = min(6, self.base_level + len(hashes) - 1)
        level = self.base_level if self.last_heading is None else min(target, self.last_heading + 1, 6)
        self.last_heading = level
        self.out.append(f"<h{level}>{_inline_md(raw_title)}</h{level}>")

    def _add_list_item(self, raw_line: str, match: re.Match[str]) -> None:
        self._flush_para()
        self._flush_quote()
        indent, bullet, _num, words = match.groups()
        depth = min(len(indent.expandtabs(4)) // 2, 3)
        self.lists.add(depth, "ul" if bullet else "ol", _inline_md(words if bullet else raw_line.strip()))

    def feed(self, raw_line: str) -> None:
        if _FENCE_RE.match(raw_line):
            self._toggle_fence()
            return
        if self.in_code:
            self.code_lines.append(raw_line)
            return
        if heading := _HEADING_RE.match(raw_line):
            self._add_heading(heading.group(1), _heading_words(heading.group(2)))
            return
        if _HR_RE.match(raw_line):
            self._close_blocks()
            self.out.append("<hr />")
            return
        if quote := _QUOTE_RE.match(raw_line):
            self._flush_para()
            self.lists.close()
            self.quote_lines.append(quote.group(1).strip())
            return
        self._flush_quote()
        if item := _LIST_RE.match(raw_line):
            self._add_list_item(raw_line, item)
            return
        if not raw_line.strip():
            self._flush_para()
            self.lists.close()
            return
        if self.lists.stack and raw_line[0].isspace():
            self.out.append(f"<br/>{_inline_md(raw_line.strip())}")
            return
        self.lists.close()
        self.para_lines.append(raw_line.strip())

    def finish(self, *, truncated: bool) -> str:
        if self.in_code and self.code_lines:
            self.out.append("<pre><code>" + html.escape("\n".join(self.code_lines)) + "</code></pre>")
        self._close_blocks()
        if truncated:
            self.out.append(f"<p>{html.escape(_SHORTENED_NOTE)}</p>")
        return "\n".join(self.out) or "<p>(Empty text attachment)</p>"


def render_markdown_body_html(data: bytes, *, heading_tag: str = "h2") -> str:
    """Render Markdown bytes to semantic HTML with clamped heading levels that never skip."""
    base_level = int(heading_tag[1]) if heading_tag in ("h2", "h3", "h4") else 2
    text = data.decode("utf-8", errors="replace").replace("\x00", "\ufffd")
    truncated = len(text) > _MAX_TEXT_CHARS
    if truncated:
        text = text[:_MAX_TEXT_CHARS]
    lines = text.splitlines()
    if len(lines) > _MAX_TEXT_LINES:
        lines = lines[:_MAX_TEXT_LINES]
        truncated = True
    renderer = _MarkdownRenderer(base_level)
    for raw_line in lines:
        renderer.feed(raw_line)
    return renderer.finish(truncated=truncated)
