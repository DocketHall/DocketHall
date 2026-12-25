"""Until when the public can still write about a meeting, or sign up to speak at it. Both go by the city's clock.

Written comments close when the meeting starts, so that the members can have read them. Speaker sign-up stays open
through the day of the meeting, because people sign up in the room. A meeting with no date is still to be scheduled.
"""
from __future__ import annotations

from datetime import date, datetime, time

from ...civic_time import city_now, city_today, parse_clock
from ...rows import Conn

COMMENTS_CLOSED = "Written comments for this meeting are closed. Contact the City Clerk."
SIGNUP_CLOSED = "This meeting is over, so speaker sign-up is closed."


def comments_open(conn: Conn, meeting_date: date | None, meeting_time: str) -> bool:
    """Until the meeting starts, or through its day when it has no readable time."""
    if not meeting_date:
        return True
    now = city_now(conn)
    clock = parse_clock(meeting_time)
    if not clock:
        return now.date() <= meeting_date
    return now < datetime.combine(meeting_date, time(*clock), now.tzinfo)


def speakers_open(conn: Conn, meeting_date: date | None) -> bool:
    return not meeting_date or city_today(conn) <= meeting_date


def meeting_of(conn: Conn, agenda_id: int) -> tuple[date | None, str]:
    row = conn.execute("SELECT meeting_date, meeting_time FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    return (row["meeting_date"], row["meeting_time"]) if row else (None, "")
