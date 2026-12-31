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

"""City-local dates. Containers run in UTC, so "today" must come from the city's time zone."""

from datetime import date, datetime, time, timedelta
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .dates import require_order, time_of_day
from ..env import settings as env_settings
from ..db import pool
from ..db.request_memory import once
from ..db.rows import Conn, Cursor

DEFAULT_TIMEZONE = "America/Chicago"


def is_valid_timezone(name: str) -> bool:
    """Return True if `name` is an IANA time zone such as America/Chicago."""
    clean = (name or "").strip()
    if not clean or clean.startswith(("/", ".")):
        return False
    try:
        ZoneInfo(clean)
        return True
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return False


def _stored_timezone(conn: Conn | Cursor | None) -> str:
    query = "SELECT city_timezone FROM site_settings WHERE id = 1"
    if conn is not None:
        row = conn.execute(query).fetchone()
    else:
        with pool.reading() as own:
            row = own.execute(query).fetchone()
    return row[0] if row else ""


def city_timezone(conn: Conn | Cursor | None = None) -> ZoneInfo:
    """Time zone from General Preferences, then CITY_TIMEZONE, then DEFAULT_TIMEZONE."""
    for name in (once("timezone", lambda: _stored_timezone(conn)), env_settings.city_timezone):
        if is_valid_timezone(name):
            return ZoneInfo(name.strip())
    return ZoneInfo(DEFAULT_TIMEZONE)


def city_now(conn: Conn | Cursor | None = None) -> datetime:
    """Current time as an aware datetime in the city's time zone."""
    return datetime.now(city_timezone(conn))


def city_today(conn: Conn | Cursor | None = None) -> date:
    """Current calendar date in the city's time zone."""
    return city_now(conn).date()


def require_day_on_show(conn: Conn, starts: datetime | None, last_day: date | None) -> None:
    """Refuse a last day that hides a post, notice or photo before anyone could see it. Without `starts` it goes out now."""
    first_day = starts.astimezone(city_timezone(conn)).date() if starts else city_today(conn)
    require_order(first_day, last_day, "The last day to show this is before it is published.", "expires_at")


# Month, weekday (Monday is 0) and which one in the month: -1 is the last.
_MOVING_HOLIDAYS = ((1, 0, 3), (2, 0, 3), (5, 0, -1), (9, 0, 1), (10, 0, 2), (11, 3, 4))
_FIXED_HOLIDAYS = ((1, 1), (6, 19), (7, 4), (11, 11), (12, 25))


def is_federal_holiday(day: date) -> bool:
    """Whether federal offices are closed: a holiday on a Saturday is kept the Friday before, on a Sunday the Monday after."""
    near = {4: (day, day + timedelta(days=1)), 0: (day, day - timedelta(days=1))}.get(day.weekday(), (day,))
    if any((d.month, d.day) in _FIXED_HOLIDAYS for d in near):
        return True
    is_last = (day + timedelta(days=7)).month != day.month
    return any(
        (day.month, day.weekday()) == (month, weekday) and (is_last if which == -1 else (day.day - 1) // 7 + 1 == which)
        for month, weekday, which in _MOVING_HOLIDAYS
    )


def is_business_day(day: date) -> bool:
    return day.weekday() < 5 and not is_federal_holiday(day)


def _default_timezone() -> str:
    env = env_settings.city_timezone.strip()
    return env if is_valid_timezone(env) else DEFAULT_TIMEZONE


def city_date_text(value: str | None, zone: ZoneInfo) -> str:
    """YYYY-MM-DD in the city for an ISO timestamp. A plain date is returned as it is; nothing gives ""."""
    if not value or len(value) <= 10:
        return value or ""
    return datetime.fromisoformat(value).astimezone(zone).date().isoformat()


# The city's time zone and date as SQL expressions, for queries that compare many rows. They hold no
# user input: the environment value is a checked IANA name, and the saved one is read inside the query.
CITY_TIMEZONE_SQL = (
    "COALESCE((SELECT NULLIF(city_timezone, '') FROM site_settings WHERE id = 1), "
    f"'{_default_timezone()}')"
)
CITY_TODAY_SQL = f"(now() AT TIME ZONE {CITY_TIMEZONE_SQL})::date"


def on_show(alias: str = "") -> str:
    """SQL for whether a photo, notice or blog post is published today. Give the table's alias with its dot, such as ``p.``.

    It shows from the minute it is published, through its last day in the city. Whether its album or category is open to
    the public is another question.
    """
    return (
        f"({alias}is_published AND {alias}publish_at <= now() "
        f"AND ({alias}expires_at IS NULL OR {alias}expires_at >= {CITY_TODAY_SQL}))"
    )


# A time of day as staff type it.
_CLOCK_RE = re.compile(r"(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*(?:([ap])\.?\s*m\b\.?)?", re.IGNORECASE)


def clock_in_words(raw: str) -> str:
    """A saved time as people read it, "6:00 PM". Text that is not a time is given back as it is."""
    clock = parse_clock(raw)
    return time_of_day(time(*clock)) if clock else str(raw or "")


def parse_clock(raw: str) -> tuple[int, int] | None:
    """Read the first time in free text ("10:30 PM", "19:00", "7 pm") as 24-hour (hour, minute).

    A bare number without minutes or AM/PM is not treated as a time.
    """
    m = _CLOCK_RE.match((raw or "").strip())
    if not m or (m.group(2) is None and m.group(3) is None):
        return None
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3):
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if m.group(3).lower() == "p" else 0)
    if hour > 23 or minute > 59:
        return None
    return hour, minute
