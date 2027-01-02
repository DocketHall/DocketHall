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
"""The text of an uploaded PDF, which is kept as one text with a form feed between two pages.

A search reads the form feed as a space. Texts that were saved before this have none, so their pages are not known.
"""
from __future__ import annotations

from collections.abc import Iterable

MOST_TEXT = 500_000


def joined(pages: Iterable[str]) -> str:
    """One text of these pages. Pages without words at the end are left out, so the text of an empty scan is empty."""
    return "\f".join(page.replace("\x00", "").replace("\f", " ").strip() for page in pages).rstrip()[:MOST_TEXT]


def with_pages(text: str, pages: dict[int, str]) -> str:
    """The text with these pages, counted from 1, in place of what it has for them."""
    kept = text.split("\f")
    kept += [""] * (max(pages, default=0) - len(kept))
    return joined(pages.get(number, page) for number, page in enumerate(kept, start=1))
