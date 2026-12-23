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


