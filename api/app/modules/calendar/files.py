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

"""Files that add a meeting or an event to a resident's own calendar."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from ...values.civic_time import city_timezone, parse_clock
from ...db import pool
from ...db.rows import Conn
from . import queries
from .meetings import meetings_are_public, published_meeting

EventKind = Literal["meeting", "event"]


@dataclass(frozen=True)
class _Entry:
    title: str
    day: date
    start_time: str
    end_time: str
    location: str
    description: str


def _find(conn: Conn, kind: EventKind, item_id: int) -> _Entry:
    if kind == "meeting":
        meeting = published_meeting(conn, item_id)
        if not meeting:
            raise HTTPException(status_code=404, detail="Meeting not found")
        return _Entry(meeting.title, meeting.meeting_date, meeting.meeting_time, "", meeting.location, meeting.body)
    r = queries.public_event(conn, item_id)
    if not r:
        raise HTTPException(status_code=404, detail="Event not found")
    return _Entry(
        r["title"], r["event_date"], r["start_time"] or "", r["end_time"] or "",
        r["location"] or "", r["description"] or "",
    )


def _period_lines(entry: _Entry, zone: ZoneInfo) -> list[str]:
    day = entry.day
    start_clock = parse_clock(entry.start_time)
    if not start_clock:
        # An all-day DTEND is exclusive.
        return [
            f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}",
        ]

    # Emit UTC instants so the event is correct whatever zone the resident's calendar uses.
    def utc(local: datetime) -> str:
        return local.replace(tzinfo=zone).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")

    start = datetime(day.year, day.month, day.day, *start_clock)
    end_clock = parse_clock(entry.end_time)
    if end_clock:
        end = datetime(day.year, day.month, day.day, *end_clock)
        if end <= start:
            end += timedelta(days=1)
    else:
        end = start + timedelta(hours=1)
    return [f"DTSTART:{utc(start)}", f"DTEND:{utc(end)}"]


def _escaped(text: str) -> str:
    return (
        str(text or "")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\\", "\\\\")
        .replace(",", "\\,")
        .replace(";", "\\;")
        .replace("\n", "\\n")
    )


def event_file(kind: EventKind, item_id: int) -> str:
    """The text of the .ics file."""
    if kind == "meeting" and not meetings_are_public():
        raise HTTPException(status_code=404, detail="Meeting not found")
    with pool.connection() as conn:
        entry = _find(conn, kind, item_id)
        zone = city_timezone(conn)
    return "\r\n".join([
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//DocketHall//City Calendar//EN",
        "BEGIN:VEVENT",
        f"UID:{kind}-{item_id}@dockethall",
        f"DTSTAMP:{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}",
        *_period_lines(entry, zone),
        f"SUMMARY:{_escaped(entry.title)}",
        *([f"LOCATION:{_escaped(entry.location)}"] if entry.location else []),
        f"DESCRIPTION:{_escaped(entry.description)}",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ])
