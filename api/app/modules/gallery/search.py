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

"""Public photo albums in the public search, found by their own words or by their photos'."""
from ...civic_time import CITY_TODAY_SQL
from ...rows import Conn
from ...search_words import each_word


def search(conn: Conn, like: str) -> list[dict]:
    """Where every word typed is in the album's title or description, or in one showing photo's title or caption."""
    words = each_word(like)
    return [
        {
            "module_id": "gallery",
            "module_label": "Photo Album",
            "id": r["id"],
            "title": r["title"],
            "subtitle": r["description"],
            "tab": "gallery",
            "slug": r["slug"],
        }
        for r in conn.execute(
            "SELECT a.id, a.slug, a.title, a.description FROM photo_albums a "
            "WHERE a.is_public = TRUE AND (concat_ws(' ', a.title, a.description) ILIKE ALL(%s) OR EXISTS ("
            "  SELECT 1 FROM photo_items p WHERE p.album_id = a.id AND p.is_published = TRUE AND p.publish_at <= now() "
            f"  AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
            "  AND concat_ws(' ', p.title, p.caption) ILIKE ALL(%s))) "
            "ORDER BY a.sort_order ASC, a.id DESC LIMIT 6",
            (words, words),
        ).fetchall()
    ]
