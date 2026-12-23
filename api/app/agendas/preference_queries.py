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

"""The one row of city preferences, written by the settings screens and the assistant."""
from __future__ import annotations

from psycopg import sql
from ..rows import Conn


def save_preference_columns(conn: Conn, updates: dict) -> None:
    """Write only the named columns. Keys come from the request models, never from raw input."""
    conn.execute("INSERT INTO agenda_preferences (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    if updates:
        assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(col)) for col in updates)
        conn.execute(
            sql.SQL("UPDATE agenda_preferences SET {}, updated_at = now() WHERE id = 1").format(assignments),
            tuple(updates.values()),
        )
