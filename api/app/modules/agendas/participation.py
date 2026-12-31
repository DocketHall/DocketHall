"""Until when the public can still write about a meeting, or sign up to speak at it. Both go by the city's clock.

Written comments close when the meeting starts, so that the members can have read them. Speaker sign-up stays open
through the day of the meeting, because people sign up in the room. A meeting with no date is still to be scheduled.
"""
from __future__ import annotations

from datetime import date, datetime, time
from typing import NamedTuple

from ...values.civic_time import city_now, city_today, parse_clock
from ...db.rows import Conn

COMMENTS_CLOSED = "Written comments for this meeting are closed. Contact the City Clerk."
SIGNUP_CANCELLED = "This meeting is cancelled, so speaker sign-up is closed."
SIGNUP_CLOSED = "This meeting is over, so speaker sign-up is closed."


class Meeting(NamedTuple):
    day: date | None
    clock: str
    cancelled: bool


def comments_open(conn: Conn, meeting_date: date | None, meeting_time: str, cancelled: bool) -> bool:
    """Until the meeting starts, or through its day when it has no readable time."""
    if cancelled:
        return False
    if not meeting_date:
        return True
    now = city_now(conn)
    clock = parse_clock(meeting_time)
    if not clock:
        return now.date() <= meeting_date
    return now < datetime.combine(meeting_date, time(*clock), now.tzinfo)


def speakers_open(conn: Conn, meeting_date: date | None, cancelled: bool) -> bool:
    return not cancelled and (not meeting_date or city_today(conn) <= meeting_date)


def meeting_of(conn: Conn, agenda_id: int) -> Meeting:
    row = conn.execute("SELECT meeting_date, meeting_time, cancelled_at FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    return Meeting(row["meeting_date"], row["meeting_time"], row["cancelled_at"] is not None) if row else Meeting(None, "", False)
