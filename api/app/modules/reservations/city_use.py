"""Where the city's own meetings and events meet the rentals of its facilities.

A meeting or event is at a facility when its location names the facility: the whole location, or one part of it between
commas or brackets, such as "Town Hall (12 Oak Street)" or "Council Chambers, Town Hall". Times are the city's own
clock on both sides, so no time zone is involved.
"""
from __future__ import annotations

from datetime import date
import re

from ...values.civic_time import clock_in_words, parse_clock
from ...registry.offers import CityGathering, CityGatherings, FacilityRentals
from ...registry import find_offers
from ...db.rows import Conn, Row
from . import queries

# How long a meeting with no end time is taken to last.
USUAL_HOURS = 3
_DAY = 24 * 60


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", re.sub(r"['’]", "", text.lower()))


def is_at(location: str, facility_name: str) -> bool:
    wanted = _words(facility_name)
    parts = [location, *re.split(r"[,;:()\[\]/|]| [-–—] ", location)]
    return bool(wanted) and any(_words(part) == wanted for part in parts)


def _minutes(typed: str) -> int | None:
    clock = parse_clock(typed)
    return clock[0] * 60 + clock[1] if clock else None


def span(start_time: str, end_time: str) -> tuple[int, int]:
    """The minutes of the day something takes. With no readable start it takes the whole day."""
    start = _minutes(start_time)
    if start is None:
        return 0, _DAY
    end = _minutes(end_time)
    if end is None or end <= start:
        return start, min(start + USUAL_HOURS * 60, _DAY)
    return start, end


def _overlap(one: tuple[int, int], other: tuple[int, int]) -> bool:
    return one[0] < other[1] and other[0] < one[1]


def hours_overlap(one: Row, other: Row) -> bool:
    """Whether two reservations of the same day want any of the same hours."""
    first, second = (span(r["start_time"], r["end_time"]) if r["rental_mode"] == "hourly" else (0, _DAY) for r in (one, other))
    return _overlap(first, second)


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def when_text(gathering: CityGathering) -> str:
    """Such as " from 6:00 PM to 9:00 PM", or "" for a whole day."""
    start, end = span(gathering.start_time, gathering.end_time)
    return "" if (start, end) == (0, _DAY) else f" from {clock_in_words(_clock(start))} to {clock_in_words(_clock(end % _DAY))}"


def gathering_during(
    conn: Conn, facility_name: str, day: date, rental_mode: str, start_time: str, end_time: str
) -> CityGathering | None:
    """A meeting or event at the facility during these hours of this day."""
    asked = span(start_time, end_time) if rental_mode == "hourly" else (0, _DAY)
    for source in find_offers(CityGatherings):
        for gathering in source.between(conn, day, day):
            if is_at(gathering.location, facility_name) and _overlap(asked, span(gathering.start_time, gathering.end_time)):
                return gathering
    return None


def _gatherings(conn: Conn, first: date, last: date | None) -> list[CityGathering]:
    return [gathering for source in find_offers(CityGatherings) for gathering in source.between(conn, first, last)]


def unplaced_meetings(conn: Conn, first: date, last: date | None = None) -> list[CityGathering]:
    """Council and board meetings that could be anywhere, because no Meeting Location is set."""
    return [g for g in _gatherings(conn, first, last) if g.meeting and not g.location.strip()]


def city_slots(conn: Conn, facilities: list[Row], first: date, last: date | None = None) -> list[dict]:
    """The hours the city takes of these facilities, as booked slots that do not say what for."""
    gatherings = _gatherings(conn, first, last)
    slots = []
    for facility in facilities:
        for gathering in gatherings:
            if not is_at(gathering.location, facility["name"]):
                continue
            start, end = span(gathering.start_time, gathering.end_time)
            whole = (start, end) == (0, _DAY)
            slots.append({
                "facility_id": facility["id"],
                "event_date": gathering.day.isoformat(),
                "rental_mode": "full_day" if whole else "hourly",
                "start_time": "" if whole else _clock(start),
                # Screens have no 24:00, so midnight is the last minute of the day.
                "end_time": "" if whole else _clock(min(end, _DAY - 1)),
            })
    return slots


def overlapping_rentals(conn: Conn, location: str, day: date, start_time: str, end_time: str) -> list[str]:
    """Each approved rental that a meeting or event at this location and time would take from."""
    held = span(start_time, end_time)
    found = []
    for r in queries.approved_rentals_on(conn, day):
        rented = span(r["start_time"], r["end_time"]) if r["rental_mode"] == "hourly" else (0, _DAY)
        if is_at(location, r["facility_name"]) and _overlap(held, rented):
            found.append(f"{r['facility_name']} is rented then ({r['reservation_number']})")
    return found


def rentals_that_day(conn: Conn, day: date) -> list[str]:
    return [f"{r['facility_name']} is rented that day ({r['reservation_number']})" for r in queries.approved_rentals_on(conn, day)]


FACILITY_RENTALS = FacilityRentals(overlapping=overlapping_rentals, that_day=rentals_that_day)
