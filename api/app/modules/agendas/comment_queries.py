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

"""The SQL for the public's comments on agendas."""
from __future__ import annotations

from ...db.rows import Conn, Row, returned_row
from ...saving.writes import insert_row


def lock_agenda(conn: Conn, agenda_id: int) -> None:
    conn.execute("SELECT id FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))


def count_comments(conn: Conn, agenda_id: int, user_id: int, client: str) -> Row:
    """How many comments the agenda has, and how many came from this account and this connection."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) FILTER (WHERE status != 'hidden') AS in_all, "
        "       COUNT(*) FILTER (WHERE author_user_id = %s) AS from_user, "
        "       COUNT(*) FILTER (WHERE client_key = %s AND status != 'hidden') AS from_client "
        "FROM agenda_public_comments WHERE agenda_id = %s",
        (user_id, client, agenda_id),
    ))


def item_commented_on(conn: Conn, agenda_id: int, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT title, position FROM agenda_items WHERE id = %s AND agenda_id = %s",
        (item_id, agenda_id),
    ).fetchone()


def insert_comment(conn: Conn, values: dict) -> Row:
    """Returns its ID and the time."""
    return insert_row(conn, "agenda_public_comments", values, returning="id, created_at")


def comments_for_staff(conn: Conn, agenda_id: int) -> list[Row]:
    return conn.execute(
        "SELECT c.id, c.agenda_item_id, i.position, i.title, c.author_name, c.author_email, "
        "c.author_address, c.body, c.status, c.created_at, u.username "
        "FROM agenda_public_comments c "
        "LEFT JOIN agenda_items i ON i.id = c.agenda_item_id "
        "LEFT JOIN users u ON u.id = c.author_user_id "
        "WHERE c.agenda_id = %s ORDER BY c.id DESC",
        (agenda_id,),
    ).fetchall()


def set_comment_status(conn: Conn, agenda_id: int, comment_id: int, status: str) -> bool:
    """False if the agenda has no such comment."""
    return conn.execute(
        "UPDATE agenda_public_comments SET status = %s WHERE id = %s AND agenda_id = %s RETURNING id",
        (status, comment_id, agenda_id),
    ).fetchone() is not None


def delete_comment(conn: Conn, agenda_id: int, comment_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM agenda_public_comments WHERE id = %s AND agenda_id = %s RETURNING author_name",
        (comment_id, agenda_id),
    ).fetchone()
