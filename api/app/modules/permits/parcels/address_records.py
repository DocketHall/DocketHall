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
"""The addresses that Permits offers the other modules (``offers.py``)."""
from __future__ import annotations

from ....registry.offers import AddressRecord, AddressRecords
from ....db.rows import Conn


def _by_house_number(conn: Conn, numbers: list[str]) -> list[AddressRecord]:
    rows = conn.execute(
        "SELECT address, owner_name FROM permit_parcels "
        "WHERE lower(split_part(ltrim(address), ' ', 1)) = ANY(%s) ORDER BY id LIMIT 1000",
        (numbers,),
    ).fetchall()
    return [AddressRecord(row["address"], row["owner_name"], "Property record") for row in rows]


ADDRESS_RECORDS = AddressRecords(by_house_number=_by_house_number)
