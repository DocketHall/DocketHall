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

"""Bill inserts shared by the billing screen and the assistant."""
from __future__ import annotations

from collections.abc import Callable

from ..writes import insert_row, update_row
from ..rows import Conn, Row, require_row


def insert_bill(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "municipal_bills", values, returning)


def insert_numbered_bill(conn: Conn, values: dict, number_for: Callable[[int], str], returning: str = "id, reference_number") -> Row:
    """Insert under the temporary `reference_number` in `values`, then number the bill from its ID."""
    bill_id = insert_bill(conn, values)["id"]
    return require_row(update_row(conn, "municipal_bills", {"reference_number": number_for(bill_id)}, {"id": bill_id}, returning))
