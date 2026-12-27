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

"""When a facility can be reserved, and what it costs. The screens and the assistant share these."""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException

from ...civic_time import city_now, clock_in_words
from ...dates import in_words
from ...field_errors import field_error
from ...money import format_cents, parse_fee_cents, parse_plain_cents
from ...rows import Conn
from . import queries
from .city_use import gathering_during, when_text

MAX_PENDING_PER_FACILITY = 25
MAX_PENDING_PER_REQUESTER = 3
# From one internet address, which an office or a library may share.
MAX_PENDING_PER_CLIENT = 10
MAX_PENDING_PER_CLIENT_ANYWHERE = 20


def parse_hhmm_minutes(raw: str, label: str) -> int:
    clean = (raw or "").strip()
    parts = clean.split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise HTTPException(status_code=400, detail=f"{label} must be HH:MM")
    h, m = int(parts[0]), int(parts[1])
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise HTTPException(status_code=400, detail=f"{label} must be a valid 24-hour time")
    return h * 60 + m


SHORTEST_RENTAL_MINUTES = 30


def require_bookable_hours(ev_date: date, start_min: int, end_min: int) -> None:
    """Refuse hours too short to rent, or already begun today."""
    if end_min - start_min < SHORTEST_RENTAL_MINUTES:
        raise field_error(f"An hourly rental is at least {SHORTEST_RENTAL_MINUTES} minutes", "end_time")
    now = city_now()
    if ev_date == now.date() and start_min < now.hour * 60 + now.minute:
        raise field_error("That time has already passed today", "start_time")


def compute_reservation_fee(rental_mode: str, start_min: int, end_min: int, daily_fee: str, hourly_fee: str, deposit_amount: str) -> str:
    """What a rental costs, with its deposit.

    web/src/modules/calendar/public/rentalPrice.ts repeats it to show the price before the request is sent.
    Both are tested against tests/fixtures/rental_prices.json.
    """
    if rental_mode == "hourly":
        # No rate, or "Free", is quoted as written.
        base = hourly_fee or "$0.00"
        rate = parse_plain_cents(hourly_fee)
        if rate:
            hours = (rate * (end_min - start_min) * 2 + 60) // 120  # half a cent goes up
            # Some hours never cost more than the whole day.
            base = format_cents(min(hours, parse_fee_cents(daily_fee) or hours))
    else:
        base = daily_fee or "$0.00"
    dep = (deposit_amount or "").strip()
    if parse_plain_cents(dep):
        return f"{base} + {dep} deposit"
    return base


def find_reservation_conflict(
    conn: Conn,
    facility_id: int,
    ev_date: date,
    rental_mode: str,
    start_time: str = "",
    end_time: str = "",
    exclude_id: int | None = None,
    include_pending: bool = False,
    include_number: bool = True,
) -> tuple[str, str] | None:
    """Return (reservation_number, detail_suffix) if the time is taken, else None. The number is "" for a city meeting.

    A meeting or event of the city takes its facility; only staff (``include_number``) are told which one.
    A pending request blocks the slot only when we know who sent it (``contact_verified``).
    """
    statuses = ["approved", "pending"] if include_pending else ["approved"]
    existing = queries.reservations_on(conn, facility_id, ev_date, statuses, exclude_id)
    req_mode = rental_mode or "full_day"
    start_min = parse_hhmm_minutes(start_time, "Start time") if (req_mode == "hourly" and start_time) else 0
    end_min = parse_hhmm_minutes(end_time, "End time") if (req_mode == "hourly" and end_time) else 24 * 60
    for r in existing:
        ex_num, ex_mode, ex_start, ex_end = r["reservation_number"], r["rental_mode"], r["start_time"], r["end_time"]
        num_part = f" ({ex_num})" if include_number else ""
        if (ex_mode or "full_day") == "full_day" or req_mode == "full_day":
            return ex_num, f"already has a conflicting reservation{num_part} on {in_words(ev_date)}"
        ex_s = parse_hhmm_minutes(ex_start, "Existing start") if ex_start else 0
        ex_e = parse_hhmm_minutes(ex_end, "Existing end") if ex_end else 24 * 60
        if start_min < ex_e and end_min > ex_s:
            return ex_num, f"is already reserved{num_part} from {clock_in_words(ex_start)} to {clock_in_words(ex_end)} on {in_words(ev_date)}"
    return _city_conflict(conn, facility_id, ev_date, req_mode, start_time, end_time, named=include_number)


def _city_conflict(
    conn: Conn, facility_id: int, ev_date: date, rental_mode: str, start_time: str, end_time: str, *, named: bool
) -> tuple[str, str] | None:
    name = queries.facility_name(conn, facility_id)
    gathering = gathering_during(conn, name, ev_date, rental_mode, start_time, end_time)
    if not gathering:
        return None
    what = f"“{gathering.title}”" if named else "a city meeting or event"
    return "", f"is in use for {what}{when_text(gathering)} on {in_words(ev_date)}"


def require_slot_available(
    conn: Conn, facility_id: int, facility_name: str, ev_date: date, rental_mode: str, start_time: str, end_time: str, email: str, phone: str,
    *, client_key: str = "", known: bool = False, staff: bool = False,
) -> None:
    """Raise unless a new request may wait for review. Lock the facility row first. Only verified requests use up capacity.

    A full queue does not turn away somebody we know (`known`), so strangers cannot close a facility to residents.
    """
    if not known and queries.count_pending_for_facility(conn, facility_id) >= MAX_PENDING_PER_FACILITY:
        raise HTTPException(status_code=429, detail="Too many pending reservation requests for this facility; sign in with a confirmed email address, or try again later")
    if queries.count_pending_from(conn, email.strip(), phone.strip()) >= MAX_PENDING_PER_REQUESTER:
        raise HTTPException(status_code=429, detail="You already have the maximum number of pending reservation requests")
    if client_key:
        waiting = queries.count_pending_from_client(conn, facility_id, client_key)
        if waiting["here"] >= MAX_PENDING_PER_CLIENT or waiting["anywhere"] >= MAX_PENDING_PER_CLIENT_ANYWHERE:
            raise HTTPException(
                status_code=429,
                detail="Many facility requests from your internet connection are already waiting. Please try again later or contact city hall.",
            )
    conflict = find_reservation_conflict(
        conn, facility_id, ev_date, rental_mode, start_time, end_time, include_pending=True, include_number=staff
    )
    if conflict:
        raise HTTPException(status_code=409, detail=f"{facility_name} {conflict[1]}")
