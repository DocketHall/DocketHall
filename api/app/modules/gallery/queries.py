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

"""The SQL behind the photo gallery. The rules are in routes and public_routes."""
from __future__ import annotations

from datetime import date, datetime

from psycopg import sql

from ...values.slugs import is_id
from ...db.rows import Conn, Row, returned_row
from ...saving.writes import insert_row
from ...text.search_words import each_word
from .records import ALBUM_COLS, ALBUM_COLS_A, PHOTO_COLS, PHOTO_ON_SHOW

# ------------------------------------------------------------------ albums


def albums(conn: Conn) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT {}, COUNT(p.id) AS photo_count, MIN(p.id) AS first_photo_id "
            "FROM photo_albums a "
            "LEFT JOIN photo_items p ON p.album_id = a.id "
            "GROUP BY a.id "
            "ORDER BY a.sort_order ASC, a.id DESC"
        ).format(sql.SQL(ALBUM_COLS_A))
    ).fetchall()


def album_with_slug(conn: Conn, slug: str) -> int | None:
    row = conn.execute("SELECT id FROM photo_albums WHERE slug = %s", (slug,)).fetchone()
    return row["id"] if row else None


def album(conn: Conn, album_id: int) -> Row | None:
    return conn.execute("SELECT id, title, cover_photo_id FROM photo_albums WHERE id = %s", (album_id,)).fetchone()


def album_title(conn: Conn, album_id: int) -> str:
    row = conn.execute("SELECT title FROM photo_albums WHERE id = %s", (album_id,)).fetchone()
    return row["title"] if row else ""


def insert_album(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "photo_albums", values, returning=ALBUM_COLS)


def lock_album_to_edit(conn: Conn, album_id: int) -> Row | None:
    return conn.execute("SELECT is_public FROM photo_albums WHERE id = %s FOR UPDATE", (album_id,)).fetchone()


def lock_album_to_add_photo(conn: Conn, album_id: int) -> Row | None:
    return conn.execute("SELECT id, cover_photo_id FROM photo_albums WHERE id = %s FOR UPDATE", (album_id,)).fetchone()


def lock_album_to_delete(conn: Conn, album_id: int) -> bool:
    return conn.execute("SELECT title FROM photo_albums WHERE id = %s FOR UPDATE", (album_id,)).fetchone() is not None


def change_album(
    conn: Conn, album_id: int, *, title: str | None, description: str | None, set_cover: bool, cover_photo_id: int | None,
    sort_order: int | None, is_public: bool | None, allow_likes: bool | None,
) -> Row:
    """None keeps what is there, but the cover changes, also to none, with ``set_cover``. Lock the album first."""
    return returned_row(conn.execute(
        sql.SQL(
            "UPDATE photo_albums SET "
            "title = COALESCE(%s, title), "
            "description = COALESCE(%s, description), "
            "cover_photo_id = CASE WHEN %s THEN %s ELSE cover_photo_id END, "
            "sort_order = COALESCE(%s, sort_order), "
            "is_public = COALESCE(%s, is_public), "
            "allow_likes = COALESCE(%s, allow_likes), "
            "updated_at = now() "
            "WHERE id = %s RETURNING {}"
        ).format(sql.SQL(ALBUM_COLS)),
        (title, description, set_cover, cover_photo_id, sort_order, is_public, allow_likes, album_id),
    ))


def set_cover(conn: Conn, album_id: int, photo_id: int) -> None:
    conn.execute("UPDATE photo_albums SET cover_photo_id = %s, updated_at = now() WHERE id = %s", (photo_id, album_id))


def clear_cover(conn: Conn, album_id: int, photo_id: int) -> None:
    """Leave the album without a cover, if this photo was its cover."""
    conn.execute(
        "UPDATE photo_albums SET cover_photo_id = NULL WHERE id = %s AND cover_photo_id = %s",
        (album_id, photo_id),
    )


def delete_album(conn: Conn, album_id: int) -> Row | None:
    return conn.execute("DELETE FROM photo_albums WHERE id = %s RETURNING title", (album_id,)).fetchone()


# ------------------------------------------------------------------ photos


def photos(conn: Conn, *, album_id: int | None, words: str, public_only: bool, limit: int, offset: int) -> list[Row]:
    """Photos of one album or of all, with the title of the album. ``words`` may be ""."""
    clauses = ["1=1"]
    if public_only:
        clauses.append(
            f"a.is_public AND {PHOTO_ON_SHOW}"
        )
    params: list = []
    if album_id is not None:
        clauses.append("p.album_id = %s")
        params.append(album_id)
    if words.strip():
        clauses.append("concat_ws(' ', p.title, p.alt_text, p.caption, a.title) ILIKE ALL(%s)")
        params.append(each_word(words))
    return conn.execute(
        sql.SQL(
            "SELECT p.id, p.album_id, p.title, p.alt_text, p.caption, p.credit, p.filename, p.content_type, "
            "p.size_bytes, p.is_published, p.publish_at, p.expires_at, p.sort_order, p.likes_count, "
            "p.uploaded_by, p.created_at, p.updated_at, a.title AS album_title "
            "FROM photo_items p JOIN photo_albums a ON a.id = p.album_id "
            "WHERE {} "
            "ORDER BY p.sort_order ASC, p.id DESC LIMIT %s OFFSET %s"
        ).format(sql.SQL(" AND ").join(sql.SQL(c) for c in clauses)),
        (*params, limit, offset),
    ).fetchall()


def photo_is_in_album(conn: Conn, photo_id: int, album_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM photo_items WHERE id = %s AND album_id = %s",
        (photo_id, album_id),
    ).fetchone() is not None


def count_photos_on_show(conn: Conn, album_id: int) -> int:
    return returned_row(conn.execute(
        f"SELECT COUNT(*) AS n FROM photo_items p WHERE p.album_id = %s AND {PHOTO_ON_SHOW}", (album_id,)
    ))["n"]


def photo_keys(conn: Conn, album_id: int) -> list[str]:
    return [r["object_key"] for r in conn.execute("SELECT object_key FROM photo_items WHERE album_id = %s", (album_id,)).fetchall()]


def insert_photo(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "photo_items", values, returning=PHOTO_COLS)


def change_photo(
    conn: Conn, photo_id: int, *, title: str | None, alt_text: str | None, caption: str | None, credit: str | None,
    is_published: bool | None, show_now: bool, publish_at: datetime | None, never_expires: bool, expires_at: date | None,
    sort_order: int | None,
) -> Row | None:
    """None keeps what is there. With ``show_now``, a photo already showing keeps its date."""
    return conn.execute(
        sql.SQL(
            "UPDATE photo_items SET "
            "title = COALESCE(%s, title), "
            "alt_text = COALESCE(%s, alt_text), "
            "caption = COALESCE(%s, caption), "
            "credit = COALESCE(%s, credit), "
            "is_published = COALESCE(%s, is_published), "
            "publish_at = CASE WHEN %s THEN LEAST(publish_at, now()) ELSE COALESCE(%s, publish_at) END, "
            "expires_at = CASE WHEN %s THEN NULL ELSE COALESCE(%s, expires_at) END, "
            "sort_order = COALESCE(%s, sort_order), "
            "updated_at = now() "
            "WHERE id = %s RETURNING {}"
        ).format(sql.SQL(PHOTO_COLS)),
        (
            title, alt_text, caption, credit, is_published, show_now, publish_at, never_expires, expires_at, sort_order,
            photo_id,
        ),
    ).fetchone()


def delete_photo(conn: Conn, photo_id: int) -> Row | None:
    return conn.execute("DELETE FROM photo_items WHERE id = %s RETURNING object_key, title, album_id", (photo_id,)).fetchone()


# ------------------------------------------------------------------ what visitors see

_PUBLIC_ALBUM = (
    "SELECT {}, COUNT(p.id) AS photo_count, COALESCE(MAX(p.id) FILTER (WHERE p.id = a.cover_photo_id), MIN(p.id)) AS first_photo_id "
    "FROM photo_albums a "
    "LEFT JOIN photo_items p ON p.album_id = a.id "
    f"AND {PHOTO_ON_SHOW} "
)


def public_albums(conn: Conn) -> list[Row]:
    return conn.execute(
        sql.SQL(
            _PUBLIC_ALBUM + "WHERE a.is_public = TRUE "
            "GROUP BY a.id "
            "ORDER BY a.sort_order ASC, a.id DESC"
        ).format(sql.SQL(ALBUM_COLS_A))
    ).fetchall()


def public_album(conn: Conn, ref: str) -> Row | None:
    """The album with this number or slug."""
    return conn.execute(
        sql.SQL(
            _PUBLIC_ALBUM + "WHERE {} = %s AND a.is_public = TRUE GROUP BY a.id"
        ).format(sql.SQL(ALBUM_COLS_A), sql.SQL("a.id" if is_id(ref) else "a.slug")),
        (int(ref) if is_id(ref) else ref,),
    ).fetchone()


def photos_on_show(conn: Conn, album_id: int, offset: int) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM photo_items p "
            f"WHERE album_id = %s AND {PHOTO_ON_SHOW} "
            "ORDER BY sort_order ASC, id ASC LIMIT 500 OFFSET %s"
        ).format(sql.SQL(PHOTO_COLS)),
        (album_id, offset),
    ).fetchall()


def photo_file(conn: Conn, photo_id: int) -> Row | None:
    """Where the picture is stored, and whether visitors may see it now."""
    return conn.execute(
        f"SELECT p.object_key, p.content_type, p.filename, (a.is_public AND {PHOTO_ON_SHOW}) AS is_public_now "
        "FROM photo_items p JOIN photo_albums a ON a.id = p.album_id "
        "WHERE p.id = %s",
        (photo_id,),
    ).fetchone()


def add_likes(conn: Conn, photo_id: int, likes: int) -> Row | None:
    """The photo's likes with these added, or None when visitors cannot like it."""
    return conn.execute(
        "UPDATE photo_items p SET likes_count = p.likes_count + %s "
        "FROM photo_albums a "
        "WHERE p.id = %s AND p.album_id = a.id AND a.is_public = TRUE AND a.allow_likes = TRUE "
        f"AND {PHOTO_ON_SHOW} "
        "RETURNING p.id, p.likes_count",
        (likes, photo_id),
    ).fetchone()
