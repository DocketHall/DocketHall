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
"""The queries about private notes. Each is about one person, and there is none that reads the notes of several."""
from __future__ import annotations

from ...db.rows import Conn
from ...saving.writes import NOW, update_row


def notes_of(conn: Conn, user_id: int, agenda_id: int) -> dict[int | None, str]:
    """By item. The note about the whole meeting is at None."""
    rows = conn.execute(
        "SELECT n.agenda_item_id, n.note FROM agenda_member_notes n LEFT JOIN agenda_items i ON i.id = n.agenda_item_id "
        "WHERE n.user_id = %s AND COALESCE(n.agenda_id, i.agenda_id) = %s",
        (user_id, agenda_id),
    ).fetchall()
    return {row["agenda_item_id"]: row["note"] for row in rows}


def save_note(conn: Conn, user_id: int, note: str, *, agenda_id: int | None = None, item_id: int | None = None) -> None:
    """Give one of the two. Asks first when another window of the same person saved something else. An empty note is deleted."""
    conn.execute(
        "INSERT INTO agenda_member_notes (user_id, agenda_id, agenda_item_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (user_id, agenda_id, item_id),
    )
    saved = update_row(
        conn, "agenda_member_notes", {"note": note, "updated_at": NOW}, {"user_id": user_id, "agenda_id": agenda_id, "agenda_item_id": item_id},
    )
    if saved and not note:
        conn.execute("DELETE FROM agenda_member_notes WHERE id = %s", (saved["id"],))
