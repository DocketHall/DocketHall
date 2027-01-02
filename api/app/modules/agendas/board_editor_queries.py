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
"""SQL for who may edit the agendas of which boards."""
from __future__ import annotations

from ...db.rows import Conn, Row


def boards_of(conn: Conn, user_id: int) -> list[str]:
    rows = conn.execute("SELECT body FROM agenda_board_editors WHERE user_id = %s ORDER BY body", (user_id,)).fetchall()
    return [row["body"] for row in rows]


def edits_agenda(conn: Conn, user_id: int, agenda_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM agendas a JOIN agenda_board_editors e ON e.body = a.body WHERE a.id = %s AND e.user_id = %s", (agenda_id, user_id)
    ).fetchone() is not None


def people(conn: Conn, permission: str) -> list[Row]:
    """Active accounts that were given the permission, with their boards."""
    return conn.execute(
        "SELECT u.id, u.username, u.first_name, u.last_name, "
        "       ARRAY(SELECT e.body FROM agenda_board_editors e WHERE e.user_id = u.id ORDER BY e.body) AS boards "
        "FROM users u WHERE u.is_active AND u.permissions ? %s ORDER BY u.username",
        (permission,),
    ).fetchall()


def save_boards(conn: Conn, user_id: int, boards: list[str]) -> None:
    conn.execute("DELETE FROM agenda_board_editors WHERE user_id = %s", (user_id,))
    conn.execute("INSERT INTO agenda_board_editors (user_id, body) SELECT %s, unnest(%s::text[])", (user_id, boards))
