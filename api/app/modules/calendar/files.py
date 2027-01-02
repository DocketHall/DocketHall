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


from ...refusals import NotFound
from ...values.civic_time import city_timezone, city_today, parse_clock
from ...db import pool
from ...db.rows import Conn, Row
from ...site_settings.queries import load_city_title_or_name
from . import queries
from .meetings import meetings_are_public, published_meeting, published_meetings

EventKind = Literal["meeting", "event"]

# A calendar that somebody follows keeps what is past for this long.
_DAYS_KEPT = 60


@dataclass(frozen=True)
class _Entry:
    title: str
    day: date
    start_time: str
    end_time: str
    location: str
    description: str


def _event_entry(r: Row) -> _Entry:
    return _Entry(
        r["title"], r["event_date"], r["start_time"] or "", r["end_time"] or "",
        r["location"] or "", r["description"] or "",
    )


def _find(conn: Conn, kind: EventKind, item_id: int) -> _Entry:
    if kind == "meeting":
        meeting = published_meeting(conn, item_id)
        if not meeting:
            raise NotFound("Meeting not found")
        return _Entry(meeting.title, meeting.meeting_date, meeting.meeting_time, "", meeting.location, meeting.body)
    r = queries.public_event(conn, item_id)
    if not r:
        raise NotFound("Event not found")
    return _event_entry(r)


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


def _entry_lines(uid: str, entry: _Entry, zone: ZoneInfo) -> list[str]:
    return [
        "BEGIN:VEVENT",
        f"UID:{uid}@dockethall",
        f"DTSTAMP:{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}",
        *_period_lines(entry, zone),
        f"SUMMARY:{_escaped(entry.title)}",
        *([f"LOCATION:{_escaped(entry.location)}"] if entry.location else []),
        f"DESCRIPTION:{_escaped(entry.description)}",
        "END:VEVENT",
    ]


def _file(lines: list[str], about: tuple[str, ...] = ()) -> str:
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//DocketHall//City Calendar//EN", *about, *lines, "END:VCALENDAR", ""])


def event_file(kind: EventKind, item_id: int) -> str:
    """The text of the .ics file."""
    if kind == "meeting" and not meetings_are_public():
        raise NotFound("Meeting not found")
    with pool.connection() as conn:
        entry = _find(conn, kind, item_id)
        zone = city_timezone(conn)
    return _file(_entry_lines(f"{kind}-{item_id}", entry, zone))


def _first_day(conn: Conn) -> date:
    return city_today(conn) - timedelta(days=_DAYS_KEPT)


def boards_to_follow(conn: Conn) -> list[str]:
    """Whose meetings somebody can subscribe to by themselves: every board with a meeting in the calendar that apps load."""
    return sorted({m.body for m in published_meetings(conn, _first_day(conn), date.max) if m.body})


def calendar_to_follow(board: str) -> str:
    """Every meeting and event from some weeks ago on, for an app that loads it again and again. With a board, only its meetings.

    What is taken out here also leaves the app. A cancelled meeting stays, and its title says so.
    """
    with pool.connection() as conn:
        zone, city, start = city_timezone(conn), load_city_title_or_name(conn) or "City", _first_day(conn)
        meetings = [m for m in published_meetings(conn, start, date.max) if not board or m.body == board]
        events = [] if board else queries.public_events(conn, start, date.max)
    lines = [
        line for m in meetings
        for line in _entry_lines(f"meeting-{m.id}", _Entry(f"{m.body}: {m.title}" if m.body else m.title, m.meeting_date, m.meeting_time, "", m.location, ""), zone)
    ]
    lines += [line for row in events for line in _entry_lines(f"event-{row['id']}", _event_entry(row), zone)]
    return _file(lines, (
        f"X-WR-CALNAME:{_escaped(f'{city}: {board}' if board else city)}",
        # How often the app should look again. Each app has the last word.
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H",
    ))
