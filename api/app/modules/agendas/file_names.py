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
"""What the name of an old meeting file says: the day, the board, and whether it is the agenda or the minutes.

Cities name these files by hand, so the names differ. Whatever a name does not say, or says in two ways, is left
empty for a person to fill in, or for the heading of the document, which is read by the same rules. Nothing here
opens the file or the database.
"""
from __future__ import annotations

import calendar
import os
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from .values import PastFileKind

OLD_WORD_FILE = "This is an old Word file (.doc), which cannot be read. Open it in Word, save it as a PDF, and import that."
LOOKS_CLOSED = "This looks like a closed meeting. Check that the public may see it before you publish it."

# How much of the start of some minutes is their heading.
HEADING = 600
# How much of a heading is its title.
_TITLE = 200

_MONTHS = {name.lower(): n for names in (calendar.month_name, calendar.month_abbr) for n, name in enumerate(names) if n} | {"sept": 9}
_MONTH = f"(?P<month>{'|'.join(sorted(_MONTHS, key=len, reverse=True))})"
_YEAR = r"(?P<year>(?:18|19|20)\d\d)"
_DAY = r"(?P<day>\d\d?)(?:st|nd|rd|th)?"
# No other number may touch what is read as a day: part of a longer number is not one.
_START, _END = r"(?<![a-z\d])", r"(?![a-z\d])"
_WRITTEN_DAYS = [re.compile(_START + pattern + _END) for pattern in (
    rf"{_MONTH} ?{_DAY} {_YEAR}",
    rf"{_DAY} {_MONTH} {_YEAR}",
    rf"{_YEAR} (?P<month>\d\d?) (?P<day>\d\d?)",
    rf"(?P<month>\d\d?) (?P<day>\d\d?) {_YEAR}",
    r"(?P<year>(?:19|20)\d\d)(?P<month>\d\d)(?P<day>\d\d)",
    r"(?P<month>\d\d)(?P<day>\d\d)(?P<year>(?:19|20)\d\d)",
)]
# A last "-1" is what a website adds to the name of a file that it already has.
_THREE_PAIRS = re.compile(r"(?<!\d)(?<!\d )(\d\d?) (\d\d?) (\d\d)(?= \d$|(?! ?\d))")

_DAY_ALONE = re.compile(rf"{_START}{_MONTH} {_DAY}{_END}")
_YEAR_ALONE = re.compile(_START + _YEAR + _END)

_SPECIAL = re.compile(r"\b(special|emergency)\b")
_CLOSED = re.compile(r"\b(closed|executive) (session|meeting|minutes)\b")
# Not "3 minutes", which a speaker gets, and not "approval of minutes", which many agendas list.
_MINUTES_TITLE = re.compile(r"\bminutes (of|from|for) the\b|\bmeeting minutes\b")
_PART = re.compile(r"\bpart \d+( of \d+)?\b")
# Words that the names of many boards have in common.
_COMMON = {"and", "board", "city", "commission", "committee", "county", "of", "the", "town", "township", "village"}


@dataclass(frozen=True)
class NameReading:
    """None or "" where the name does not say."""

    meeting_date: date | None
    body: str
    file_kind: PastFileKind | None
    special: bool
    notes: list[str]
    problem: str


def _plain(text: str) -> str:
    """Small letters and numbers, with one space for everything between them."""
    return " ".join(re.findall(r"[a-z]+|\d+(?:(?:st|nd|rd|th)\b)?", unicodedata.normalize("NFKC", text).lower()))


def _day(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _full_year(two_digits: int, today: date) -> int:
    return two_digits + (2000 if two_digits <= today.year % 100 + 1 else 1900)


def _days_in(words: str, today: date) -> Iterator[date | None]:
    for pattern in _WRITTEN_DAYS:
        for found in pattern.finditer(words):
            month = found["month"]
            yield _day(int(found["year"]), _MONTHS.get(month) or int(month), int(found["day"]))
    for a, b, c in _THREE_PAIRS.findall(words):  # 26.05.12 or 5-12-26: taken only if it can be read in one way
        if len(a) == 2:
            yield _day(_full_year(int(a), today), int(b), int(c))
        yield _day(_full_year(int(c), today), int(a), int(b))


def _meeting_day(words: str, today: date) -> date | None:
    days = {day for day in _days_in(words, today) if day}
    return next((day for day in days if len(days) == 1 and day <= today), None)


def _day_of_year(words: str, around: list[str], today: date) -> date | None:
    """The day of a name like "Feb 24 Packet", with the year of the folder that it is in: "2022 Minutes".

    A folder that is only a number says when a website was given the file, which can be years later.
    """
    days = {(found["month"], found["day"]) for found in _DAY_ALONE.finditer(words)}
    named = next((folder for folder in around if re.search("[a-z]", folder)), "")
    years = set(_YEAR_ALONE.findall(named))
    if len(days) != 1 or len(years) != 1 or _YEAR_ALONE.search(words):
        return None
    [(month, day)], [year] = days, years
    found = _day(int(year), _MONTHS[month], int(day))
    return found if found and found <= today else None


def _board(words: str, bodies: list[str]) -> str:
    """The one board that is named, in full or by a word that no other board has."""
    def named(said: str) -> bool:
        return bool(said) and f" {said} " in f" {words} "

    in_full = [body for body in bodies if named(_plain(body))]
    if in_full:
        return max(in_full, key=len) if all(body in max(in_full, key=len) for body in in_full) else ""
    own_words = {body: set(_plain(body).split()) - _COMMON for body in bodies}
    found = [
        body for body, own in own_words.items()
        if any(named(word) for word in own if sum(word in others for others in own_words.values()) == 1)
    ]
    return found[0] if len(found) == 1 else ""


def _kind(words: str, ext: str) -> PastFileKind | None:
    minutes, packet = bool(re.search(r"\bminutes\b", words)), bool(re.search(r"\b(agenda|packet)\b", words))
    if minutes:
        return None if packet else "minutes"
    # The one packet of an agenda is a whole PDF. Parts of it and Word files are attached, and the packet is made of them.
    if _PART.search(words) or (packet and ext == ".docx"):
        return "attachment"
    return "packet" if packet else None


def looks_closed(text: str) -> bool:
    """Whether a file name or the heading of some minutes says that the meeting was closed to the public."""
    return bool(_CLOSED.search(_plain(text)))


def read_name(name: str, bodies: list[str], today: date) -> NameReading:
    """What the name says. Folders before it, as in "Parks/2019 Minutes/May 8.pdf", say the rest."""
    *folders, file_name = name.split("/")
    stem, ext = os.path.splitext(file_name)
    words = _plain(stem)
    around = [_plain(folder) for folder in reversed(folders)]
    return NameReading(
        meeting_date=_meeting_day(words, today) or _day_of_year(words, around, today),
        body=next(filter(None, (_board(said, bodies) for said in (words, *around))), ""),
        file_kind=next(filter(None, (_kind(said, ext.lower()) for said in (words, *around))), None),
        special=is_special(stem), notes=[LOOKS_CLOSED] if looks_closed(stem) else [],
        problem=OLD_WORD_FILE if ext.lower() == ".doc" else "",
    )


def _heading(text: str) -> str:
    return " ".join(text.split())[:HEADING]


def heading_day(text: str, today: date) -> date | None:
    """The day that the heading of an agenda or of minutes gives, if it gives only one."""
    return _meeting_day(_plain(_heading(text)), today)


def read_heading(name: str, text: str, bodies: list[str], today: date) -> NameReading:
    """What the document says at its start, for a file whose name does not say enough."""
    heading = _heading(text)
    words = _plain(heading)
    minutes, agenda = bool(_MINUTES_TITLE.search(words)), bool(re.search(r"\bagenda\b", words))
    return NameReading(
        meeting_date=_meeting_day(words, today), body=_board(words, bodies),
        file_kind=None if minutes == agenda else "minutes" if minutes else _kind("agenda", os.path.splitext(name.lower())[1]),
        special=is_special(heading[:_TITLE]), notes=[LOOKS_CLOSED] if looks_closed(heading) else [], problem="",
    )


def is_special(text: str) -> bool:
    """Whether a file name or the title of an agenda is of a special meeting."""
    return bool(_SPECIAL.search(_plain(text)))
