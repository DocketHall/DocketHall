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


"""What the city code adds to the public search."""
from ..codification.published import VISIBLE_SECTIONS_CTE
from ..rows import Conn


def search(conn: Conn, like: str) -> list[dict]:
    """Published code sections."""
    results: list[dict] = []
    for r in conn.execute(
        f"{VISIBLE_SECTIONS_CTE}"
        "SELECT section_number, title FROM vis "
        "WHERE (section_number ILIKE %s OR title ILIKE %s OR body ILIKE %s) "
        "ORDER BY sort_order ASC, section_number ASC LIMIT 6",
        (like, like, like),
    ).fetchall():
        results.append({
            "module_id": "codification",
            "module_label": "City Code",
            "title": f"§ {r['section_number']} — {r['title']}",
            "subtitle": "Municipal Code Section",
            "tab": "codification",
            "slug": str(r["section_number"]),
        })
    return results
