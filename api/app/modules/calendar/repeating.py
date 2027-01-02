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
"""The days of an event that repeats. Each becomes an event of its own, so that one of them can be changed alone."""
from __future__ import annotations

import calendar
from collections.abc import Iterator
from datetime import date, timedelta
from itertools import count, islice, takewhile

from ...values.dates import require_order
from ...values.field_errors import field_error
from .values import Repeats

# More than a year of an event each week.
MOST_AT_ONCE = 60


def _in_month(first: date, months: int) -> date:
    """The same weekday of a later month, such as the second Tuesday. The fifth is the last one, as not every month has five."""
    year, month = divmod(first.year * 12 + first.month - 1 + months, 12)
    weekday_of_first, length = calendar.monthrange(year, month + 1)
    day = 1 + (first.weekday() - weekday_of_first) % 7 + 7 * ((first.day - 1) // 7)
    return date(year, month + 1, day if day <= length else day - 7)


def _in_year(first: date, years: int) -> date:
    """29 February is the 28th in most years."""
    year = first.year + years
    return first.replace(year=year, day=min(first.day, calendar.monthrange(year, first.month)[1]))


def _days(first: date, repeats: Repeats) -> Iterator[date]:
    if repeats == "monthly":
        return (_in_month(first, n) for n in count())
    if repeats == "yearly":
        return (_in_year(first, n) for n in count())
    return (first + timedelta(weeks=n * (2 if repeats == "two_weeks" else 1)) for n in count())


def days_until(first: date, repeats: Repeats, last: date | None) -> list[date]:
    """Every day of the event, the first one too. ``last`` counts."""
    if not repeats:
        return [first]
    if not last:
        raise field_error("Choose the last day for an event that repeats.", "repeats_until")
    require_order(first, last, "The event stops repeating before it starts.", "repeats_until")
    days = list(islice(takewhile(lambda day: day <= last, _days(first, repeats)), MOST_AT_ONCE + 1))
    if len(days) > MOST_AT_ONCE:
        raise field_error(f"That is more than {MOST_AT_ONCE} events. Choose an earlier day, and add the rest later.", "repeats_until")
    return days
