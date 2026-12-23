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

"""Nested lists for the HTML that PDFs are made from."""
from __future__ import annotations

MAX_LIST_DEPTH = 9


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
