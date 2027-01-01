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

"""The one way a list is paged.

A list takes ``limit`` and ``offset`` and answers with its rows as before. The ``X-Has-More`` header
says whether rows were left out; when they were, ``X-Next-Offset`` is where the next page starts.
Query for ``limit + 1`` rows and pass them to ``cut_page``. The web app loads whole lists with
``fetchAllPages``, whose page size is ``PAGE_SIZE``.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Query, Response

PAGE_SIZE = 500

Limit = Annotated[int, Query(ge=1, le=PAGE_SIZE)]
Offset = Annotated[int, Query(ge=0)]
# What is typed into any search box. The boxes stop at the same length: web/src/core/searchWords.ts.
SEARCH_LENGTH = 200
Search = Annotated[str, Query(max_length=SEARCH_LENGTH)]


def cut_page[T](response: Response, rows: list[T], limit: int, offset: int) -> list[T]:
    """The rows of this page, saying in the headers whether there are more."""
    _say_more(response, len(rows) > limit, limit, offset)
    return rows[:limit]


def cut_pages(response: Response, lists: dict[str, list], limit: int, offset: int) -> dict[str, list]:
    """``cut_page`` for an answer holding several lists. One offset pages them all, so there is more while any has more."""
    _say_more(response, any(len(rows) > limit for rows in lists.values()), limit, offset)
    return {name: rows[:limit] for name, rows in lists.items()}


def _say_more(response: Response, more: bool, limit: int, offset: int) -> None:
    response.headers["X-Has-More"] = "true" if more else "false"
    if more:
        response.headers["X-Next-Offset"] = str(offset + limit)
