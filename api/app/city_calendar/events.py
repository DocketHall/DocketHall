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
from psycopg import sql

EVENT_COLS = sql.SQL(
    "id, title, event_date, start_time, end_time, location, category, description, is_public, created_by, created_at"
)


def insert_event(conn, values: dict):
    """Add an event and return its row, in ``EVENT_COLS`` order."""
    query = sql.SQL("INSERT INTO calendar_events ({}) VALUES ({}) RETURNING {}").format(
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(sql.Placeholder() * len(values)),
        EVENT_COLS,
    )
    return conn.execute(query, tuple(values.values())).fetchone()


def update_event(conn, event_id: int, changes: dict):
    """Change the given columns. Return the row in ``EVENT_COLS`` order, or None if there is no such event."""
    query = sql.SQL("UPDATE calendar_events SET {} WHERE id = %s RETURNING {}").format(
        sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(column)) for column in changes),
        EVENT_COLS,
    )
    return conn.execute(query, (*changes.values(), event_id)).fetchone()


def delete_event(conn, event_id: int) -> str | None:
    """Delete an event and return its title, or None if there is no such event."""
    row = conn.execute("DELETE FROM calendar_events WHERE id = %s RETURNING title", (event_id,)).fetchone()
    return row[0] if row else None
