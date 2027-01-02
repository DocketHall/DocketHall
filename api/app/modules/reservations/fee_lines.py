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
"""What rentals and programs cost, for the city's fee schedule."""
from __future__ import annotations

from ...db.rows import Conn, Row
from ...registry import is_feature_enabled
from ...registry.module_parts import FeeGroup, FeeLine
from ...values.civic_time import city_today
from . import program_queries, queries
from .booking_fees import fee_text, program_price, rental_price


def _rental(facility: Row) -> FeeLine:
    day = rental_price(facility, "daily", 0)
    by_day = f"{fee_text(day.fee_cents)} per day" if day.fee_cents else ""
    return FeeLine(
        facility["name"],
        " or ".join(part for part in (by_day, facility["hourly_fee"]) if part) or fee_text(0),
        f"And a deposit of {facility['deposit_amount']}, which is given back" if day.deposit_cents else "",
        f"/reserve/facility-{facility['id']}",
    )


def _program(program: Row) -> FeeLine:
    price = program_price(program)
    return FeeLine(program["title"], fee_text(price.fee_cents), price.how, f"/reserve/program-{program['id']}")


def fees(conn: Conn) -> list[FeeGroup]:
    groups = []
    if is_feature_enabled("reservations", "reservations"):
        groups.append(FeeGroup("Facility rentals", [_rental(f) for f in queries.active_facilities(conn)]))
    if is_feature_enabled("reservations", "programs"):
        today = city_today(conn)
        groups.append(FeeGroup("Programs", [
            _program(p) for p in program_queries.public_programs(conn, "") if (p["end_date"] or p["start_date"]) >= today
        ]))
    return groups
