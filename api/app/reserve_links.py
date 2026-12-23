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

"""Addresses of the public reservation pages, for emails and payment returns.

web/src/core/reservePaths.js builds the same addresses.
"""
from __future__ import annotations

import re

from .slugs import slugify
from .rows import Conn

LINK_NAME_MAX = 80
_LINK_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# /reserve/facility-3-... and /reserve/program-7-... are taken by those two kinds.
_RESERVED = re.compile(r"(facility|program)(-[0-9]+(-|$)|$)")


def is_link_name(value: str) -> bool:
    return len(value) <= LINK_NAME_MAX and bool(_LINK_NAME.fullmatch(value)) and not _RESERVED.match(value)


def _without_year(period_name: str) -> str:
    return re.sub(r"\b(19|20)[0-9]{2}\b", " ", period_name or "")


def _link_from(period_name: str, to_slug) -> str:
    slug = to_slug(_without_year(period_name)) or "spots"
    return slug if is_link_name(slug) else to_slug(f"rent-{slug}")


def default_link_name(period_name: str) -> str:
    """A link name from a period's name, without the year, so next year's copy can share it."""
    return _link_from(period_name, lambda text: slugify(text, max_len=LINK_NAME_MAX))


def _first_link_rule(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:LINK_NAME_MAX].rstrip("-")


def period_link_name(link_name: str, period_name: str) -> str:
    """The address of a saved period.

    Periods saved before link names were stored have none. Their address is printed on
    notices and in emails, so it is still made the way it was then: do not change that rule.
    """
    return link_name or _link_from(period_name, _first_link_rule)


def new_link_name(conn: Conn, period_name: str) -> str:
    """The link name for a new period: an earlier season's, if it has the same name."""
    before = period_link_name("", period_name)
    link = default_link_name(period_name)
    if before != link:
        season = " ".join(_without_year(period_name).lower().split())
        for r in conn.execute("SELECT link_name, name FROM spot_periods").fetchall():
            stored, name = r["link_name"], r["name"]
            if period_link_name(stored, name) == before and " ".join(_without_year(name).lower().split()) == season:
                return before
    return link


def _item_path(kind: str, item_id: int | None, name: str) -> str:
    if not item_id:
        return "/reserve"
    slug = slugify(name, max_len=LINK_NAME_MAX, tag_lost=False)
    return f"/reserve/{kind}-{item_id}" + (f"-{slug}" if slug else "")


def facility_path(facility_id: int | None, name: str) -> str:
    return _item_path("facility", facility_id, name)


def program_path(program_id: int | None, title: str) -> str:
    return _item_path("program", program_id, title)


def reservation_page(conn: Conn, reservation_id: int) -> str:
    row = conn.execute(
        "SELECT facility_id, facility_name FROM facility_reservations WHERE id = %s", (reservation_id,)
    ).fetchone()
    return facility_path(row["facility_id"], row["facility_name"]) if row else "/reserve"


def registration_page(conn: Conn, registration_id: int) -> str:
    row = conn.execute(
        "SELECT p.id, p.title FROM program_registrations r "
        "JOIN recreation_programs p ON p.id = r.program_id WHERE r.id = %s",
        (registration_id,),
    ).fetchone()
    return program_path(row["id"], row["title"]) if row else "/reserve"


def spot_order_page(conn: Conn, order_id: int) -> str:
    row = conn.execute(
        "SELECT p.link_name, p.name FROM spot_orders o JOIN spot_periods p ON p.id = o.period_id WHERE o.id = %s",
        (order_id,),
    ).fetchone()
    return f"/reserve/{period_link_name(*row)}" if row else "/reserve"
