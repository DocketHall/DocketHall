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


"""Meetings with a published agenda and calendar events in one list, as the public calendar shows them, for the assistant."""
from __future__ import annotations

from datetime import date

from ...values.civic_time import city_today, parse_clock
from ...db.rows import Conn, Row
from .meetings import published_meetings
from .queries import public_events, search_events


def _when(item: dict) -> tuple:
    return item["event_date"], parse_clock(item["start_time"]) or (-1, 0)


def _meetings(conn: Conn, start: date, words: str = "") -> list[dict]:
    return [
        {
            "id": None, "agenda_id": m.id, "title": f"{m.body}: {m.title}" if m.body else m.title, "event_date": m.meeting_date,
            "start_time": m.meeting_time, "location": m.location, "category": "Public Meeting", "description": "",
        }
        for m in published_meetings(conn, start, date.max)
        if words.casefold() in f"{m.body}: {m.title} {m.location}".casefold()
    ]


def _event(row: Row) -> dict:
    return {
        "id": row["id"], "agenda_id": None, "title": row["title"], "event_date": row["event_date"],
        "start_time": row["start_time"], "location": row["location"], "category": row["category"], "description": row["description"],
    }


def meetings_and_events(conn: Conn, words: str, start: date | None, *, public_only: bool, limit: int = 20) -> list[dict]:
    """Those with these words, or any when empty, from ``start`` on, the first one first."""
    events = [_event(r) for r in search_events(conn, words, start, public_only=public_only, limit=limit)]
    return sorted([*_meetings(conn, start or date.min, words), *events], key=_when)[:limit]


def next_meeting(conn: Conn) -> dict | None:
    """The meeting that the Agendas page names as the next one (useNextMeeting.ts), whichever of the two lists has it."""
    today = city_today(conn)
    events = [_event(r) for r in public_events(conn, today, date.max) if "meeting" in r["category"].casefold()]
    return min([*_meetings(conn, today), *events], key=_when, default=None)
