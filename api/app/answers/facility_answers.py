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

"""How the public API describes a facility and when it is booked: on the calendar, and on the reservation pages.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from . import PublicAnswer
from .rental_modes import HourRounding, RentalMode


class FacilityOut(PublicAnswer):
    id: int
    name: str
    description: str
    daily_fee: str
    hourly_fee: str
    hour_rounding: HourRounding
    deposit_amount: str
    capacity: str
    rules: str
    # What a renter must accept first, or "".
    agreement: str
    is_active: bool
    sort_order: int


class BookedSlotOut(PublicAnswer):
    """``facility_name`` is only in the public calendar. ``pending``: a request that staff have not answered yet."""

    facility_id: int
    facility_name: str | None = None
    event_date: str
    rental_mode: RentalMode
    start_time: str
    end_time: str
    pending: bool = False
