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
"""What a spot costs, for the city's fee schedule and the assistant."""
from __future__ import annotations

from ...db.rows import Conn, Row
from ...registry import get_hidden_home_cards
from ...registry.module_parts import FeeGroup, FeeLine
from ...values.money import format_cents
from . import queries

_MOST_PERIODS = 30  # harmless: no city has near this many seasons at once


def price_of_spot(conn: Conn, period: Row, map_ids: list[int]) -> str:
    """A group of spots may have its own price."""
    cents = sorted({g["price_cents"] or period["price_cents"] for i in map_ids for g in queries.groups_on_map(conn, i)})
    low, high = (cents[0], cents[-1]) if cents else (period["price_cents"], period["price_cents"])
    return format_cents(low) if low == high else f"{format_cents(low)} to {format_cents(high)}"


def fees(conn: Conn) -> list[FeeGroup]:
    """Each season on sale or coming up. Its page is under Reservations, and is hidden with it."""
    if "reservations" in get_hidden_home_cards():
        return []
    shown = {m["id"] for m in queries.active_maps(conn)}
    lines = []
    for period in queries.public_periods(conn, _MOST_PERIODS, 0):
        maps = [i for i in queries.maps_of_period(conn, period["id"]) if i in shown]
        if maps:
            lines.append(FeeLine(period["name"], f"{price_of_spot(conn, period, maps)} for each spot", path=f"/reserve/{period['link_name']}"))
    return [FeeGroup("Seasonal rentals", lines)]
