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

"""The SQL behind the clerk's to-dos and backlog: agenda items that are on no agenda."""
from __future__ import annotations

from datetime import date

from psycopg import sql

from ...db.rows import Conn, Row


def backlog_items(conn: Conn, limit: int | None, offset: int) -> list[Row]:
    """The backlog in order. With ``limit`` None, all of it."""
    return conn.execute(
        "SELECT i.id, i.position, i.title, i.description, i.section, i.presenter, "
        "       i.recommended_motion, i.fiscal_impact, i.revision_status, "
        "       i.target_body, i.target_date, i.todo_status, i.assigned_to, "
        "       i.recurrence, i.recurrence_month, i.source_agenda_id, a.title AS source_agenda_title, "
        "       i.source_item_id, i.council_sees, i.completed_at, i.created_at, i.folder "
        "FROM agenda_items i "
        "LEFT JOIN agendas a ON a.id = i.source_agenda_id "
        "WHERE i.agenda_id IS NULL "
        "ORDER BY CASE WHEN i.todo_status = 'done' THEN 1 ELSE 0 END, "
        "         i.target_date ASC NULLS LAST, i.position, i.id "
        "LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def documents_of_items(conn: Conn, item_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT id, agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, created_at "
        "FROM agenda_documents WHERE agenda_item_id = ANY(%s) ORDER BY position, id",
        (item_ids,),
    ).fetchall()


def meeting_to_fill(conn: Conn, agenda_id: int) -> Row | None:
    """The board and day of a meeting, to find what is due for it."""
    return conn.execute(
        "SELECT id, body, meeting_date FROM agendas WHERE id = %s",
        (agenda_id,),
    ).fetchone()


def items_copied_to_agenda(conn: Conn, agenda_id: int) -> set[int]:
    """The backlog items that this agenda already has a copy of."""
    rows = conn.execute(
        "SELECT backlog_item_id FROM backlog_agenda_links WHERE agenda_id = %s",
        (agenda_id,),
    ).fetchall()
    return {r["backlog_item_id"] for r in rows}


def lock_source(conn: Conn, table: str, source_id: int) -> bool:
    """Keep the agenda or item that a to-do comes from from being deleted. False if it is already gone."""
    query = sql.SQL("SELECT 1 FROM {} WHERE id = %s FOR KEY SHARE").format(sql.Identifier(table))
    return conn.execute(query, (source_id,)).fetchone() is not None


def is_in_backlog(conn: Conn, item_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
        (item_id,),
    ).fetchone() is not None


def lock_backlog_item(conn: Conn, item_id: int) -> bool:
    """False if the item is not in the backlog."""
    return conn.execute(
        "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id IS NULL FOR UPDATE",
        (item_id,),
    ).fetchone() is not None


def item_schedule(conn: Conn, item_id: int) -> Row | None:
    """When a backlog item is due, how it recurs and its status."""
    return conn.execute(
        "SELECT target_date, recurrence, recurrence_month, todo_status "
        "FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
        (item_id,),
    ).fetchone()


def item_to_place(conn: Conn, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT title, recurrence, target_date, recurrence_month "
        "FROM agenda_items WHERE id = %s AND agenda_id IS NULL",  # harmless: lock_item_recurrence asks for the row again
        (item_id,),
    ).fetchone()


def item_recurrence(conn: Conn, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT recurrence FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
        (item_id,),
    ).fetchone()


def lock_item_recurrence(conn: Conn, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT recurrence FROM agenda_items WHERE id = %s AND agenda_id IS NULL FOR UPDATE",
        (item_id,),
    ).fetchone()


def link_to_agenda(conn: Conn, item_id: int, agenda_id: int) -> None:
    """Remember that the agenda has a copy of the backlog item."""
    conn.execute(
        "INSERT INTO backlog_agenda_links (backlog_item_id, agenda_id) "
        "VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (item_id, agenda_id),
    )


def set_due_date(conn: Conn, item_id: int, due: date | None) -> None:
    conn.execute("UPDATE agenda_items SET target_date = %s WHERE id = %s", (due, item_id))


def delete_backlog_item(conn: Conn, item_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM agenda_items WHERE id = %s AND agenda_id IS NULL RETURNING id, title",
        (item_id,),
    ).fetchone()


def backlog_document(conn: Conn, doc_id: int) -> Row | None:
    return conn.execute(
        "SELECT d.filename, d.content_type, d.object_key "
        "FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id "
        "WHERE d.id = %s AND i.agenda_id IS NULL",
        (doc_id,),
    ).fetchone()


def delete_backlog_document(conn: Conn, item_id: int, doc_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM agenda_documents d USING agenda_items i "
        "WHERE d.id = %s AND d.agenda_item_id = i.id AND i.id = %s AND i.agenda_id IS NULL "
        "RETURNING d.id, d.object_key, d.title, d.filename",
        (doc_id, item_id),
    ).fetchone()
