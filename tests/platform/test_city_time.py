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

"""City time."""

from __future__ import annotations

import datetime as dt

from app import civic_time


def test_city_today_uses_the_configured_time_zone(api_client, monkeypatch):
    from app.db import pool

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime(2026, 12, 22, 1, 30, tzinfo=dt.timezone.utc).astimezone(tz)

    monkeypatch.setattr(civic_time, "datetime", Clock)
    monkeypatch.delenv("CITY_TIMEZONE", raising=False)
    assert civic_time.city_today() == dt.date(2026, 12, 21)
    monkeypatch.setenv("CITY_TIMEZONE", "UTC")
    assert civic_time.city_today() == dt.date(2026, 12, 22)
    with pool.connection() as conn:
        conn.execute("INSERT INTO agenda_preferences (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        conn.execute("UPDATE agenda_preferences SET city_timezone = 'America/Denver' WHERE id = 1")
    try:
        assert civic_time.city_today() == dt.date(2026, 12, 21)
    finally:
        with pool.connection() as conn:
            conn.execute("UPDATE agenda_preferences SET city_timezone = '' WHERE id = 1")


def test_invalid_time_zones_are_rejected():
    assert civic_time.is_valid_timezone("America/Chicago")
    for bad in ("", "Mars/Base", "../etc/passwd", "/etc/passwd"):
        assert not civic_time.is_valid_timezone(bad)


def test_sql_and_python_agree_on_the_city_date(api_client):
    from app.db import pool

    with pool.connection() as conn:
        conn.execute("INSERT INTO agenda_preferences (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        try:
            for zone in ("", "Pacific/Kiritimati", "Pacific/Pago_Pago"):  # always on different dates
                conn.execute("UPDATE agenda_preferences SET city_timezone = %s WHERE id = 1", (zone,))
                assert conn.execute(f"SELECT {civic_time.CITY_TODAY_SQL}").fetchone()[0] == civic_time.city_today(conn)
        finally:
            conn.execute("UPDATE agenda_preferences SET city_timezone = '' WHERE id = 1")
