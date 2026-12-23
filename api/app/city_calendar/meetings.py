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

"""The council meetings on the calendar: the only place it reads the agendas."""
from __future__ import annotations

from datetime import date

from ..registry import is_public_card_enabled
from ..rows import Conn, Row

_PUBLISHED = (
    "SELECT id, title, body, meeting_date, meeting_time FROM agendas "
    "WHERE (finalized_at IS NOT NULL OR STARTS_WITH(LOWER(status), 'finalized')) "
)


def meetings_are_public() -> bool:
    return is_public_card_enabled("agendas")


def published_meetings(conn: Conn, start: date, end: date) -> list[Row]:
    """Meetings with a published agenda, from ``start`` until the day before ``end``. None while agendas are hidden."""
    if not meetings_are_public():
        return []
    return conn.execute(
        _PUBLISHED + "AND meeting_date >= %s AND meeting_date < %s ORDER BY meeting_date ASC, id ASC", (start, end)
    ).fetchall()


def published_meeting(conn: Conn, meeting_id: int) -> Row | None:
    """One such meeting, if it has a date. Ask ``meetings_are_public`` first."""
    return conn.execute(_PUBLISHED + "AND id = %s AND meeting_date IS NOT NULL", (meeting_id,)).fetchone()
