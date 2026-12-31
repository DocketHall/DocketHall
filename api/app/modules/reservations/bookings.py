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

"""What the public may see of the facilities: when a rental or the city takes them, but not who or why."""
from __future__ import annotations

from datetime import date, timedelta

from ...values.civic_time import city_today
from ...db import pool
from ...registry.offers import Bookings, PublicBookings
from ...registry import is_feature_enabled
from ...db.rows import Conn, Row
from . import queries
from .city_use import city_slots
from .facilities import facility_dict


def _slot(r: Row) -> dict:
    """The hours taken. ``pending`` while staff have not decided. Never who asked, or what for."""
    return {
        "facility_id": r["facility_id"],
        "event_date": r["event_date"].isoformat(),
        "rental_mode": r["rental_mode"] or "full_day",
        "start_time": r["start_time"] or "",
        "end_time": r["end_time"] or "",
        "pending": r["status"] == "pending",
    }


def _calendar_item(r: Row) -> dict:
    slot = _slot(r)
    hourly = slot["rental_mode"] == "hourly" and slot["start_time"] and slot["end_time"]
    return {
        "uid": f"res-{r['id']}",
        "kind": "reservation",
        "title": f"{r['facility_name']} — Reserved",
        "event_date": slot["event_date"],
        "start_time": slot["start_time"] if hourly else "All Day",
        "end_time": slot["end_time"] if hourly else "",
        "location": r["facility_name"],
        "category": "Facility Reserved",
        "description": "",
    }


def _held_item(slot: dict, name: str) -> dict:
    """A calendar line for hours the city's own meeting or event has a facility, so that residents see why."""
    hourly = slot["rental_mode"] == "hourly"
    return {
        "uid": f"held-{slot['facility_id']}-{slot['event_date']}-{slot['start_time']}",
        "kind": "reservation",
        "title": f"{name} — In use by the city",
        "event_date": slot["event_date"],
        "start_time": slot["start_time"] if hourly else "All Day",
        "end_time": slot["end_time"],
        "location": name,
        "category": "Facility Reserved",
        "description": "",
    }


def public_bookings(conn: Conn, start: date, end: date) -> Bookings:
    """The facilities, and what is booked from ``start`` until the day before ``end``. Empty while reservations are off."""
    if not is_feature_enabled("reservations", "reservations"):
        return Bookings()
    booked = queries.holding_reservations(conn, start, end)
    facilities = queries.active_facilities(conn)
    names = {f["id"]: f["name"] for f in facilities}
    taken = city_slots(conn, facilities, start, end - timedelta(days=1))
    return Bookings(
        facilities=[facility_dict(r) for r in facilities],
        booked_slots=[
            *({**_slot(r), "facility_name": r["facility_name"]} for r in booked),
            *({**slot, "facility_name": names[slot["facility_id"]]} for slot in taken),
        ],
        items=[_calendar_item(r) for r in booked if r["status"] == "approved"],
        held=[_held_item(slot, names[slot["facility_id"]]) for slot in taken],
    )


def upcoming_bookings() -> dict:
    """What the reservation pages need. Works with the calendar module turned off."""
    with pool.connection() as conn:
        facilities = queries.active_facilities(conn)
        today = city_today(conn)
        booked = queries.holding_reservations(conn, today)
        taken = city_slots(conn, facilities, today)
    return {"facilities": [facility_dict(r) for r in facilities], "booked_slots": [*(_slot(r) for r in booked), *taken]}


PUBLIC_BOOKINGS = PublicBookings(between=public_bookings)
