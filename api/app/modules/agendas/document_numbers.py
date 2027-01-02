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
"""The next number for an ordinance or a resolution, such as 2026-14 after 2026-13.

It is only offered. Staff may type another, and the next one then follows that.
"""
from __future__ import annotations

import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from ...db import pool
from ...db.rows import Conn
from ...values.civic_time import city_today
from .helpers import get_staff_user
from .staff_answers import NextNumberOut

router = APIRouter()

Numbered = Literal["ordinance", "resolution"]
# 2026-14, or with letters before it: ORD-2026-14. Not 2026-06-02, the second one of a June.
_NUMBER = re.compile(r"(\D*)(\d{4})-(\d{1,4})")
_KIND = re.compile(r"ordinance|resolution", re.IGNORECASE)


def next_number(used: list[str], year: int) -> str:
    """One more than the highest of the year, written like it. The first of a year is written like the latest of an earlier one."""
    found = [(int(m[2]), int(m[3]), m[1], len(m[3])) for m in map(_NUMBER.fullmatch, used) if m and int(m[2]) <= year]
    last_year, last, letters, digits = max(found, default=(year, 0, "", 2))
    return f"{letters}{year}-{(last if last_year == year else 0) + 1:0{digits}}"


def _may_be(title: str, kind: Numbered) -> bool:
    """By the first of the two words in the title: a resolution may be about an ordinance.

    A title with neither counts for both. A number may then be skipped, but none is given twice.
    """
    named = _KIND.search(title)
    return not named or named[0].lower() == kind


def _used(conn: Conn, kind: Numbered) -> list[str]:
    rows = conn.execute("SELECT TRIM(ordinance_number) AS number, title FROM agenda_items WHERE ordinance_number <> ''").fetchall()
    used = [row["number"] for row in rows if _may_be(row["title"], kind)]
    if kind == "ordinance":
        used += [row["number"] for row in conn.execute("SELECT TRIM(number) AS number FROM agenda_ordinances").fetchall()]
    return used


@router.get("/next-number", response_model=NextNumberOut)
def get_next_number(kind: Numbered, year: Annotated[int | None, Query(ge=1900, le=2999)] = None, _: dict = Depends(get_staff_user)):
    """``year`` is that of the meeting. Without it, this year."""
    with pool.connection() as conn:
        return {"number": next_number(_used(conn, kind), year or city_today(conn).year)}
