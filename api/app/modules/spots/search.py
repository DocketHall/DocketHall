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

"""Spot rentals in the public search: each rental page, found by its name or by what its diagrams are of."""
from __future__ import annotations

from datetime import datetime, UTC

from ...registry import get_hidden_home_cards
from ...rows import Conn, Row
from ...search_words import has_every_word
from . import periods, queries

_MOST_PERIODS = 100  # harmless: no city has near this many seasons at once


def search(conn: Conn, like: str) -> list[dict]:
    """The rentals on sale or coming up, where every word typed is in the name or in a diagram's name or description."""
    if "reservations" in get_hidden_home_cards():
        return []
    words = like[1:-1]
    maps = {m["id"]: m for m in queries.active_maps(conn)}
    pages: dict[str, list[tuple[Row, list]]] = {}
    for row in queries.public_periods(conn, _MOST_PERIODS, 0):
        covered = [maps[i] for i in queries.maps_of_period(conn, row["id"]) if i in maps]
        if covered:
            pages.setdefault(row["link_name"], []).append((row, covered))
    results: list[dict] = []
    now = datetime.now(UTC)
    for slug, seasons in pages.items():
        # The page shows the season on sale, else the next one.
        row, covered = next((s for s in seasons if periods.is_on_sale(s[0], now)), seasons[0])
        about = " ".join(dict.fromkeys(m["description"] or m["name"] for m in covered))
        if not has_every_word(f"{row['name']} {about} {' '.join(m['name'] for m in covered)}", words):
            continue
        results.append({
            "module_id": "spots",
            "module_label": "Rental",
            "title": row["name"],
            "subtitle": about,
            "tab": "reserve",
            "slug": slug,
        })
    return results
