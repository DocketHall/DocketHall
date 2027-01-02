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

"""The SQL for changing, moving, copying and filing the items of an agenda."""
from __future__ import annotations

from datetime import date

from psycopg import sql

from ...db.rows import Conn, Row, returned_row


# ------------------------------------------------------------------ the agendas an item is on or goes to


def agenda_title(conn: Conn, agenda_id: int) -> Row | None:
    return conn.execute("SELECT title FROM agendas WHERE id = %s", (agenda_id,)).fetchone()


def agenda_body(conn: Conn, agenda_id: int) -> Row | None:
    return conn.execute("SELECT body FROM agendas WHERE id = %s", (agenda_id,)).fetchone()


def agenda_date(conn: Conn, agenda_id: int) -> Row | None:
    return conn.execute("SELECT meeting_date FROM agendas WHERE id = %s", (agenda_id,)).fetchone()


def lock_agenda_state(conn: Conn, agenda_id: int) -> Row | None:
    """Whether the agenda and its minutes are final."""
    return conn.execute(
        "SELECT body, status, finalized_at, minutes_status FROM agendas WHERE id = %s FOR UPDATE",
        (agenda_id,),
    ).fetchone()


def lock_two_agendas(conn: Conn, agenda_id: int, other_id: int) -> None:
    conn.execute(
        "SELECT id FROM agendas WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
        (agenda_id, other_id),
    ).fetchall()


# ------------------------------------------------------------------ one item


def is_on_agenda(conn: Conn, agenda_id: int, item_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
        (item_id, agenda_id),
    ).fetchone() is not None


def lock_item(conn: Conn, agenda_id: int, item_id: int) -> bool:
    """False if the item is not on this agenda."""
    return conn.execute(
        "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
        (item_id, agenda_id),
    ).fetchone() is not None


def title_on_agenda(conn: Conn, agenda_id: int, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s",
        (item_id, agenda_id),
    ).fetchone()


def lock_item_title(conn: Conn, agenda_id: int, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
        (item_id, agenda_id),
    ).fetchone()


def lock_item_to_change(conn: Conn, agenda_id: int, item_id: int) -> Row | None:
    """Where the item is and its recorded outcome."""
    return conn.execute(
        "SELECT id, position, section, minutes_action, minutes_motion_by, minutes_second_by, minutes_vote, minutes_roll_call, "
        "       minutes_notes, ordinance_number, minutes_vote_needed "
        "FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
        (item_id, agenda_id),
    ).fetchone()


def section_and_title(conn: Conn, item_id: int) -> Row:
    return returned_row(conn.execute("SELECT section, title FROM agenda_items WHERE id = %s", (item_id,)))


def item_to_copy(conn: Conn, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT title, description, section, presenter, recommended_motion, fiscal_impact, revision_status "
        "FROM agenda_items WHERE id = %s",
        (item_id,),
    ).fetchone()


def set_section(conn: Conn, item_id: int, section: str) -> None:
    conn.execute("UPDATE agenda_items SET section = %s WHERE id = %s", (section, item_id))


def numbered_items(conn: Conn) -> list[Row]:
    """Every item with the number of an ordinance or a resolution."""
    return conn.execute("SELECT TRIM(ordinance_number) AS number, title FROM agenda_items WHERE ordinance_number <> ''").fetchall()


def set_ordinance_number(conn: Conn, agenda_id: int, item_id: int, number: str) -> None:
    conn.execute(
        "UPDATE agenda_items SET ordinance_number = %s WHERE id = %s AND agenda_id = %s",
        (number, item_id, agenda_id),
    )


# ------------------------------------------------------------------ the order of the items


def item_ids(conn: Conn, agenda_id: int) -> list[int]:
    """In no particular order."""
    return [r["id"] for r in conn.execute("SELECT id FROM agenda_items WHERE agenda_id = %s", (agenda_id,)).fetchall()]


def item_ids_in_order(conn: Conn, agenda_id: int) -> list[int]:
    rows = conn.execute(
        "SELECT id FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
        (agenda_id,),
    ).fetchall()
    return [r["id"] for r in rows]


def neighbor_item(conn: Conn, agenda_id: int, position: int, direction: str) -> Row | None:
    """The next item "up" or down from this position."""
    cmp_sql = sql.SQL("<") if direction == "up" else sql.SQL(">")
    order_sql = sql.SQL("DESC") if direction == "up" else sql.SQL("ASC")
    return conn.execute(
        sql.SQL(
            "SELECT id, position FROM agenda_items "
            "WHERE agenda_id = %s AND position {} %s ORDER BY position {} LIMIT 1"
        ).format(cmp_sql, order_sql),
        (agenda_id, position),
    ).fetchone()


def set_position(conn: Conn, item_id: int, position: int) -> None:
    conn.execute("UPDATE agenda_items SET position = %s WHERE id = %s", (position, item_id))


# ------------------------------------------------------------------ moving


def section_item_ids(conn: Conn, agenda_id: int, section: str) -> list[int]:
    rows = conn.execute(
        "SELECT id FROM agenda_items WHERE agenda_id = %s AND section = %s ORDER BY position, id",
        (agenda_id, section),
    ).fetchall()
    return [r["id"] for r in rows]


def lock_section_items(conn: Conn, agenda_id: int, section: str) -> list[Row]:
    return conn.execute(
        "SELECT id, title FROM agenda_items WHERE agenda_id = %s AND section = %s ORDER BY position, id FOR UPDATE",
        (agenda_id, section),
    ).fetchall()


def move_to_agenda(conn: Conn, item_id: int, agenda_id: int, position: int) -> None:
    conn.execute(
        "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
        (agenda_id, position, item_id),
    )


def move_to_backlog(conn: Conn, item_id: int, *, position: int, target_body: str, target_date: date | None) -> None:
    """An item that came from the backlog keeps the day it was due, unless another is sent."""
    conn.execute(
        "UPDATE agenda_items SET agenda_id = NULL, position = %s, target_body = %s, "
        "target_date = COALESCE(%s, target_date) WHERE id = %s",
        (position, target_body, target_date, item_id),
    )


# ------------------------------------------------------------------ filing in the City Code or Public Records


def lock_item_and_meeting(conn: Conn, agenda_id: int, item_id: int) -> Row | None:
    """The item, its outcome and its meeting."""
    return conn.execute(
        "SELECT i.title, i.ordinance_number, a.meeting_date, a.minutes_status, "
        "       i.minutes_action, i.minutes_roll_call, i.minutes_vote "
        "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
        "WHERE i.id = %s AND i.agenda_id = %s FOR UPDATE OF a, i",
        (item_id, agenda_id),
    ).fetchone()


def mark_adopted(conn: Conn, agenda_id: int, item_id: int, ordinance_number: str) -> None:
    """Record the ordinance's number, and that it was adopted unless the minutes already say what was done."""
    conn.execute(
        "UPDATE agenda_items SET ordinance_number = %s, "
        "minutes_action = COALESCE(NULLIF(minutes_action, ''), 'Adopted') "
        "WHERE id = %s AND agenda_id = %s",
        (ordinance_number, item_id, agenda_id),
    )


def item_to_archive(conn: Conn, agenda_id: int, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT i.title, i.description, i.ordinance_number, a.meeting_date "
        "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
        "WHERE i.id = %s AND i.agenda_id = %s",
        (item_id, agenda_id),
    ).fetchone()
