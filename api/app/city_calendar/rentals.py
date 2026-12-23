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

"""Facility and reservation queries, shared by the screens and the assistant.

Callers check permission and input, and write their own audit entry.
"""
from __future__ import annotations

import secrets

from ..writes import insert_row, update_row
from ..rows import Conn, Row, require_row


def insert_facility(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "reservable_facilities", values, returning)


def insert_reservation(conn: Conn, values: dict, returning: str = "id") -> Row:
    """Insert under a temporary number; `number_reservation` then gives the permanent one."""
    return insert_row(conn, "facility_reservations", values, returning)


def number_reservation(conn: Conn, reservation_id: int, year: int, returning: str = "reservation_number") -> Row:
    number = f"RES-{year}-{reservation_id:04d}-{secrets.token_hex(4).upper()}"
    return require_row(update_row(conn, "facility_reservations", {"reservation_number": number}, {"id": reservation_id}, returning))
