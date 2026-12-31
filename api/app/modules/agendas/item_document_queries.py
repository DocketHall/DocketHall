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

"""The SQL for the files attached to agenda items, on an agenda or in the backlog."""
from __future__ import annotations

from ...db.rows import Conn, Row, returned_row
from ...saving.two_editors import NOT_NAMED
from ...saving.writes import insert_row, update_row


def next_document_position(conn: Conn, item_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
        (item_id,),
    ))[0]


def insert_document(conn: Conn, values: dict) -> int:
    return insert_row(conn, "agenda_documents", values)["id"]


def documents_to_copy(conn: Conn, item_id: int) -> list[Row]:
    return conn.execute(
        "SELECT position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, alt_text, accessibility_ok "
        "FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
        (item_id,),
    ).fetchall()


def documents_to_archive(conn: Conn, item_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, title, filename, content_type, size_bytes, sha256, object_key "
        "FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
        (item_id,),
    ).fetchall()


def document_on_agenda(conn: Conn, agenda_id: int, doc_id: int) -> Row | None:
    return conn.execute(
        "SELECT d.filename, d.content_type, d.object_key "
        "FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id "
        "WHERE d.id = %s AND i.agenda_id = %s",
        (doc_id, agenda_id),
    ).fetchone()


def document_of_item(conn: Conn, agenda_id: int, item_id: int, doc_id: int) -> Row | None:
    return conn.execute(
        "SELECT d.id, d.filename, d.object_key, d.content_type FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id "
        "WHERE d.id = %s AND i.id = %s AND i.agenda_id = %s",
        (doc_id, item_id, agenda_id),
    ).fetchone()


def lock_document(conn: Conn, agenda_id: int, item_id: int, doc_id: int) -> Row | None:
    return conn.execute(
        "SELECT d.id, d.position, d.filename, d.object_key, d.content_type FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id "
        "WHERE d.id = %s AND i.id = %s AND i.agenda_id = %s FOR UPDATE OF d",
        (doc_id, item_id, agenda_id),
    ).fetchone()


def update_document(conn: Conn, doc_id: int, changes: dict) -> None:
    update_row(conn, "agenda_documents", changes, {"id": doc_id}, logged=NOT_NAMED)


def replace_document_file(conn: Conn, doc_id: int, *, object_key: str, size_bytes: int, sha256: str) -> None:
    conn.execute(
        "UPDATE agenda_documents SET object_key = %s, size_bytes = %s, sha256 = %s WHERE id = %s",
        (object_key, size_bytes, sha256, doc_id),
    )


def move_document(conn: Conn, doc_id: int, item_id: int, position: int) -> None:
    conn.execute(
        "UPDATE agenda_documents SET agenda_item_id = %s, position = %s WHERE id = %s",
        (item_id, position, doc_id),
    )


def document_ids_in_order(conn: Conn, item_id: int) -> list[int]:
    rows = conn.execute(
        "SELECT id FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
        (item_id,),
    ).fetchall()
    return [r["id"] for r in rows]


def set_document_position(conn: Conn, doc_id: int, position: int) -> None:
    conn.execute("UPDATE agenda_documents SET position = %s WHERE id = %s", (position, doc_id))


def delete_document(conn: Conn, agenda_id: int, item_id: int, doc_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM agenda_documents d USING agenda_items i "
        "WHERE d.id = %s AND d.agenda_item_id = i.id AND i.id = %s AND i.agenda_id = %s "
        "RETURNING d.id, d.object_key, d.title, d.filename",
        (doc_id, item_id, agenda_id),
    ).fetchone()
