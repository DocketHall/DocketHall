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


"""What the calendar adds to the public search."""
from ...db.rows import Conn
from ...text.search_words import each_word
from ...values.dates import in_words


def search(conn: Conn, words: str) -> list[dict]:
    """Public calendar events."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT title, event_date, location FROM calendar_events "
        "WHERE is_public = TRUE AND concat_ws(' ', title, description, location) ILIKE ALL(%s) "
        "ORDER BY event_date DESC LIMIT 5",
        (each_word(words),),
    ).fetchall():
        results.append({
            "module_id": "calendar",
            "module_label": "Calendar",
            "title": r["title"],
            "subtitle": " · ".join(x for x in (in_words(r["event_date"]), r["location"]) if x),
            "tab": "calendar",
            "slug": r["event_date"].isoformat(),
        })
    return results
