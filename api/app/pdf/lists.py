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

"""Lists for the HTML that PDFs are made from."""
from __future__ import annotations

import html
import re

MAX_LIST_DEPTH = 9

# A bullet, "1." or "1)", "a)" or "(a)", then a space. A capital letter is left alone: it is often somebody's initial.
_ITEM_RE = re.compile(r"^(\s*)(?:([-*\u2022\u25e6])|(?:\d{1,3}[.)]|[a-z]\)|\((?:\d{1,3}|[a-z])\)))\s+(\S.*)$")


def has_typed_list(text: object) -> bool:
    return any(_ITEM_RE.match(line) for line in str(text or "").splitlines())


def typed_html(text: object, *, label: str = "", cls: str = "") -> str:
    """Text that somebody typed, keeping its paragraphs, lines and lists. Numbers stay as they were typed.

    A ``label`` leads the first paragraph, or stands above a list.
    """
    attr = f' class="{cls}"' if cls else ""
    out: list[str] = []
    lists = NestedLists(out)
    lead = f"<strong>{html.escape(label)}:</strong>" if label else ""
    lines: list[str] = []

    def end_paragraph() -> None:
        nonlocal lead
        if lines:
            words = "<br/>".join(lines)
            out.append(f"<p{attr}>{lead} {words}</p>" if lead else f"<p{attr}>{words}</p>")
            lines.clear()
            lead = ""

    for line in str(text or "").splitlines():
        item = _ITEM_RE.match(line)
        if item:
            end_paragraph()
            if lead:
                out.append(f"<p{attr}>{lead}</p>")
                lead = ""
            indent, bullet, words = item.groups()
            depth = min(len(indent.expandtabs(4)) // 2, 3)
            lists.add(depth, "ul" if bullet else "ol", html.escape(words if bullet else line.strip()))
        elif not line.strip():
            end_paragraph()
            lists.close()
        elif lists.stack and line[0].isspace():  # the rest of the item above
            out.append(f"<br/>{html.escape(line.strip())}")
        else:
            lists.close()
            lines.append(html.escape(line.strip()))
    end_paragraph()
    lists.close()
    return "".join(out)


class NestedLists:
    """Nested <ul>/<ol> built from a flat run of (depth, kind, html) entries."""

    def __init__(self, out: list[str]) -> None:
        self.out = out
        self.stack: list[tuple[int, str]] = []

    def add(self, depth: int, kind: str, content: str) -> None:
        depth = min(depth, MAX_LIST_DEPTH)
        while self.stack and self.stack[-1][0] > depth:
            self._pop()
        if self.stack and self.stack[-1][0] == depth:
            if self.stack[-1][1] != kind:
                self._pop()
            else:
                self.out.append("</li>")
        if not self.stack or self.stack[-1][0] < depth:
            style = ' style="list-style-type:none"' if kind == "ol" else ""
            self.out.append(f"<{kind}{style}>")
            self.stack.append((depth, kind))
        self.out.append(f"<li>{content}")

    def _pop(self) -> None:
        self.out.append(f"</li></{self.stack.pop()[1]}>")

    def close(self) -> None:
        while self.stack:
            self._pop()
