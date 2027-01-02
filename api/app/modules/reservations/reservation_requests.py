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

"""A resident's request for a facility, and the emailed link that confirms it."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
import hashlib
import secrets
from urllib.parse import urlencode
import uuid

from fastapi import Request

from ...auth.config import is_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import current_user, in_person
from ...refusals import Conflict, Refusal, TooMany
from ...values.civic_time import city_today
from ...values.dates import parse_date
from ...db import pool
from ...values.field_errors import field_error, require_contact
from ...messages.mail import email_base_url
from ...messages.mail_server import get_smtp_config
from ...values.money import format_cents
from ...limits.public_limits import enforce_visitor_limit, visitor_key
from ...limits.rate_limit import check_public_confirm_email_rate_limit
from ...db.rows import Conn, Row, require_row
from ...saving.writes import NOW
from . import queries
from .booking_fees import fee_text, rental_price
from .models import PublicReservationIn
from .reservation_mail import CONFIRM_LINK_HOURS, ask_to_confirm, say_received, tell_staff
from .reservation_rules import read_hours, require_bookable_hours, require_long_enough, require_slot_available
from .reservations import reservation_dict

CONFIRM_ADDRESS = "/api/calendar/reservations/public/confirm"


@dataclass(frozen=True)
class _Slot:
    day: date
    rental_mode: str
    # "" for a whole day.
    start_time: str = ""
    end_time: str = ""
    start_min: int = 0
    end_min: int = 24 * 60


@dataclass(frozen=True)
class _Sender:
    """How far we know who is asking, and how to find out."""

    known: bool
    # The site's address for the emailed link, or "" when no link is sent.
    link_base: str
    # Whose limit the request counts toward, or "" for somebody we know.
    client_key: str
    # Staff are told which booking or meeting is in the way.
    staff: bool = False


_STAFF = _Sender(known=True, link_base="", client_key="", staff=True)


def confirm_link(token: str) -> str:
    return f"{CONFIRM_ADDRESS}?{urlencode({'token': token})}"


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def _clean_contact(body: PublicReservationIn) -> dict:
    """Who is asking, by column. Refuses a request with no name or no way to reach them."""
    contact = {name: getattr(body, name).strip() for name in ("requester_name", "requester_email", "requester_phone")}
    require_contact(contact["requester_email"], contact["requester_phone"], "requester_email", "requester_phone")
    return contact


def _read_day(typed: str) -> date:
    day = parse_date(typed, "Reservation date must be YYYY-MM-DD")
    today = city_today()
    if day < today:
        raise field_error("Reservation date cannot be in the past", "event_date")
    if day > today + timedelta(days=365):
        raise field_error("Reservations cannot be requested more than 365 days in advance", "event_date")
    return day


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _read_slot(body: PublicReservationIn) -> _Slot:
    day = _read_day(body.event_date)
    if body.rental_mode != "hourly":
        return _Slot(day, body.rental_mode)
    start, end = read_hours(body.start_time, body.end_time)
    require_bookable_hours(day, start, end)
    return _Slot(day, body.rental_mode, _hhmm(start), _hhmm(end), start, end)


def _is_own_address(user: dict | None, email: str) -> bool:
    """Whether a resident gave the verified email address of their own account."""
    if not user:
        return False
    own = (user.get("email") or "").strip().lower()
    return bool(user.get("email_verified") and own and own == email.lower())


def _identify(request: Request, email: str) -> _Sender:
    user = current_user(request)
    if user and has_permission(user, "calendar.manage"):
        return _STAFF
    known = _is_own_address(in_person(user), email)
    base = "" if (known or is_demo_mode()) else email_base_url()
    with pool.connection() as conn:
        can_mail = bool(email and base and get_smtp_config(conn))
    if not known and not can_mail:
        # Nothing proves who sent this, so staff see it but it does not hold the date.
        enforce_visitor_limit(request, "reservation_unverified", 5, 3600)
    return _Sender(known, base if can_mail else "", "" if known else visitor_key(request))


def _require_offered(facility: Row | None, rental_mode: str) -> Row:
    if not facility or not facility["is_active"]:
        raise Refusal("Selected facility is not available for reservation")
    if rental_mode == "hourly" and not facility["hourly_fee"].strip():
        raise Refusal(f"{facility['name']} only supports full-day rentals")
    return facility


def _accepted(facility: Row, body: PublicReservationIn, sender: _Sender) -> dict:
    """The agreement that was accepted, by column. Refuses a renter who did not accept the words that count now."""
    wanted, accepted = facility["agreement"].strip(), body.agreement.strip()
    if wanted and accepted and accepted != wanted:
        raise Conflict("The rental agreement changed meanwhile. Load this page again, read it and accept it.")
    if wanted and not accepted and not sender.staff:
        raise field_error("Read the rental agreement and accept it", "agreement")
    return {"agreement": wanted, "agreed_at": NOW} if wanted and accepted else {}


def quote(facility_id: int, rental_mode: str, start_time: str, end_time: str) -> dict:
    """What a rental would cost, to show before the request is sent."""
    start = end = 0
    if rental_mode == "hourly":
        start, end = read_hours(start_time, end_time)
        require_long_enough(start, end)
    with pool.connection() as conn:
        facility = _require_offered(queries.active_facility(conn, facility_id), rental_mode)
    price = rental_price(facility, rental_mode, end - start)
    deposit = f"includes the {format_cents(price.deposit_cents)} deposit" if price.deposit_cents else ""
    return {
        "total_cents": price.total_cents,
        "total_text": fee_text(price.total_cents),
        "detail": "; ".join(part for part in (price.how, deposit) if part),
    }


def _refuse_too_many_mails(email: str) -> None:
    if not check_public_confirm_email_rate_limit(email, "reservation"):
        raise TooMany(
            f"We already sent several confirmation emails to {email}. Check your inbox and spam folder, or try again in an hour.",
        )


def _save(conn: Conn, facility: Row, slot: _Slot, asked: dict, sender: _Sender, token: str) -> dict:
    """Save the request: waiting for its emailed link when there is a token, or for staff."""
    year = city_today(conn).year
    price = rental_price(facility, slot.rental_mode, slot.end_min - slot.start_min)
    reservation_id = queries.insert_reservation(conn, {
        **asked,
        "reservation_number": f"RES-{year}-{uuid.uuid4().hex[:8].upper()}",
        "facility_id": facility["id"],
        "facility_name": facility["name"],
        "event_date": slot.day,
        "rental_mode": slot.rental_mode,
        "start_time": slot.start_time,
        "end_time": slot.end_time,
        "fee_cents": price.fee_cents,
        "deposit_cents": price.deposit_cents,
        "fee_note": price.how,
        "status": "unconfirmed" if token else "pending",
        "contact_verified": sender.known,
        "client_key": sender.client_key,
        "confirm_token_hash": _hash_token(token) if token else "",
        "confirm_expires_at": datetime.now(UTC) + timedelta(hours=CONFIRM_LINK_HOURS) if token else None,
    })["id"]
    return reservation_dict(queries.number_reservation(conn, reservation_id, year, queries.RESERVATION_COLS))


def request_reservation(body: PublicReservationIn, request: Request) -> dict:
    """What the public page sends: a request for staff to review, once its sender confirmed it by email if we can ask."""
    contact, slot = _clean_contact(body), _read_slot(body)
    sender = _identify(request, contact["requester_email"])
    with pool.connection() as conn, conn.transaction():
        return _take_request(conn, body, contact, slot, sender, (current_user(request) or {}).get("username", ""))


def enter_request(conn: Conn, body: PublicReservationIn, *, actor: str) -> dict:
    """The same request, entered by staff through the assistant, in the caller's transaction."""
    return _take_request(conn, body, _clean_contact(body), _read_slot(body), _STAFF, actor)


def _take_request(conn: Conn, body: PublicReservationIn, contact: dict, slot: _Slot, sender: _Sender, actor: str) -> dict:
    email = contact["requester_email"]
    token = secrets.token_urlsafe(32) if sender.link_base else ""
    facility = _require_offered(queries.lock_facility(conn, body.facility_id), slot.rental_mode)
    # Requests nobody confirmed in time are dropped rather than kept as personal data.
    queries.delete_expired_requests(conn)
    require_slot_available(
        conn, facility["id"], facility["name"], slot.day, slot.rental_mode, slot.start_time, slot.end_time,
        email, contact["requester_phone"], client_key=sender.client_key, known=sender.known, staff=sender.staff,
    )
    if token:
        _refuse_too_many_mails(email)
    asked = {**contact, **_accepted(facility, body, sender), "event_title": body.event_title.strip(), "notes": body.notes.strip()}
    res = _save(conn, facility, slot, asked, sender, token)
    if token:
        if ask_to_confirm(res, f"{sender.link_base}{confirm_link(token)}", conn=conn):
            return {**res, "needs_email_confirmation": True}
        # Email was switched off meanwhile: hand the request to staff as unverified instead of losing it.
        handed_over = queries.stop_waiting_for_link(conn, res["id"])
        res = reservation_dict(handed_over) if handed_over else res
    tell_staff(res, actor=actor, conn=conn)
    held = False
    if sender.known and email:
        held = not check_public_confirm_email_rate_limit(email, "reservation")
        if not held:
            say_received(res, conn=conn)
    return {**res, "needs_email_confirmation": False, **({"receipt_held_back": True} if held else {})}


def find_unconfirmed(token: str) -> dict | None:
    """The request an emailed link was sent for, while the link still works."""
    with pool.connection() as conn:
        row = queries.unconfirmed_request(conn, _hash_token(token))
    return reservation_dict(row) if row else None


def confirm(token: str) -> dict | None:
    """Pass the request on to staff, holding the date. None when the link no longer works."""
    token_hash = _hash_token(token)
    with pool.connection() as conn, conn.transaction():
        facility = queries.lock_facility_of_request(conn, token_hash)
        row = queries.lock_unconfirmed_request(conn, token_hash) if facility else None
        if not facility or not row:
            return None
        if not facility["is_active"] or row["event_date"] < city_today(conn):
            raise Conflict(f"{facility['name']} is no longer available on that date")
        waiting = reservation_dict(row)
        require_slot_available(
            conn, facility["id"], facility["name"], row["event_date"], waiting["rental_mode"], waiting["start_time"],
            waiting["end_time"], waiting["requester_email"], waiting["requester_phone"],
        )
        res = reservation_dict(require_row(queries.confirm_request(conn, waiting["id"])))
        tell_staff(res, actor="", conn=conn)
        say_received(res, conn=conn)
    return res
