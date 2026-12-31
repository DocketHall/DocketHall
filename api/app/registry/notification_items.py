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

"""Small helpers for the features that add action items to the notification bell."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from ..db.rows import Cursor, Row

# Something is urgent or it is not: every screen asks only that. A deadline alert (sla.py) has its own words.
Severity = Literal["urgent", "standard"]

# How many of one kind are read. Past it, the count is said to be "at least".
MOST_OF_A_KIND = 500  # harmless: any large number will do, and the tests set a small one


class ActionItem(TypedDict):
    """One thing that waits for a person. ``key`` names it for good, so that a resolved item stays away."""

    key: str
    category: str
    badge: str
    severity: Severity
    title: str
    detail: str
    route: str
    created_at: str


@dataclass
class Bell:
    """Who is looking at the bell, for ``BellItems`` (module_parts.py)."""

    cur: Cursor
    user: dict
    user_title: str
    is_resident: bool
    # Given an event and a permission: whether this person has it and the city's alert settings show them the event.
    shows: Callable[[str, str], bool]
    # Whether there is more waiting than was read.
    cut_short: bool = False

    def rows_waiting(self, query: str, params: tuple[Any, ...] = ()) -> list[Row]:
        """The rows of a query for one kind of item, which sets no limit of its own."""
        self.cur.execute(f"{query} LIMIT %s", (*params, MOST_OF_A_KIND + 1))
        return self.no_more_than_most(self.cur.fetchall())

    def no_more_than_most(self, rows: list[Row]) -> list[Row]:
        """These rows without what goes past the most of a kind, noting that there was more."""
        if len(rows) > MOST_OF_A_KIND:
            self.cut_short = True
        return rows[:MOST_OF_A_KIND]

    @property
    def uid(self) -> int:
        return int(self.user["id"])

    @property
    def username(self) -> str:
        return (self.user.get("username") or "").strip()


def table_exists(cur: Cursor, table_name: str) -> bool:
    cur.execute("SELECT to_regclass(%s) IS NOT NULL", (table_name,))
    row = cur.fetchone()
    return bool(row and row[0])


def permit_label(permit_number: str, property_address: str, permit_type_name: str) -> str:
    num = permit_number or "Permit"
    addr = (property_address or "").strip()
    ptype = (permit_type_name or "").strip()
    if addr:
        return f"{num} · {addr}"
    if ptype:
        return f"{num} · {ptype}"
    return num


def snippet(text: str, limit: int = 90) -> str:
    clean = " ".join((text or "").split()).strip()
    if len(clean) > limit:
        return clean[: limit - 1].rstrip() + "…"
    return clean
