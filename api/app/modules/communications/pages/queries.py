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

"""The SQL behind city pages and quick links. The assistant uses it too. The rules are in ``pages``."""
from __future__ import annotations

from ....text.search_words import containing, each_word
from ....saving.writes import NOW, insert_row, insert_row_if_new, update_row
from ....db.rows import Conn, Row, returned_row

PAGE_COLS = "id, slug, title, summary, body, category, sort_order, is_public, updated_by, created_at, updated_at"
LINK_COLS = "id, label, description, url, sort_order, is_public, created_at"


# ------------------------------------------------------------------ pages


def count_pages(conn: Conn) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) AS n FROM city_pages"))["n"]


def public_pages(conn: Conn, search: str, limit: int, offset: int) -> list[Row]:
    """The pages with this text in them; with none, every page."""
    return conn.execute(
        f"SELECT {PAGE_COLS} FROM city_pages "
        "WHERE is_public = TRUE AND concat_ws(' ', title, summary, body, category) ILIKE ALL(%(q)s) "
        "ORDER BY sort_order ASC, title ASC, id ASC LIMIT %(limit)s OFFSET %(offset)s",
        {"q": each_word(search), "limit": limit, "offset": offset},
    ).fetchall()


def all_pages(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {PAGE_COLS} FROM city_pages ORDER BY sort_order ASC, title ASC").fetchall()


def latest_pages(conn: Conn, *, public_only: bool, search: str = "", limit: int) -> list[Row]:
    """The last ones added, for the assistant."""
    return conn.execute(
        "SELECT id, slug, title, summary, is_public, updated_at FROM city_pages "
        "WHERE (is_public = TRUE OR NOT %(public_only)s) "
        "AND concat_ws(' ', title, summary, slug) ILIKE ALL(%(q)s) ORDER BY id DESC LIMIT %(limit)s",
        {"public_only": public_only, "q": each_word(search), "limit": limit},
    ).fetchall()


def pages_mentioning(conn: Conn, words: list[str], *, public_only: bool, limit: int) -> list[Row]:
    """Pages with any of these words in them, for the assistant."""
    return conn.execute(
        "SELECT slug, title, summary, body FROM city_pages "
        "WHERE (is_public = TRUE OR NOT %(public_only)s) "
        "AND concat_ws(' ', title, summary, body) ILIKE ANY(%(words)s) "
        "ORDER BY sort_order ASC LIMIT %(limit)s",
        {"public_only": public_only, "words": [containing(word) for word in words], "limit": limit},
    ).fetchall()


def slug_is_taken(conn: Conn, slug: str) -> bool:
    return conn.execute("SELECT 1 FROM city_pages WHERE slug = %s", (slug,)).fetchone() is not None


def lock_page_by_slug(conn: Conn, slug: str) -> Row | None:
    return conn.execute("SELECT id, body FROM city_pages WHERE slug = %s FOR UPDATE", (slug,)).fetchone()


def lock_page(conn: Conn, page_id: int) -> Row | None:
    return conn.execute("SELECT is_public FROM city_pages WHERE id = %s FOR UPDATE", (page_id,)).fetchone()


def insert_page(conn: Conn, values: dict, returning: str = "id, slug") -> Row:
    return insert_row(conn, "city_pages", values, returning)


def insert_page_if_new(conn: Conn, values: dict) -> bool:
    """Add a page unless one has its slug. Returns whether it was added."""
    return insert_row_if_new(conn, "city_pages", "slug", values) is not None


def update_page(conn: Conn, page_id: int, changes: dict, username: str, returning: str) -> Row | None:
    changes = {**changes, "updated_by": username, "updated_at": NOW}
    return update_row(conn, "city_pages", changes, {"id": page_id}, returning)


def delete_page(conn: Conn, page_id: int) -> Row | None:
    return conn.execute("DELETE FROM city_pages WHERE id = %s RETURNING id, title, is_public", (page_id,)).fetchone()


# ------------------------------------------------------------------ quick links


def count_links(conn: Conn) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) AS n FROM city_quick_links"))["n"]


def public_links(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {LINK_COLS} FROM city_quick_links WHERE is_public = TRUE "
        "ORDER BY sort_order ASC, id ASC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def all_links(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {LINK_COLS} FROM city_quick_links ORDER BY sort_order ASC, id ASC").fetchall()


def insert_link(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_quick_links", values, LINK_COLS)


def update_link(conn: Conn, link_id: int, changes: dict) -> Row | None:
    return update_row(conn, "city_quick_links", changes, {"id": link_id}, LINK_COLS)


def delete_link(conn: Conn, link_id: int) -> Row | None:
    return conn.execute("DELETE FROM city_quick_links WHERE id = %s RETURNING id, label", (link_id,)).fetchone()
