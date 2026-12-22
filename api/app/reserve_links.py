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

LINK_NAME_MAX = 80
_LINK_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# /reserve/facility-3-... and /reserve/program-7-... are taken by those two kinds.
_RESERVED = re.compile(r"(facility|program)(-[0-9]+(-|$)|$)")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:LINK_NAME_MAX].rstrip("-")


def is_link_name(value: str) -> bool:
    return len(value) <= LINK_NAME_MAX and bool(_LINK_NAME.fullmatch(value)) and not _RESERVED.match(value)


def default_link_name(period_name: str) -> str:
    """A link name from a period's name, without the year, so next year's copy can share it."""
    slug = slugify(re.sub(r"\b(19|20)[0-9]{2}\b", " ", period_name or "")) or "spots"
    return slug if is_link_name(slug) else slugify(f"rent-{slug}")


def _item_path(kind: str, item_id: int | None, name: str) -> str:
    if not item_id:
        return "/reserve"
    slug = slugify(name)
    return f"/reserve/{kind}-{item_id}" + (f"-{slug}" if slug else "")


def facility_path(facility_id: int | None, name: str) -> str:
    return _item_path("facility", facility_id, name)


def program_path(program_id: int | None, title: str) -> str:
    return _item_path("program", program_id, title)


def reservation_page(conn, reservation_id: int) -> str:
    row = conn.execute(
        "SELECT facility_id, facility_name FROM facility_reservations WHERE id = %s", (reservation_id,)
    ).fetchone()
    return facility_path(row[0], row[1]) if row else "/reserve"


def registration_page(conn, registration_id: int) -> str:
    row = conn.execute(
        "SELECT p.id, p.title FROM program_registrations r "
        "JOIN recreation_programs p ON p.id = r.program_id WHERE r.id = %s",
        (registration_id,),
    ).fetchone()
    return program_path(row[0], row[1]) if row else "/reserve"


def spot_order_page(conn, order_id: int) -> str:
    row = conn.execute(
        "SELECT p.link_name, p.name FROM spot_orders o JOIN spot_periods p ON p.id = o.period_id WHERE o.id = %s",
        (order_id,),
    ).fetchone()
    return f"/reserve/{row[0] or default_link_name(row[1])}" if row else "/reserve"
