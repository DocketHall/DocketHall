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

"""Calendar event queries, shared by the staff screen and the assistant.

Callers check permission and input, and write their own audit entry on the same connection.
Columns left out of an insert take the table's default.
"""
from datetime import date

from psycopg import sql
from ...text.search_words import each_word
from ...db.rows import Conn, Row, returned_row
from ...saving.writes import update_row

_COLS = "id, title, event_date, start_time, end_time, location, category, description, is_public, created_by, created_at, series_id"
EVENT_COLS = sql.SQL(_COLS)


def public_events(conn: Conn, start: date, end: date) -> list[Row]:
    """Public events from ``start`` until the day before ``end``."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM calendar_events WHERE is_public = TRUE AND event_date >= %s AND event_date < %s "
            "ORDER BY event_date ASC, start_time ASC, id ASC"
        ).format(EVENT_COLS),
        (start, end),
    ).fetchall()


def public_event(conn: Conn, event_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM calendar_events WHERE id = %s AND is_public = TRUE").format(EVENT_COLS), (event_id,)
    ).fetchone()


def all_events(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        sql.SQL("SELECT {} FROM calendar_events ORDER BY event_date ASC, start_time ASC, id ASC LIMIT %s OFFSET %s").format(EVENT_COLS),
        (limit, offset),
    ).fetchall()


def search_events(conn: Conn, text: str, start: date | None = None, *, public_only: bool, limit: int = 20) -> list[Row]:
    """Events with these words in the title, place or description, or any when empty, from ``start`` on.

    Pass ``public_only=False`` only for someone who may manage the calendar.
    """
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM calendar_events "
            "WHERE concat_ws(' ', title, location, description) ILIKE ALL(%s) "
            "AND (%s::date IS NULL OR event_date >= %s) AND (is_public OR NOT %s) "
            "ORDER BY event_date ASC, id ASC LIMIT %s"
        ).format(EVENT_COLS),
        (each_word(text), start, start, public_only, limit),
    ).fetchall()


def insert_event(conn: Conn, values: dict) -> Row:
    """Add an event and return its row, in ``EVENT_COLS`` order."""
    query = sql.SQL("INSERT INTO calendar_events ({}) VALUES ({}) RETURNING {}").format(
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(sql.Placeholder() * len(values)),
        EVENT_COLS,
    )
    return returned_row(conn.execute(query, tuple(values.values())))


def start_series(conn: Conn, event_id: int) -> Row:
    """Make this event the first of those that repeat it."""
    return returned_row(conn.execute(
        sql.SQL("UPDATE calendar_events SET series_id = id WHERE id = %s RETURNING {}").format(EVENT_COLS), (event_id,)
    ))


def this_and_later(conn: Conn, event_id: int) -> list[int]:
    """The event and those of its series after it, locked. Only the event itself when it does not repeat."""
    rows = conn.execute(
        "SELECT e.id FROM calendar_events e JOIN calendar_events this ON this.id = %s "
        "WHERE e.id = this.id OR (e.series_id = this.series_id AND e.event_date > this.event_date) ORDER BY e.id FOR UPDATE OF e",
        (event_id,),
    ).fetchall()
    return [row["id"] for row in rows]


def delete_events(conn: Conn, event_ids: list[int]) -> None:
    conn.execute("DELETE FROM calendar_events WHERE id = ANY(%s)", (event_ids,))


def update_event(conn: Conn, event_id: int, changes: dict) -> Row | None:
    """Change the given columns. Return the row in ``EVENT_COLS`` order, or None if there is no such event."""
    return update_row(conn, "calendar_events", changes, {"id": event_id}, _COLS)


def lock_event(conn: Conn, event_id: int) -> str | None:
    """The title of the event, which nobody else can delete until this is done. None if there is no such event."""
    row = conn.execute("SELECT title FROM calendar_events WHERE id = %s FOR UPDATE", (event_id,)).fetchone()
    return row["title"] if row else None


def events_between(conn: Conn, first: date, last: date | None) -> list[Row]:
    """Every event from the first day to the last, staff-only ones too. With no last day, all that are to come."""
    return conn.execute(
        "SELECT title, location, start_time, end_time, event_date FROM calendar_events "
        "WHERE event_date >= %s AND event_date <= COALESCE(%s::date, 'infinity') ORDER BY event_date, start_time, id",
        (first, last),
    ).fetchall()
