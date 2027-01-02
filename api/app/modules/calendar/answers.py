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

"""What the public calendar answers, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ...answers import PublicAnswer
from ...answers.facility_answers import BookedSlotOut, FacilityOut
from .values import ItemKind


class CalendarItemOut(PublicAnswer):
    """A meeting, event or reservation. Only events have ``end_time``."""

    uid: str
    kind: ItemKind
    title: str
    event_date: str
    start_time: str
    end_time: str | None = None
    location: str
    category: str
    description: str


class PublicCalendarOut(PublicAnswer):
    month: str
    facilities: list[FacilityOut]
    items: list[CalendarItemOut]
    booked_slots: list[BookedSlotOut]
    # Those whose meetings a calendar app can follow by themselves.
    boards: list[str] = []
