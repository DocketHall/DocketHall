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

"""Registering for a program: who may join, who gets a place and who waits, and how a place is confirmed."""
from __future__ import annotations

from dataclasses import dataclass
import secrets

from fastapi import HTTPException, Request

from ... import webhooks
from ...auth.roles import has_permission
from ...auth.sessions import current_user
from ...civic_time import city_today
from ...db import pool
from ...field_errors import REQUIRED, field_error
from ...lookup_guard import NumberGuard
from ...money import parse_fee_cents
from ...public_limits import visitor_key
from ...rows import Conn, Row
from ...words import in_sentence
from . import program_queries as queries
from .program_mail import email_promotions, email_registrant, tell_staff
from .program_models import PublicProgramRegisterIn
from .program_places import (
    EMAIL_CONFIRM_DAYS, HOLD_DAYS, UNCONFIRMED_DAYS, hash_token, hold_until, new_token, release_expired_holds, sweep_expired_holds,
)

MAX_WITHOUT_CAPACITY = 5000
_NUMBERS = NumberGuard("registrations", r"REG-[0-9]{4}-[0-9]{4,}-[0-9A-F]{8}")
MAX_PER_CONTACT = 10
# Registrations nobody has confirmed or paid for, in one program, from one internet address. A family or an office may
# share one.
MAX_UNCONFIRMED_PER_CLIENT = 10

_ALREADY_REGISTERED = "This participant is already registered for this program"


@dataclass(frozen=True)
class _Place:
    """What a newcomer gets: a place, held or not, or a turn on the waitlist."""

    status: str
    fee_amount: str
    is_free: bool
    confirmed: bool  # a free place for a verified address needs nothing more
    hold_days: int | None  # None when nothing is held
    token: str  # confirms the place, or the turn, from the emailed link
    confirm_days: int | None  # how long it is kept without opening that link; None when it need not be opened


@dataclass(frozen=True)
class _Sender:
    """How far we know who is registering."""

    verified: bool  # signed in with this address, which they have proven is theirs
    is_staff: bool
    client_key: str  # whose limit the registration counts toward, or "" for somebody we know

    @property
    def known(self) -> bool:
        return self.verified or self.is_staff


def registration_dict(r: Row, program: Row | None = None) -> dict:
    """A registration as the screens show it, with what `program` says when it is given."""
    return {
        "id": r["id"],
        "registration_number": r["registration_number"],
        "program_id": r["program_id"],
        "participant_name": r["participant_name"],
        "participant_age": r["participant_age"],
        "guardian_name": r["guardian_name"],
        "contact_email": r["contact_email"],
        "contact_phone": r["contact_phone"],
        "emergency_contact": r["emergency_contact"],
        "notes": r["notes"],
        "status": r["status"],
        "fee_amount": r["fee_amount"],
        "payment_status": r["payment_status"],
        "staff_notes": r["staff_notes"],
        "created_at": r["created_at"].isoformat(),
        "updated_at": r["updated_at"].isoformat(),
        "program_title": program["title"] if program else "",
        "schedule_summary": program["schedule_summary"] if program else "",
        "start_date": program["start_date"].isoformat() if program else "",
        "hold_expires_at": hold_until(r),
    }


def _clean_request(body: PublicProgramRegisterIn) -> dict:
    """What was typed, without spaces around it. Refuses a request with no name or no way to reach the family."""
    typed = {name: value.strip() for name, value in body.model_dump(exclude={"confirm_token"}).items()}
    if not typed["participant_name"]:
        raise field_error(REQUIRED, "participant_name")
    if not typed["contact_email"] and not typed["contact_phone"]:
        raise field_error("Please provide a contact email or phone number", "contact_email", "contact_phone")
    return typed


def _lock_open_program(conn: Conn, program_id: int) -> Row:
    program = queries.lock_program(conn, program_id)
    if not program or not program["is_public"]:
        raise HTTPException(status_code=404, detail="Program not found")
    if program["status"] != "open":
        raise HTTPException(status_code=400, detail=f"Registration is currently {in_sentence('program_status', program['status'])} for this program")
    if program["end_date"] and program["end_date"] < city_today(conn):
        raise HTTPException(status_code=400, detail="This program has ended")
    if program["registration_deadline"] and program["registration_deadline"] < city_today(conn):
        raise HTTPException(status_code=400, detail="Registration deadline has passed")
    return program


def _refuse_too_many(conn: Conn, program: Row, typed: dict, client_key: str) -> None:
    program_id, capacity = program["id"], program["capacity"]
    if queries.count_for_contact(conn, program_id, typed["contact_email"], typed["contact_phone"]) >= MAX_PER_CONTACT:
        raise HTTPException(status_code=429, detail="Maximum registrations reached for this contact on this program")
    if client_key and queries.count_unconfirmed_from_client(conn, program_id, client_key) >= MAX_UNCONFIRMED_PER_CLIENT:
        raise HTTPException(
            status_code=429,
            detail="Many registrations from your internet connection are waiting to be confirmed. Open the links we emailed, sign in, or contact city hall.",
        )
    if not client_key or not capacity:
        return
    # Confirmed ones count too, or one person with many mailboxes could take every free place.
    if queries.count_from_client(conn, program_id, client_key) >= max(MAX_UNCONFIRMED_PER_CLIENT, capacity // 2):
        raise HTTPException(
            status_code=429,
            detail="Many places in this program were taken from your internet connection. Sign in, or contact city hall to register.",
        )
    # Nobody can check a phone number here, so made-up ones must not fill a program for a week.
    if not typed["contact_email"] and queries.count_with_phone_only(conn, program_id) >= max(1, capacity // 2):
        raise field_error(
            "Enter an email address, or contact city hall to register. Many people without one are waiting for the city to confirm them.",
            "contact_email",
        )


def _status_for_newcomer(conn: Conn, program: Row) -> str:
    """Whether a newcomer gets a place or waits. Open places belong to the waitlist first."""
    capacity = program["capacity"]
    enrolled = queries.count_registrations(conn, program["id"], "confirmed")
    if not capacity:
        if enrolled >= MAX_WITHOUT_CAPACITY:
            raise HTTPException(status_code=409, detail="Program registration cap reached")
        return "confirmed"
    waiting = queries.count_registrations(conn, program["id"], "waitlisted")
    if enrolled < capacity and not waiting:
        return "confirmed"
    if waiting >= max(50, capacity * 2):
        raise HTTPException(status_code=409, detail="Program waitlist is full")
    return "waitlisted"


def _identify(request: Request, email: str) -> _Sender:
    user = current_user(request) or {}
    verified = bool(email and user.get("email_verified") and (user.get("email") or "").strip().lower() == email.lower())
    is_staff = has_permission(user, "calendar.manage")
    return _Sender(verified, is_staff, "" if verified or is_staff else visitor_key(request))


def _place_for_newcomer(conn: Conn, program: Row, email: str, sender: _Sender) -> _Place:
    status = _status_for_newcomer(conn, program)
    fee = (program["fee_amount"] or "$0.00").strip()
    is_free = parse_fee_cents(fee) == 0
    confirmed = sender.verified and is_free
    if email and not sender.known:
        hold_days = UNCONFIRMED_DAYS if status == "confirmed" else None
        return _Place(status, fee, is_free, confirmed, hold_days, token=new_token(), confirm_days=UNCONFIRMED_DAYS)
    if status != "confirmed" or confirmed:
        return _Place(status, fee, is_free, confirmed, hold_days=None, token="", confirm_days=None)
    token = new_token() if is_free and email else ""
    return _Place(
        status, fee, is_free, confirmed, hold_days=EMAIL_CONFIRM_DAYS if token else HOLD_DAYS, token=token, confirm_days=None
    )


def _save(conn: Conn, program_id: int, typed: dict, place: _Place, sender: _Sender) -> Row:
    year = city_today(conn).year
    registration_id = queries.insert_registration(conn, {
        **typed, "program_id": program_id, "registration_number": f"REG-{year}-{secrets.token_hex(6).upper()}",
        "status": place.status, "fee_amount": place.fee_amount, "payment_status": "waived" if place.is_free else "unpaid",
        "contact_verified": sender.verified, "client_key": sender.client_key,
    })
    return queries.number_registration(
        conn, registration_id, f"REG-{year}-{registration_id:04d}-{secrets.token_hex(4).upper()}",
        token_hash=hash_token(place.token), confirmed=place.confirmed, hold_days=place.hold_days,
        confirm_days=place.confirm_days,
    )


def register(program_id: int, body: PublicProgramRegisterIn, request: Request) -> dict:
    """Give the participant a place, or a turn on the waitlist, and tell them and the staff."""
    typed = _clean_request(body)
    email = typed["contact_email"]
    sender = _identify(request, email)
    with pool.connection() as conn, conn.transaction():
        program = _lock_open_program(conn, program_id)
        promoted = release_expired_holds(conn, program)
        duplicate = queries.is_registered(conn, program_id, typed["participant_name"], email, typed["contact_phone"])
        _refuse_too_many(conn, program, typed, sender.client_key)
        place = _place_for_newcomer(conn, program, email, sender)
        # Saying so to anyone else would tell them who is enrolled. They get a hold like any other, the
        # email says they are already registered, and its link does not keep a second spot.
        if duplicate and sender.verified:
            raise HTTPException(status_code=409, detail=_ALREADY_REGISTERED)
        row = _save(conn, program_id, typed, place, sender)
        email_promotions(conn, promoted, program)
        webhooks.dispatch_webhook_event("program.registered", {
            "registration_number": row["registration_number"], "program_id": program_id,
            "program_title": program["title"], "status": place.status,
        }, conn=conn)
        emailed = email_registrant(conn, row, program, hold_days=place.hold_days, token=place.token, duplicate=duplicate)
        if place.token and not emailed:
            # No link went out, so staff must confirm this spot: allow them the longer hold. A turn on the waitlist stays.
            row = queries.stop_waiting_for_link(conn, row["id"], hold_days=HOLD_DAYS if place.hold_days else None)
        tell_staff(conn, row, program, duplicate=duplicate, actor=(current_user(request) or {}).get("username", ""))
    return {
        **registration_dict(row, program), "confirmation_emailed": bool(place.token and emailed),
        **({"receipt_held_back": True} if emailed is None else {}),
    }


def confirm(program_id: int, token: str) -> dict:
    """Keep the spot, or the turn on the waitlist, that an emailed link was sent for.

    A spot with a fee is then held for the time there is to pay it.
    """
    token_hash = hash_token(token)
    with pool.connection() as conn, conn.transaction():
        program = queries.lock_program(conn, program_id)
        if program and program["status"] == "cancelled":
            raise HTTPException(status_code=400, detail="This program was cancelled")
        if queries.has_kept_another_place(conn, program_id, token_hash):
            raise HTTPException(status_code=409, detail=_ALREADY_REGISTERED)
        row = queries.confirm_by_token(conn, program_id, token_hash, days_to_pay=HOLD_DAYS)
    if not row:
        raise HTTPException(status_code=404, detail="This confirmation link has expired. Register again, or contact the city.")
    return {
        "id": row["id"], "registration_number": row["registration_number"], "program_id": program_id,
        "status": row["status"], "program_title": row["title"], "hold_expires_at": hold_until(row),
        "fee_amount": row["fee_amount"], "payment_status": row["payment_status"],
    }


def _read(number: str) -> Row | None:
    sweep_expired_holds()
    with pool.connection() as conn:
        return queries.registration_by_number(conn, number)


def look_up(typed: str, request: Request) -> dict:
    """A registration by its number, without names, contacts or notes."""
    row = _NUMBERS.find(typed, request, _read)
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    cancelled = row["program_status"] == "cancelled"
    return {
        "id": row["id"],
        "registration_number": row["registration_number"],
        "program_id": row["program_id"],
        # Nobody has a place in a cancelled program. The roster keeps who had one, for refunds or reopening.
        "status": "cancelled" if cancelled else row["status"],
        "program_cancelled": cancelled,
        "fee_amount": row["fee_amount"] or "$0.00",
        "payment_status": row["payment_status"] or "unpaid",
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
        "program_title": row["title"],
        "schedule_summary": row["schedule_summary"],
        "start_date": row["start_date"].isoformat(),
        "hold_expires_at": None if cancelled else hold_until(row),
    }
