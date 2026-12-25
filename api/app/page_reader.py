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

"""Reads the title, text and links of a web page."""
from html.parser import HTMLParser

_MAX_PAGE_LINKS = 2000
_SKIPPED_ELEMENTS = frozenset({"script", "style", "noscript", "svg", "nav", "footer"})


class PageReader(HTMLParser):
    """One pass over a page: its title, its text, and its links.

    An element is left out, or counts as the title or main part, only if it is closed, so a page
    with a missing end tag keeps its text.
    """

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.links: list[tuple[str, str]] = []  # (href, link text)
        self._parts: list[str] = []
        self._skipping: tuple[str, int] | None = None  # the open element, and where its text starts
        self._title_start: int | None = None
        self._link: tuple[str, int] | None = None  # the open link's href, and where its text starts
        self._main_start: int | None = None  # positions in links
        self._main_end: int | None = None

    @property
    def text(self) -> str:
        return " ".join("".join(self._parts).split())

    @property
    def main_links(self) -> list[tuple[str, str]]:
        return self.links if self._main_end is None else self.links[self._main_start:self._main_end]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._parts.append(" ")
        if tag in _SKIPPED_ELEMENTS and self._skipping is None:
            self._skipping = (tag, len(self._parts))
        elif tag == "title" and not self.title:
            self._title_start = len(self._parts)
        elif tag == "main" and self._main_start is None:
            self._main_start = len(self.links)
        elif tag == "a":
            self._end_link()
            href = (dict(attrs).get("href") or "").strip()
            if href and "#" not in href:
                self._link = (href, len(self._parts))

    def handle_endtag(self, tag: str) -> None:
        if tag == "title" and self._title_start is not None:
            self.title = " ".join("".join(self._parts[self._title_start:]).split())
            self._title_start = None
        elif tag == "main" and self._main_start is not None and self._main_end is None:
            self._end_link()
            self._main_end = len(self.links)
        elif tag == "a":
            self._end_link()
        if self._skipping and tag == self._skipping[0]:
            del self._parts[self._skipping[1]:]
            self._skipping = None
        self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def _end_link(self) -> None:
        if self._link and len(self.links) < _MAX_PAGE_LINKS:
            href, start = self._link
            self.links.append((href, "".join(self._parts[start:]).strip()))
        self._link = None
