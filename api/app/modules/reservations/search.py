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

"""Facilities for rent and programs open to the public, in the public search."""
from __future__ import annotations

from ...registry import is_feature_enabled
from ...rows import Conn
from ...search_words import has_every_word
from . import program_queries, queries


def _hit(label: str, title: str, subtitle: str, slug: str) -> dict:
    return {"module_id": "reservations", "module_label": label, "title": title, "subtitle": subtitle, "tab": "reserve", "slug": slug}


def search(conn: Conn, like: str) -> list[dict]:
    """Where every word typed is in the name or the description."""
    words = like[1:-1]
    results: list[dict] = []
    if is_feature_enabled("reservations", "reservations"):
        results += [
            _hit("Rental", f["name"], f["description"] or "", f"facility-{f['id']}")
            for f in queries.active_facilities(conn)
            if has_every_word(f"{f['name']} {f['description']}", words)
        ]
    if is_feature_enabled("reservations", "programs"):
        results += [
            _hit("Program", p["title"], p["description"] or p["category"] or "", f"program-{p['id']}")
            for p in program_queries.public_programs(conn, "")
            if has_every_word(f"{p['title']} {p['category']} {p['description']}", words)
        ]
    return results[:8]
