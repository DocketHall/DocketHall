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
"""Days counted from today, so that a test means the same whenever it runs."""

from datetime import date, timedelta


def day(offset: int = 30) -> str:
    """The city's date that many days from today: UTC is already on tomorrow in the evening."""
    from app.values.civic_time import city_today

    return (city_today() + timedelta(days=offset)).isoformat()


def some_day_ahead() -> str:
    """A day next month, where no city is known, so none has a date: before the tests start, or between two cities."""
    return (date.today() + timedelta(days=30)).isoformat()
