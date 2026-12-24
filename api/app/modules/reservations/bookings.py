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

"""What the public may see of the facilities and their approved reservations: when, but not who or why."""
from __future__ import annotations

from datetime import date

from ...civic_time import city_today
from ...db import pool
from ...offers import Bookings, PublicBookings
from ...registry import is_feature_enabled
from ...rows import Conn, Row
from . import queries
from .facilities import facility_dict


def _slot(r: Row) -> dict:
    return {
        "facility_id": r["facility_id"],
        "event_date": r["event_date"].isoformat(),
        "rental_mode": r["rental_mode"] or "full_day",
        "start_time": r["start_time"] or "",
        "end_time": r["end_time"] or "",
    }


def _calendar_item(r: Row) -> dict:
    slot = _slot(r)
    hourly = slot["rental_mode"] == "hourly" and slot["start_time"] and slot["end_time"]
    return {
        "uid": f"res-{r['id']}",
        "kind": "reservation",
        "title": f"{r['facility_name']} — Reserved",
        "event_date": slot["event_date"],
        "start_time": f"{slot['start_time']}-{slot['end_time']}" if hourly else "All Day",
        "location": r["facility_name"],
        "category": "Facility Reserved",
        "description": "",
    }


def public_bookings(conn: Conn, start: date, end: date) -> Bookings:
    """The facilities, and what is booked from ``start`` until the day before ``end``. Empty while reservations are off."""
    if not is_feature_enabled("reservations", "reservations"):
        return Bookings()
    booked = queries.approved_reservations(conn, start, end)
    return Bookings(
        facilities=[facility_dict(r) for r in queries.active_facilities(conn)],
        booked_slots=[{**_slot(r), "facility_name": r["facility_name"]} for r in booked],
        items=[_calendar_item(r) for r in booked],
    )


def upcoming_bookings() -> dict:
    """What the reservation pages need. Works with the calendar module turned off."""
    with pool.connection() as conn:
        facilities = queries.active_facilities(conn)
        booked = queries.approved_reservations(conn, city_today(conn))
    return {"facilities": [facility_dict(r) for r in facilities], "booked_slots": [_slot(r) for r in booked]}


PUBLIC_BOOKINGS = PublicBookings(between=public_bookings)
