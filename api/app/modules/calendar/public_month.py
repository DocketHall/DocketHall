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

"""The public calendar: one month of meetings, events and bookings."""
from __future__ import annotations

from datetime import date


from ...refusals import Refusal
from ...values.civic_time import city_today, parse_clock
from ...db import pool
from ...registry.offers import Bookings, PublicBookings, PublicMeeting
from ...registry import find_offer
from ...db.rows import Conn, Row
from . import queries
from .files import boards_to_follow
from .meetings import published_meetings


def _month_of(day: date) -> tuple[date, date]:
    """The first day of the month, and of the next one."""
    after = date(day.year + 1, 1, 1) if day.month == 12 else date(day.year, day.month + 1, 1)
    return date(day.year, day.month, 1), after


def _read_month(typed: str) -> tuple[date, date]:
    if not typed:
        return _month_of(city_today())
    try:
        parts = typed.strip().split("-")
        return _month_of(date(int(parts[0]), int(parts[1]), 1))
    except Exception as exc:
        raise Refusal("month must be YYYY-MM") from exc


def _meeting_item(meeting: PublicMeeting) -> dict:
    return {
        "uid": f"agenda-{meeting.id}",
        "kind": "meeting",
        "title": f"{meeting.body}: {meeting.title}" if meeting.body else meeting.title,
        "event_date": meeting.meeting_date.isoformat(),
        "start_time": meeting.meeting_time,
        "location": meeting.location,
        "category": "Public Meeting",
        "description": "Published meeting agenda.",
    }


def _event_item(r: Row) -> dict:
    return {
        "uid": f"event-{r['id']}",
        "kind": "event",
        "title": r["title"],
        "event_date": r["event_date"].isoformat(),
        "start_time": r["start_time"] or "",
        "end_time": r["end_time"] or "",
        "location": r["location"] or "",
        "category": r["category"] or "Community Event",
        "description": r["description"] or "",
    }


def _when(item: dict) -> tuple:
    return item["event_date"], parse_clock(item["start_time"]) or (-1, 0), item["start_time"]


def _bookings(conn: Conn, start: date, end: date) -> Bookings:
    rentals = find_offer(PublicBookings)
    return rentals.between(conn, start, end) if rentals else Bookings()


def _unexplained(held: list[dict], items: list[dict]) -> list[dict]:
    """The city's hold on a facility, where no meeting or event of that day already names the facility."""
    return [
        line for line in held
        if not any(
            i["event_date"] == line["event_date"] and line["location"].casefold() in i["location"].casefold() for i in items
        )
    ]


def public_month(typed: str) -> dict:
    start, end = _read_month(typed)
    with pool.connection() as conn:
        event_rows = queries.public_events(conn, start, end)
        bookings = _bookings(conn, start, end)
        meeting_rows = published_meetings(conn, start, end)
        boards = boards_to_follow(conn)
    items = [
        *(_meeting_item(r) for r in meeting_rows),
        *(_event_item(r) for r in event_rows),
        *bookings.items,
    ]
    items += _unexplained(bookings.held, items)
    return {
        "month": start.strftime("%Y-%m"),
        "facilities": bookings.facilities,
        "items": sorted(items, key=_when),
        "booked_slots": bookings.booked_slots,
        "boards": boards,
    }
