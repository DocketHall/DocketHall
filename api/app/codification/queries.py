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

"""The SQL behind the City Code screens. The rules are in ``tree``, ``services``, ``pictures`` and ``code_pdfs``."""
from __future__ import annotations

from psycopg import sql

from ..rows import Conn, Row, returned_row
from ..writes import NOW, insert_row, update_row

_CHAPTER_COLS = "id, code_prefix, title, description, sort_order, is_published"
SECTION_COLS = (
    "id", "chapter_id", "parent_id", "node_type", "section_number", "article", "title", "summary", "body",
    "ordinance_ref", "effective_date", "source_pdf_url", "object_key", "sort_order", "is_published", "updated_at",
)


def _published(only: bool) -> sql.SQL:
    return sql.SQL("WHERE is_published = TRUE ") if only else sql.SQL("")


# ------------------------------------------------------------------ chapters


def chapters(conn: Conn, published_only: bool) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT id, code_prefix, title, description, sort_order, is_published "
            "FROM code_chapters {}ORDER BY sort_order ASC, code_prefix ASC"
        ).format(_published(published_only))
    ).fetchall()


def insert_chapter(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "code_chapters", values, returning=_CHAPTER_COLS)


def update_chapter(conn: Conn, chapter_id: int, changes: dict) -> Row | None:
    return update_row(conn, "code_chapters", changes, {"id": chapter_id}, returning=_CHAPTER_COLS)


def lock_chapter(conn: Conn, chapter_id: int) -> bool:
    return conn.execute("SELECT id FROM code_chapters WHERE id = %s FOR UPDATE", (chapter_id,)).fetchone() is not None


def lock_chapter_of(conn: Conn, section_id: int) -> None:
    conn.execute(
        "SELECT id FROM code_chapters WHERE id = (SELECT chapter_id FROM code_sections WHERE id = %s) FOR UPDATE",
        (section_id,),
    )


def delete_chapter(conn: Conn, chapter_id: int) -> Row:
    return returned_row(conn.execute("DELETE FROM code_chapters WHERE id = %s RETURNING id, code_prefix, title", (chapter_id,)))


# ------------------------------------------------------------------ reading sections


def sections(conn: Conn, published_only: bool) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT id, chapter_id, parent_id, node_type, section_number, article, title, summary, body, "
            "       ordinance_ref, effective_date, source_pdf_url, object_key, "
            "       sort_order, is_published, updated_at "
            "FROM code_sections {}ORDER BY sort_order ASC, section_number ASC, id ASC"
        ).format(_published(published_only))
    ).fetchall()


def section(conn: Conn, section_id: int, *, for_update: bool = False) -> dict | None:
    row = conn.execute(
        sql.SQL("SELECT {} FROM code_sections WHERE id = %s {}").format(
            sql.SQL(", ").join(map(sql.Identifier, SECTION_COLS)),
            sql.SQL("FOR UPDATE" if for_update else ""),
        ),
        (section_id,),
    ).fetchone()
    return {column: row[column] for column in SECTION_COLS} if row else None


def section_exists(conn: Conn, section_id: int, *, for_share: bool = False) -> bool:
    query = sql.SQL("SELECT 1 FROM code_sections WHERE id = %s{}").format(sql.SQL(" FOR SHARE" if for_share else ""))
    return conn.execute(query, (section_id,)).fetchone() is not None


def section_with_chapter(conn: Conn, section_id: int) -> Row | None:
    """What a PDF of one section shows, with the name of its chapter."""
    return conn.execute(
        "SELECT s.section_number, s.title, s.body, s.ordinance_ref, s.effective_date, "
        "       s.source_pdf_url, s.object_key, c.code_prefix, c.title AS chapter_title, s.chapter_id "
        "FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id "
        "WHERE s.id = %s",
        (section_id,),
    ).fetchone()


def published_flags(conn: Conn, section_id: int) -> Row | None:
    """Whether the section, and its chapter, are marked as published."""
    return conn.execute(
        "SELECT s.is_published, c.is_published AS chapter_published "
        "FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id "
        "WHERE s.id = %s",
        (section_id,),
    ).fetchone()


def place_of_section(conn: Conn, section_id: int) -> Row | None:
    return conn.execute("SELECT chapter_id, parent_id FROM code_sections WHERE id = %s", (section_id,)).fetchone()


def descendants(conn: Conn, section_id: int, include_drafts: bool) -> list[Row]:
    """Everything under a section. Stops at 32 levels, and when sections are nested in a circle."""
    return conn.execute(
        "WITH RECURSIVE sub AS ("
        "  SELECT id, parent_id, section_number, title, body, ordinance_ref, effective_date, sort_order, 1 AS depth, ARRAY[id] AS path "
        "  FROM code_sections WHERE parent_id = %s AND (is_published = TRUE OR %s) "
        "  UNION ALL "
        "  SELECT cs.id, cs.parent_id, cs.section_number, cs.title, cs.body, cs.ordinance_ref, cs.effective_date, cs.sort_order, sub.depth + 1, sub.path || cs.id "
        "  FROM code_sections cs JOIN sub ON cs.parent_id = sub.id "
        "  WHERE (cs.is_published = TRUE OR %s) AND NOT (cs.id = ANY(sub.path)) AND sub.depth < 32"
        ") SELECT id, parent_id, section_number, title, body, ordinance_ref, effective_date, depth "
        "FROM sub ORDER BY sort_order, section_number, id",
        (section_id, include_drafts, include_drafts),
    ).fetchall()


def stored_pdf_keys(conn: Conn) -> dict[int, str]:
    rows = conn.execute("SELECT id, object_key FROM code_sections WHERE object_key <> ''").fetchall()
    return {r["id"]: r["object_key"] for r in rows}


# ------------------------------------------------------------------ changing sections


def insert_section(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "code_sections", values, returning="id, updated_at")


def update_section(conn: Conn, section_id: int, changes: dict) -> None:
    update_row(conn, "code_sections", {**changes, "updated_at": NOW}, {"id": section_id})


def insert_revision(conn: Conn, values: dict) -> None:
    insert_row(conn, "code_revisions", values)


def lock_section(conn: Conn, section_id: int) -> int | None:
    """Lock the section. Returns its chapter, or None when there is no such section."""
    row = conn.execute("SELECT chapter_id FROM code_sections WHERE id = %s FOR UPDATE", (section_id,)).fetchone()
    return row["chapter_id"] if row else None


def lock_sections_in_chapter(conn: Conn, chapter_id: int) -> list[Row]:
    return conn.execute("SELECT id, object_key FROM code_sections WHERE chapter_id = %s FOR UPDATE", (chapter_id,)).fetchall()


def section_and_descendants(conn: Conn, section_id: int) -> list[Row]:
    return conn.execute(
        "WITH RECURSIVE sub AS ("
        "  SELECT id, object_key FROM code_sections WHERE id = %s "
        "  UNION ALL "
        "  SELECT cs.id, cs.object_key FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
        ") SELECT id, object_key FROM sub",
        (section_id,),
    ).fetchall()


def delete_section(conn: Conn, section_id: int) -> Row:
    return returned_row(conn.execute("DELETE FROM code_sections WHERE id = %s RETURNING id, section_number, title", (section_id,)))
