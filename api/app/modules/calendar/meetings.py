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

"""The council meetings on the calendar: the only place it asks for them."""
from __future__ import annotations

from datetime import date

from ...registry.offers import PublicMeeting, PublicMeetings
from ...registry import find_offer, is_public_card_enabled
from ...db.rows import Conn


def _meetings() -> PublicMeetings | None:
    """None while agendas are off, or hidden from the public."""
    return find_offer(PublicMeetings) if is_public_card_enabled("agendas") else None


def meetings_are_public() -> bool:
    return _meetings() is not None


def published_meetings(conn: Conn, start: date, end: date) -> list[PublicMeeting]:
    """Meetings with a published agenda, from ``start`` until the day before ``end``."""
    meetings = _meetings()
    return meetings.between(conn, start, end) if meetings else []


def published_meeting(conn: Conn, meeting_id: int) -> PublicMeeting | None:
    """One such meeting, if it has a date."""
    meetings = _meetings()
    return meetings.find(conn, meeting_id) if meetings else None
