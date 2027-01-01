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

"""What the assistant's tools for this module do. ``tools.py`` says who may use each."""
from __future__ import annotations

from ...values.civic_time import city_timezone
from ...values.money import format_cents
from ...db.rows import Conn, Row
from ...registry.tool_call import ToolCall, ToolResult
from . import periods, queries

_MOST_PERIODS = 30  # harmless: no city has near this many seasons at once


def _price(conn: Conn, period: Row, map_ids: list[int]) -> str:
    """What a spot costs. A group of spots may have its own price."""
    cents = sorted({g["price_cents"] or period["price_cents"] for i in map_ids for g in queries.groups_on_map(conn, i)})
    low, high = (cents[0], cents[-1]) if cents else (period["price_cents"], period["price_cents"])
    return format_cents(low) if low == high else f"{format_cents(low)} to {format_cents(high)}"


def list_spot_rentals_tool(call: ToolCall) -> ToolResult:
    """What the public rental pages show of each season on sale or coming up. Nothing about buyers or spots held."""
    conn = call.conn
    tz = city_timezone(conn)
    maps = {m["id"]: m for m in queries.active_maps(conn)}
    rentals = []
    for row in queries.public_periods(conn, _MOST_PERIODS, 0):
        season = periods.period_dict(conn, row, tz)
        shown = [maps[i] for i in season["map_ids"] if i in maps]
        if not shown:
            continue
        rentals.append({
            "name": season["name"],
            "what": [{"name": m["name"], "description": m["description"]} for m in shown],
            "price_per_spot": _price(conn, row, [m["id"] for m in shown]),
            "sales_open_at": season["sales_open_at"],
            "sales_close_at": season["sales_close_at"],
            "use_starts_at": season["starts_at"],
            "use_ends_at": season["ends_at"],
            "on_sale_now": season["on_sale"],
            "residents_only": season["residents_only"],
            "url": f"/reserve/{season['link_name']}",
        })
    return {"ok": True, "rentals": rentals}, None
