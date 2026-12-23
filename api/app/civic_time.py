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

from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .env import settings as env_settings
from .db import pool
from .rows import Conn, Cursor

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


def city_timezone(conn: Conn | Cursor | None = None) -> ZoneInfo:
    """Time zone from General Preferences, then CITY_TIMEZONE, then DEFAULT_TIMEZONE."""
    query = "SELECT city_timezone FROM agenda_preferences WHERE id = 1"
    if conn is not None:
        row = conn.execute(query).fetchone()
    else:
        with pool.connection() as own:
            row = own.execute(query).fetchone()
    for name in ((row[0] if row else ""), env_settings.city_timezone):
        if is_valid_timezone(name):
            return ZoneInfo(name.strip())
    return ZoneInfo(DEFAULT_TIMEZONE)


def city_now(conn: Conn | Cursor | None = None) -> datetime:
    """Current time as an aware datetime in the city's time zone."""
    return datetime.now(city_timezone(conn))


def city_today(conn: Conn | Cursor | None = None) -> date:
    """Current calendar date in the city's time zone."""
    return city_now(conn).date()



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
    "COALESCE((SELECT NULLIF(city_timezone, '') FROM agenda_preferences WHERE id = 1), "
    f"'{_default_timezone()}')"
)
CITY_TODAY_SQL = f"(now() AT TIME ZONE {CITY_TIMEZONE_SQL})::date"
