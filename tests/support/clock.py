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
"""The time at which the app thinks it is."""

from datetime import datetime


def set_clock(monkeypatch, moment: str, zone: str = "America/Chicago") -> None:
    """Make it this moment, such as 2026-03-11T04:59:59+00:00, in a city with this time zone."""
    from app.values import civic_time
    from tests.support.payments import sql

    now = datetime.fromisoformat(moment)

    class Stopped(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz) if tz else now.replace(tzinfo=None)

    monkeypatch.setattr(civic_time, "datetime", Stopped)
    sql("UPDATE site_settings SET city_timezone = %s WHERE id = 1", zone)
