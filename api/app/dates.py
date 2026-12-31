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

"""Dates and times typed into a form, and calendar arithmetic.

The parsers return None for an empty value and refuse anything else they cannot read with a 400 that
carries `error`, in which "{value}" stands for what was typed. `saved_date` is for text stored unchecked.
"""

from __future__ import annotations

import calendar
import re
from datetime import UTC, date, datetime, time, tzinfo
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from .field_errors import field_error


_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_US_DATE = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})", re.ASCII)
BAD_DAY = "Enter the date as YYYY-MM-DD"
_EARLIEST_YEAR = 1800  # an old survey or record can be that old; anything before is a slip


def read_date(text: str) -> date:
    """A typed date: 2026-08-16, or 8/16/2026 as spreadsheets write it. Raises ValueError for anything else."""
    if american := _US_DATE.fullmatch(text):
        month, day, year = map(int, american.groups())
        read = date(year + 2000 if year < 100 else year, month, day)
    elif _ISO_DATE.fullmatch(text):
        read = date.fromisoformat(text)
    else:
        raise ValueError("expected YYYY-MM-DD or MM/DD/YYYY")
    if read.year < _EARLIEST_YEAR:
        raise ValueError("year is out of range")
    return read


def iso_date(raw: str | None) -> str:
    """A typed date as it is stored in text, 2026-08-16, or "" for none. Raises ValueError."""
    value = (raw or "").strip()
    return read_date(value).isoformat() if value else ""


def _refusal(message: str, value: str, field: str) -> HTTPException:
    words = message.format(value=value)
    return field_error(words, field) if field else HTTPException(status_code=400, detail=words)


def parse_optional_date(
    raw: str | None, error: str = BAD_DAY, *, field: str = ""
) -> date | None:
    """With `field`, the refusal is shown beside that field of the form."""
    value = str(raw or "").strip()
    if not value:
        return None
    try:
        return read_date(value)
    except ValueError as exc:
        raise _refusal(error, value, field) from exc


def day_text(day: date | None) -> str:
    """A stored date as an answer has it, 2026-08-16, or "" for none."""
    return day.isoformat() if day else ""


def day_from(text: str | None) -> date | None:
    """The date in text that this app wrote, 2026-08-16, or None for an empty one. Raises ValueError for anything else."""
    return date.fromisoformat(text) if text else None


def date_text(raw: str | None, error: str = BAD_DAY, *, field: str = "") -> str:
    """A typed date for a column that holds text, or ""."""
    day = parse_optional_date(raw, error, field=field)
    return day.isoformat() if day else ""


def require_order[T: (date, datetime, str)](first: T | None, last: T | None, message: str, field: str) -> None:
    """Refuse an end that is before its start. The same day is fine, and so is leaving either out. Texts are stored dates."""
    if first and last and last < first:
        raise field_error(message, field)


def saved_date(raw: str | None) -> date | None:
    """The date at the start of stored text, or None if there is none."""
    try:
        return date.fromisoformat((raw or "").strip()[:10])
    except ValueError:
        return None


# A moment as an answer of the server has it, with its offset. The same pattern as in `web/src/core/openedText.ts`.
_MOMENT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:\d\d)")


def saved_moment(value: object) -> datetime | None:
    """A saved moment, also written as text, or None for anything else."""
    if isinstance(value, datetime):
        return value if value.tzinfo else None
    if not isinstance(value, str) or not _MOMENT.fullmatch(value):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def box_text(moment: datetime, zone: tzinfo = UTC) -> str:
    """A moment by the clock of `zone`, as the date and time box of a form holds it: "2027-01-12T14:30"."""
    return f"{moment.astimezone(zone):%Y-%m-%dT%H:%M}"


def long_date(day: date) -> str:
    """A date as people read it everywhere on the site, on paper and in emails, such as "5 Mar 2027"."""
    return f"{day.day} {day:%b} {day.year}"


def time_of_day(when: time | datetime) -> str:
    """A time as people read it everywhere on the site, on paper and in emails, such as "2:30 PM"."""
    return f"{when.hour % 12 or 12}:{when:%M} {'AM' if when.hour < 12 else 'PM'}"


def date_and_time(when: datetime) -> str:
    """A moment as people read it, such as "5 Mar 2027, 6:00 PM", by the clock that `when` has."""
    return f"{long_date(when)}, {time_of_day(when)}"


def dates_in(text: str | None) -> str:
    """Text with every stored date in it, such as a service period, written as people read it."""
    return re.sub(r"(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])", lambda found: in_words(found[0]), str(text or ""))


def shown_date(raw: str | None) -> str:
    """Stored date text as people read it, or the text as it is when it is not a date."""
    day = saved_date(raw)
    return long_date(day) if day else str(raw or "").strip()


def parse_date(raw: str, error: str, *, field: str = "") -> date:
    """A date that must be there."""
    day = parse_optional_date(raw, error, field=field)
    if day is None:
        raise _refusal(error, "", field)
    return day


def parse_optional_timestamp(
    raw: str | None, error: str = "Invalid datetime format '{value}'", *, zone: tzinfo = UTC, field: str = ""
) -> datetime | None:
    """An ISO-8601 date and time; one without an offset is by the clock of `zone`."""
    value = str(raw or "").strip()
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise _refusal(error, value, field) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=zone)


def in_words(value: date | str | None) -> str:
    """A saved day as people read it, "12 Jan 2027", or a saved day and time in the city, "12 Jan 2027, 2:30 PM".

    Text that is neither is given back as it is.
    """
    text = str(value or "")
    try:
        if "T" in text:
            when = datetime.fromisoformat(text)
            return text if when.tzinfo else date_and_time(when)
        return long_date(value if isinstance(value, date) else date.fromisoformat(text))
    except ValueError:
        return text


def _in_zone(moment: datetime | str, zone: ZoneInfo) -> datetime:
    return (datetime.fromisoformat(moment) if isinstance(moment, str) else moment).astimezone(zone)


def moment_in_words(moment: datetime | str | None, zone: ZoneInfo) -> str:
    """When something happened, by the clocks in the city: "24 Dec 2026, 1:23 PM". Nothing gives ""."""
    return date_and_time(_in_zone(moment, zone)) if moment else ""


def day_in_words(moment: datetime | str | None, zone: ZoneInfo) -> str:
    """The day in the city on which something happened. Nothing gives ""."""
    return long_date(_in_zone(moment, zone)) if moment else ""


def passed_date(value: str) -> str:
    """The day something was passed, as a resolution says it: "26th day of December, 2026", or blanks to fill in."""
    day = saved_date(value)
    if not day:
        return "[insert day here] day of [insert month here], [insert year here]"
    ending = "th" if 11 <= day.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day.day % 10, "th")
    return f"{day.day}{ending} day of {day:%B}, {day.year}"


def add_months(start: date, months: int) -> date:
    """The same day `months` later, or the last day of that month when it is shorter."""
    month_index = (start.month - 1) + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))
