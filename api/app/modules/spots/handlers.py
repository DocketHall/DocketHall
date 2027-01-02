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
from ...registry.tool_call import ToolCall, ToolResult
from . import periods, queries
from .fee_lines import price_of_spot

_MOST_PERIODS = 30  # harmless: no city has near this many seasons at once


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
            "price_per_spot": price_of_spot(conn, row, [m["id"] for m in shown]),
            "sales_open_at": season["sales_open_at"],
            "sales_close_at": season["sales_close_at"],
            "use_starts_at": season["starts_at"],
            "use_ends_at": season["ends_at"],
            "on_sale_now": season["on_sale"],
            "residents_only": season["residents_only"],
            "url": f"/reserve/{season['link_name']}",
        })
    return {"ok": True, "rentals": rentals}, None
