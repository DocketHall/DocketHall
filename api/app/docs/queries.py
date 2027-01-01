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

"""The SQL behind the help guides a city writes and what readers say about guides."""
from __future__ import annotations

from ..db.rows import Conn, Row, returned_row

_COLUMNS = "id, slug, title, category, audience, sort_order, body, is_published, base_hash, updated_by, created_at, updated_at"

# Title, category, audience, sort order, body, whether it is published, and who saved it.
GuideValues = tuple[str, str, str, int, str, bool, str]


def city_guides(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {_COLUMNS} FROM core_help_guides").fetchall()


def size_of_other_guides(conn: Conn, slug: str) -> Row:
    """How many guides the city has besides this one, and the length of their text."""
    return returned_row(conn.execute(
        "SELECT count(*) AS guides, COALESCE(sum(length(body)), 0) AS text FROM core_help_guides WHERE slug <> %s", (slug,)
    ))


def insert_guide(conn: Conn, slug: str, values: GuideValues) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO core_help_guides "
        "(slug, title, category, audience, sort_order, body, is_published, updated_by) "
        f"VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_COLUMNS}",
        (slug, *values),
    ))


def save_version_of_builtin(conn: Conn, slug: str, values: GuideValues, base_hash: str) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO core_help_guides "
        "(slug, title, category, audience, sort_order, body, is_published, updated_by, base_hash) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (slug) DO UPDATE SET title = EXCLUDED.title, category = EXCLUDED.category, "
        "audience = EXCLUDED.audience, sort_order = EXCLUDED.sort_order, body = EXCLUDED.body, "
        "is_published = EXCLUDED.is_published, updated_by = EXCLUDED.updated_by, "
        f"base_hash = EXCLUDED.base_hash, updated_at = now() RETURNING {_COLUMNS}",
        (slug, *values, base_hash),
    ))


def update_guide(conn: Conn, slug: str, new_slug: str, values: GuideValues) -> Row | None:
    return conn.execute(
        "UPDATE core_help_guides SET slug = %s, title = %s, category = %s, audience = %s, "
        "sort_order = %s, body = %s, is_published = %s, updated_by = %s, updated_at = now() "
        f"WHERE slug = %s RETURNING {_COLUMNS}",
        (new_slug, *values, slug),
    ).fetchone()


def delete_guide(conn: Conn, slug: str) -> Row | None:
    """Returns its title, or None if there was no such guide."""
    return conn.execute("DELETE FROM core_help_guides WHERE slug = %s RETURNING title", (slug,)).fetchone()


def count_feedback(conn: Conn, kind: str, subject: str) -> None:
    conn.execute(
        "INSERT INTO core_help_feedback (kind, subject) VALUES (%s, %s) "
        "ON CONFLICT (kind, subject) DO UPDATE SET hits = core_help_feedback.hits + 1, last_at = now()",
        (kind, subject),
    )


def drop_rarest_searches(conn: Conn, newest: str, keep: int) -> None:
    """Keep this many searches besides the newest: those searched for most, then the latest."""
    conn.execute(
        "DELETE FROM core_help_feedback WHERE kind = 'no_results' AND subject IN ("
        "SELECT subject FROM core_help_feedback WHERE kind = 'no_results' AND subject <> %s "
        "ORDER BY hits DESC, last_at DESC, subject OFFSET %s)",
        (newest, keep),
    )


def feedback_page(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT kind, subject, hits FROM core_help_feedback ORDER BY hits DESC, subject, kind LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()
