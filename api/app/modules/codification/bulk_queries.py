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

"""The SQL behind the actions on many City Code sections at once. The rules are in bulk_actions and bulk_workers."""
from __future__ import annotations

from psycopg import sql

from ...db.rows import Conn, Row


def chapter_exists(conn: Conn, chapter_id: int) -> bool:
    return conn.execute("SELECT id FROM code_chapters WHERE id = %s", (chapter_id,)).fetchone() is not None


def set_published(conn: Conn, section_ids: list[int], published: bool) -> int:
    """Returns how many sections there were."""
    return conn.execute(
        "UPDATE code_sections SET is_published = %s, updated_at = now() WHERE id = ANY(%s)",
        (published, section_ids),
    ).rowcount or 0


def sections_and_descendants(conn: Conn, section_ids: list[int]) -> list[Row]:
    return conn.execute(
        "WITH RECURSIVE sub AS ("
        "  SELECT id, object_key FROM code_sections WHERE id = ANY(%s) "
        "  UNION "
        "  SELECT cs.id, cs.object_key FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
        ") SELECT id, object_key FROM sub",
        (section_ids,),
    ).fetchall()


def delete_sections(conn: Conn, section_ids: list[int]) -> int:
    """What is under them goes too, but only the sections named here are counted."""
    return conn.execute("DELETE FROM code_sections WHERE id = ANY(%s)", (section_ids,)).rowcount or 0


def places_of_sections(conn: Conn, section_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT id, chapter_id, parent_id, section_number FROM code_sections WHERE id = ANY(%s) ORDER BY sort_order ASC, id ASC",
        (section_ids,),
    ).fetchall()


def take_out_of_parent(conn: Conn, section_id: int) -> None:
    conn.execute("UPDATE code_sections SET parent_id = NULL WHERE id = %s", (section_id,))


def move_sections(conn: Conn, section_ids: list[int], chapter_id: int) -> int:
    """Returns how many moved."""
    return conn.execute(
        "UPDATE code_sections SET chapter_id = %s, updated_at = now() WHERE id = ANY(%s)",
        (chapter_id, section_ids),
    ).rowcount or 0


def sections_to_rewrite(conn: Conn, section_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT id, chapter_id, section_number, article, body, ordinance_ref, effective_date, source_pdf_url, object_key, "
        "       (SELECT COUNT(*) FROM code_sections c WHERE c.parent_id = code_sections.id) AS child_count "
        "FROM code_sections WHERE id = ANY(%s) ORDER BY sort_order ASC, id ASC",
        (section_ids,),
    ).fetchall()


def top_sections_to_rewrite(conn: Conn, chapter_id: int | None, limit: int, offset: int) -> list[Row]:
    """The sections that are under no other, of one chapter or of all, each with how many there are (``total``)."""
    where = sql.SQL("WHERE parent_id IS NULL AND chapter_id = %s ") if chapter_id is not None else sql.SQL("WHERE parent_id IS NULL ")
    params = (chapter_id, limit, offset) if chapter_id is not None else (limit, offset)
    return conn.execute(
        sql.SQL(
            "SELECT id, chapter_id, section_number, article, body, ordinance_ref, effective_date, source_pdf_url, object_key, "
            "       (SELECT COUNT(*) FROM code_sections c WHERE c.parent_id = code_sections.id) AS child_count, "
            "       COUNT(*) OVER () AS total "
            "FROM code_sections {}ORDER BY sort_order ASC, id ASC LIMIT %s OFFSET %s"
        ).format(where),
        params,
    ).fetchall()
