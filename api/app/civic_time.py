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

import os
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .db import pool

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


def city_timezone(conn=None) -> ZoneInfo:
    """Time zone from General Preferences, then CITY_TIMEZONE, then DEFAULT_TIMEZONE."""
    query = "SELECT city_timezone FROM agenda_preferences WHERE id = 1"
    if conn is not None:
        row = conn.execute(query).fetchone()
    else:
        with pool.connection() as own:
            row = own.execute(query).fetchone()
    for name in ((row[0] if row else ""), os.environ.get("CITY_TIMEZONE", "")):
        if is_valid_timezone(name):
            return ZoneInfo(name.strip())
    return ZoneInfo(DEFAULT_TIMEZONE)


def city_now(conn=None) -> datetime:
    """Current time as an aware datetime in the city's time zone."""
    return datetime.now(city_timezone(conn))


def city_today(conn=None) -> date:
    """Current calendar date in the city's time zone."""
    return city_now(conn).date()



def _default_timezone() -> str:
    env = os.environ.get("CITY_TIMEZONE", "").strip()
    return env if is_valid_timezone(env) else DEFAULT_TIMEZONE


# city_today() as an SQL expression, for conditions that compare many rows. Holds no user input:
# the environment value is a checked IANA name, and the saved one is read inside the query.
CITY_TODAY_SQL = (
    "(now() AT TIME ZONE COALESCE((SELECT NULLIF(city_timezone, '') FROM agenda_preferences WHERE id = 1), "
    f"'{_default_timezone()}'))::date"
)
