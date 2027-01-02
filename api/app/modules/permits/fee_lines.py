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
"""What permits cost, for the city's fee schedule."""
from __future__ import annotations

from ...db.rows import Conn
from ...registry.module_parts import FeeGroup, FeeLine
from .catalog.reading import load_catalog


def fees(conn: Conn) -> list[FeeGroup]:
    """Each item that is open for application. A permit that comes with something bought is priced there."""
    catalog = load_catalog(conn, active_only=True)
    return [
        FeeGroup(kind["name"], [
            FeeLine(item["name"], item["apply_fee_text"], path=f"/permits/{item['id']}")
            for item in catalog["uses"] if item["permit_type_id"] == kind["id"]
        ])
        for kind in catalog["types"] if not kind["comes_with_purchase"]
    ]
