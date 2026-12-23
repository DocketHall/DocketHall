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

"""Agenda, item and council submission queries, shared by the staff screens and the assistant."""
from __future__ import annotations

from ..writes import insert_row, update_row
from ..rows import Conn, Row, returned_row

_ANY_AGENDA = object()


def _item_where(item_id: int, agenda_id) -> dict:
    return {"id": item_id} if agenda_id is _ANY_AGENDA else {"id": item_id, "agenda_id": agenda_id}


def insert_agenda(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "agendas", values, returning)


def insert_item(conn: Conn, values: dict) -> int:
    return insert_row(conn, "agenda_items", values)["id"]


def update_item(conn: Conn, item_id: int, changes: dict, *, agenda_id=_ANY_AGENDA, returning: str = "id") -> Row | None:
    """Pass `agenda_id=None` to change only a backlog item."""
    return update_row(conn, "agenda_items", changes, _item_where(item_id, agenda_id), returning)


def delete_item(conn: Conn, item_id: int, agenda_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s RETURNING id, title",
        (item_id, agenda_id),
    ).fetchone()


def shift_items_down(conn: Conn, agenda_id: int, from_position: int) -> None:
    conn.execute(
        "UPDATE agenda_items SET position = position + 1 WHERE agenda_id = %s AND position >= %s",
        (agenda_id, from_position),
    )


def next_backlog_position(conn: Conn) -> int:
    return returned_row(conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id IS NULL"))[0]


def add_backlog_item(conn: Conn, values: dict) -> int:
    """Add an item at the end of the backlog, on no agenda."""
    return insert_item(conn, {**values, "agenda_id": None, "position": next_backlog_position(conn)})


def lock_item_object_keys(conn: Conn, item_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT object_key FROM agenda_documents WHERE agenda_item_id = %s FOR UPDATE", (item_id,)
    ).fetchall()
    return [r["object_key"] for r in rows]


def move_item_documents(conn: Conn, from_item_id: int, to_item_id: int) -> None:
    """Attach one item's documents after the other's."""
    last = returned_row(conn.execute(
        "SELECT COALESCE(MAX(position), 0) FROM agenda_documents WHERE agenda_item_id = %s", (to_item_id,)
    ))[0]
    conn.execute(
        "UPDATE agenda_documents SET agenda_item_id = %s, position = position + %s WHERE agenda_item_id = %s",
        (to_item_id, last, from_item_id),
    )


def insert_submission(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "council_submissions", values, returning)


def update_submission(conn: Conn, submission_id: int, changes: dict) -> None:
    update_row(conn, "council_submissions", changes, {"id": submission_id})
