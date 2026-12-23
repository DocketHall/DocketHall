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

"""Parks & Recreation program catalog, capacity/waitlist registration, and rosters."""

import hashlib
import io
import logging
import re
import secrets
from datetime import date, timedelta
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from ..audit import record_audit
from ..auth.sessions import current_user, require_permission
from ..auth.config import require_not_demo_mode
from ..blog_utils import validate_optional_email
from ..csv_utils import safe_csv_writer
from ..civic_time import city_today
from ..db import pool
from ..field_errors import field_error
from ..money import parse_fee_cents, require_fee
from ..mail import send_direct_email, send_notification_email
from ..registry import require_public_card_enabled
from ..reserve_links import program_path
from .. import webhooks
from ..rate_limit import check_public_confirm_email_rate_limit
from ..paging import cut_page
from .answers import ProgramRegistrationOut, PublicProgramOut, RegistrationLookupOut
from ..rows import Conn, Cursor, returned_row

logger = logging.getLogger(__name__)
router = APIRouter()

PROGRAM_SCHEMA = """
CREATE TABLE IF NOT EXISTS recreation_programs (
    id                      SERIAL PRIMARY KEY,
    title                   TEXT NOT NULL,
    category                TEXT NOT NULL DEFAULT 'Recreation',
    description             TEXT NOT NULL DEFAULT '',
    instructor              TEXT NOT NULL DEFAULT '',
    location                TEXT NOT NULL DEFAULT '',
    age_group               TEXT NOT NULL DEFAULT '',
    schedule_summary        TEXT NOT NULL DEFAULT '',
    start_date              DATE NOT NULL,
    end_date                DATE,
    registration_deadline   DATE,
    capacity                INTEGER NOT NULL DEFAULT 20,
    fee_amount              TEXT NOT NULL DEFAULT '$0.00',
    is_public               BOOLEAN NOT NULL DEFAULT TRUE,
    status                  TEXT NOT NULL DEFAULT 'open',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS program_registrations (
    id                      SERIAL PRIMARY KEY,
    registration_number     TEXT UNIQUE NOT NULL DEFAULT '',
    program_id              INTEGER NOT NULL REFERENCES recreation_programs(id) ON DELETE CASCADE,
    participant_name        TEXT NOT NULL,
    participant_age         TEXT NOT NULL DEFAULT '',
    guardian_name           TEXT NOT NULL DEFAULT '',
    contact_email           TEXT NOT NULL DEFAULT '',
    contact_phone           TEXT NOT NULL DEFAULT '',
    emergency_contact       TEXT NOT NULL DEFAULT '',
    notes                   TEXT NOT NULL DEFAULT '',
    status                  TEXT NOT NULL DEFAULT 'confirmed',
    fee_amount              TEXT NOT NULL DEFAULT '$0.00',
    payment_status          TEXT NOT NULL DEFAULT 'unpaid',
    staff_notes             TEXT NOT NULL DEFAULT '',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    hold_expires_at         TIMESTAMPTZ,
    confirmed_at            TIMESTAMPTZ,
    confirm_token_hash      TEXT NOT NULL DEFAULT ''
);
-- A spot is held until hold_expires_at unless it is paid or confirmed. NULL never expires.
ALTER TABLE program_registrations ADD COLUMN IF NOT EXISTS hold_expires_at TIMESTAMPTZ;
ALTER TABLE program_registrations ADD COLUMN IF NOT EXISTS confirmed_at TIMESTAMPTZ;
ALTER TABLE program_registrations ADD COLUMN IF NOT EXISTS confirm_token_hash TEXT NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_program_registrations_program
    ON program_registrations(program_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_program_registrations_hold
    ON program_registrations(hold_expires_at) WHERE hold_expires_at IS NOT NULL;
"""

def _parse_date_opt(val: str | None, label: str = "Date") -> date | None:
    s = (val or "").strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {label} (expected YYYY-MM-DD)") from exc


def _row_to_program(r) -> dict:
    capacity = int(r["capacity"] or 0)
    enrolled = int(r["enrolled_count"] or 0)
    waitlist = int(r["waitlist_count"] or 0)
    # Open spots belong to the waitlist first, so a program with a waitlist is full to newcomers.
    is_full = capacity > 0 and (enrolled >= capacity or waitlist > 0)
    spots_remaining = (0 if is_full else capacity - enrolled) if capacity > 0 else None
    return {
        "id": r["id"],
        "title": r["title"],
        "category": r["category"],
        "description": r["description"],
        "instructor": r["instructor"],
        "location": r["location"],
        "age_group": r["age_group"],
        "schedule_summary": r["schedule_summary"],
        "start_date": r["start_date"].isoformat() if r["start_date"] else "",
        "end_date": r["end_date"].isoformat() if r["end_date"] else "",
        "registration_deadline": r["registration_deadline"].isoformat() if r["registration_deadline"] else "",
        "capacity": capacity,
        "fee_amount": r["fee_amount"],
        "is_public": bool(r["is_public"]),
        "status": r["status"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "enrolled_count": enrolled,
        "waitlist_count": waitlist,
        "spots_remaining": spots_remaining,
        "is_full": is_full,
    }


# How long an unpaid or unconfirmed spot is held, and how long for a free spot confirmed by email.
_HOLD_DAYS = 7
_EMAIL_CONFIRM_DAYS = 3


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _hold_note(fee_amount: str, days: int, has_link: bool) -> str:
    """What the registrant must do to keep a held spot."""
    if parse_fee_cents(fee_amount) > 0:
        return f"Your spot is held for {days} days. Pay the fee online or at City Hall to keep it."
    if has_link:
        return f"Your spot is held for {days} days. Open the link below and choose Confirm My Spot to keep it."
    return f"Your spot is held for {days} days. Contact the city to confirm it."


def _confirm_link(program_id: int, token: str) -> str:
    page = program_path(program_id, "")
    if not token:
        return page
    return page + "?" + urlencode({"program": program_id, "confirm_registration": token})


def _hold_until(hold_expires_at, status: str, payment_status: str) -> str | None:
    if not hold_expires_at or status != "confirmed" or payment_status == "paid":
        return None
    return hold_expires_at.isoformat()


def _expire_program_holds(conn: Conn, program_id: int, capacity: int) -> list[tuple]:
    """Release spots whose hold ran out, then fill them from the waitlist.

    The caller must hold the row lock on the program. Returns the promotions to email.
    """
    expired = conn.execute(
        "UPDATE program_registrations SET status = 'cancelled', updated_at = now() "
        "WHERE program_id = %s AND status = 'confirmed' AND hold_expires_at < now() "
        "AND confirmed_at IS NULL AND LOWER(payment_status) <> 'paid' RETURNING id, registration_number",
        (program_id,),
    ).fetchall()
    for r in expired:
        reg_id, reg_num = r["id"], r["registration_number"]
        record_audit("system", "calendar.registration_expire", "program_registrations", str(reg_id), f"Released unconfirmed registration {reg_num}", conn=conn)
    return _promote_waitlist(conn, program_id, capacity) if expired else []


def _sweep_program_holds() -> None:
    """Release expired holds in every current program. Runs when programs or rosters are listed."""
    with pool.connection() as conn:
        due = conn.execute(
            "SELECT DISTINCT r.program_id FROM program_registrations r "
            "JOIN recreation_programs p ON p.id = r.program_id "
            "WHERE r.hold_expires_at < now() AND r.status = 'confirmed' AND r.confirmed_at IS NULL "
            "AND LOWER(r.payment_status) <> 'paid' AND p.status <> 'cancelled' AND p.start_date >= %s",
            (city_today(conn),),
        ).fetchall()
    for (program_id,) in due:
        with pool.connection() as conn, conn.transaction():
            # Another request that holds the lock is already releasing this program's spots.
            prog = conn.execute(
                "SELECT capacity, title FROM recreation_programs WHERE id = %s FOR UPDATE SKIP LOCKED",
                (program_id,),
            ).fetchone()
            if not prog:
                continue
            promoted = _expire_program_holds(conn, program_id, int(prog["capacity"] or 0))
            if promoted:
                _email_promotions(promoted, prog["title"], conn=conn)


def _promote_waitlist(conn: Conn, program_id: int, capacity: int, limit: int | None = None) -> list[tuple]:
    """Give open spots to the earliest waitlisted participants (capacity 0 = unlimited).

    The caller must hold the row lock on the program. A spot that is neither paid nor confirmed is
    held for a limited time. Returns (number, participant, email, hold note, link) tuples.
    """
    open_spots = None
    if capacity > 0:
        confirmed = returned_row(conn.execute(
            "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'confirmed'",
            (program_id,),
        ))[0]
        open_spots = max(0, capacity - confirmed)
    if limit is not None:
        open_spots = limit if open_spots is None else min(open_spots, limit)
    waiting = conn.execute(
        "SELECT id, registration_number, participant_name, contact_email, fee_amount, payment_status, confirmed_at "
        "FROM program_registrations "
        "WHERE program_id = %s AND status = 'waitlisted' "
        "ORDER BY created_at ASC, id ASC LIMIT %s FOR UPDATE",
        (program_id, open_spots),
    ).fetchall()
    promoted = []
    for r in waiting:
        reg_id, reg_num, participant = r["id"], r["registration_number"], r["participant_name"]
        email, fee, pay_status = r["contact_email"], r["fee_amount"], r["payment_status"]
        confirmed_at = r["confirmed_at"]
        email = (email or "").strip()
        held = confirmed_at is None and pay_status != "paid"
        token = secrets.token_urlsafe(24) if held and email and parse_fee_cents(fee) == 0 else ""
        conn.execute(
            "UPDATE program_registrations SET status = 'confirmed', confirm_token_hash = %s, "
            "hold_expires_at = CASE WHEN %s THEN now() + make_interval(days => %s) END, updated_at = now() WHERE id = %s",
            (_hash_token(token) if token else "", held, _HOLD_DAYS, reg_id),
        )
        note = _hold_note(fee, _HOLD_DAYS, bool(token)) if held else "Your spot is confirmed."
        promoted.append((reg_num, participant or "", email, note, _confirm_link(program_id, token)))
    return promoted


def _email_promotions(promoted: list[tuple], program_title: str, *, conn: Conn | None = None) -> None:
    for reg_num, participant, email, note, link in promoted:
        if not email:
            continue
        send_direct_email(
            to_emails=[email],
            subject=f"Waitlist Spot Open: {reg_num} — {program_title}",
            body=(
                f"Good news! A spot has opened up in {program_title}.\n\n"
                f"Participant: {participant}\n"
                f"Registration #: {reg_num}\n"
                f"{note}\n"
            ),
            link_path=link,
            conn=conn,
        )


def _row_to_registration(r) -> dict:
    with_program = "program_title" in r.keys()  # noqa: SIM118 - the program's staff list joins these in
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
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "program_title": r["program_title"] if with_program else "",
        "schedule_summary": r["schedule_summary"] if with_program else "",
        "start_date": r["start_date"].isoformat() if with_program and r["start_date"] else "",
        "hold_expires_at": _hold_until(r["hold_expires_at"], r["status"], r["payment_status"]) if with_program else None,
    }


_PROG_SELECT = (
    "SELECT p.id, p.title, p.category, p.description, p.instructor, p.location, "
    "p.age_group, p.schedule_summary, p.start_date, p.end_date, p.registration_deadline, "
    "p.capacity, p.fee_amount, p.is_public, p.status, p.created_at, p.updated_at, "
    "COALESCE(SUM(CASE WHEN r.status = 'confirmed' THEN 1 ELSE 0 END), 0) AS enrolled_count, "
    "COALESCE(SUM(CASE WHEN r.status = 'waitlisted' THEN 1 ELSE 0 END), 0) AS waitlist_count "
    "FROM recreation_programs p "
    "LEFT JOIN program_registrations r ON r.program_id = p.id "
)


class ProgramIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    category: str = Field("Recreation", max_length=80)
    description: str = Field("", max_length=4000)
    instructor: str = Field("", max_length=160)
    location: str = Field("", max_length=200)
    age_group: str = Field("", max_length=100)
    schedule_summary: str = Field("", max_length=240)
    start_date: str = Field(..., max_length=64)
    end_date: str = Field(default="", max_length=64)
    registration_deadline: str = Field(default="", max_length=64)
    capacity: int = Field(20, ge=0, le=10000)
    fee_amount: str = Field("$0.00", max_length=40)
    is_public: bool = True
    status: Literal["open", "closed", "cancelled"] = "open"


class ProgramPatch(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=20000)
    instructor: str | None = Field(default=None, max_length=500)
    location: str | None = Field(default=None, max_length=500)
    age_group: str | None = Field(default=None, max_length=500)
    schedule_summary: str | None = Field(default=None, max_length=20000)
    start_date: str | None = Field(default=None, max_length=64)
    end_date: str | None = Field(default=None, max_length=64)
    registration_deadline: str | None = Field(default=None, max_length=64)
    capacity: int | None = Field(None, ge=0, le=10000)
    fee_amount: str | None = Field(default=None, max_length=500)
    is_public: bool | None = None
    status: Literal["open", "closed", "cancelled"] | None = None


class PublicProgramRegisterIn(BaseModel):
    participant_name: str = Field("", max_length=160)
    participant_age: str = Field("", max_length=40)
    guardian_name: str = Field("", max_length=160)
    contact_email: str = Field("", max_length=254)
    contact_phone: str = Field("", max_length=60)
    emergency_contact: str = Field("", max_length=200)
    notes: str = Field("", max_length=2000)
    # Sent alone, from an emailed link, to confirm an earlier registration in this program.
    confirm_token: str = Field("", max_length=100)

    @field_validator("contact_email")
    @classmethod
    def _check_contact_email(cls, v: str) -> str:
        return validate_optional_email(v)


class RegistrationPatch(BaseModel):
    status: Literal["confirmed", "waitlisted", "cancelled"] | None = None
    payment_status: Literal["unpaid", "paid", "waived"] | None = None
    staff_notes: str | None = Field(default=None, max_length=20000)


@router.get(
    "/programs/public", dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=list[PublicProgramOut],
    response_model_exclude_unset=True,
)
def list_public_programs(category: str = Query("", max_length=80)):
    """Publicly list active Parks & Recreation programs with live seat availability."""
    _sweep_program_holds()
    with pool.connection() as conn:
        if category.strip():
            rows = conn.execute(
                _PROG_SELECT
                + "WHERE p.is_public = TRUE AND p.status != 'cancelled' AND p.category = %s "
                "GROUP BY p.id ORDER BY p.start_date ASC, p.id ASC",
                (category.strip(),),
            ).fetchall()
        else:
            rows = conn.execute(
                _PROG_SELECT
                + "WHERE p.is_public = TRUE AND p.status != 'cancelled' "
                "GROUP BY p.id ORDER BY p.start_date ASC, p.id ASC"
            ).fetchall()
    return [_row_to_program(r) for r in rows]


_MAX_UNLIMITED_PROGRAM_REGISTRATIONS = 5000
_MAX_REGISTRATIONS_PER_CONTACT = 10


_ALREADY_REGISTERED = "This participant is already registered for this program"


def _confirm_registration(program_id: int, token: str) -> dict:
    """Keep the spot of the registration an emailed link was sent for."""
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT 1 FROM recreation_programs WHERE id = %s FOR UPDATE", (program_id,))
        if conn.execute(
            "SELECT 1 FROM program_registrations r JOIN program_registrations o ON o.program_id = r.program_id AND o.id <> r.id "
            "AND LOWER(o.participant_name) = LOWER(r.participant_name) AND LOWER(o.contact_email) = LOWER(r.contact_email) "
            "WHERE r.program_id = %s AND r.confirm_token_hash = %s AND r.confirmed_at IS NULL "
            "AND o.status = 'confirmed' AND (o.confirmed_at IS NOT NULL OR o.payment_status = 'paid')",
            (program_id, _hash_token(token)),
        ).fetchone():
            raise HTTPException(status_code=409, detail=_ALREADY_REGISTERED)
        row = conn.execute(
            "UPDATE program_registrations r SET confirmed_at = COALESCE(r.confirmed_at, now()), hold_expires_at = NULL, "
            "updated_at = now() FROM recreation_programs p "
            "WHERE p.id = r.program_id AND r.program_id = %s AND r.confirm_token_hash = %s AND r.status = 'confirmed' "
            "RETURNING r.id, r.registration_number, r.status, p.title",
            (program_id, _hash_token(token)),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="This confirmation link has expired. Register again, or contact the city.")
    return {"id": row["id"], "registration_number": row["registration_number"], "program_id": program_id, "status": row["status"], "program_title": row["title"], "hold_expires_at": None}


@router.post(
    "/programs/{program_id}/register", status_code=201, dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=ProgramRegistrationOut,
    response_model_exclude_unset=True,
)
def register_for_program(program_id: int, body: PublicProgramRegisterIn, request: Request):  # noqa: C901, PLR0912, PLR0915
    """Register a participant for a public program (automatically waitlists if full).

    A new spot is held for a limited time until it is paid, confirmed from the emailed link, or
    confirmed by staff. The same route accepts that link's token to confirm.
    """
    if body.confirm_token:
        return _confirm_registration(program_id, body.confirm_token)
    participant_name = body.participant_name.strip()
    if not participant_name:
        raise field_error("Participant name is required", "participant_name")
    contact_email = body.contact_email.strip()
    if not contact_email and not body.contact_phone.strip():
        raise field_error("Please provide a contact email or phone number", "contact_email", "contact_phone")

    with pool.connection() as conn, conn.transaction():
        prog = conn.execute(
            "SELECT id, title, status, is_public, registration_deadline, capacity, fee_amount, schedule_summary, start_date "
            "FROM recreation_programs WHERE id = %s FOR UPDATE",
            (program_id,),
        ).fetchone()
        if not prog or not prog["is_public"]:
            raise HTTPException(status_code=404, detail="Program not found")
        if prog["status"] != "open":
            raise HTTPException(status_code=400, detail=f"Registration is currently {prog['status']} for this program")
        if prog["registration_deadline"] and prog["registration_deadline"] < city_today(conn):
            raise HTTPException(status_code=400, detail="Registration deadline has passed")
        promoted = _expire_program_holds(conn, program_id, int(prog["capacity"] or 0))

        dup = conn.execute(
            "SELECT 1 FROM program_registrations "
            "WHERE program_id = %s AND status IN ('confirmed', 'waitlisted') "
            "AND LOWER(participant_name) = LOWER(%s) "
            "AND ((%s <> '' AND LOWER(contact_email) = LOWER(%s)) OR (%s = '' AND contact_phone = %s))",
            (program_id, participant_name, contact_email, contact_email, contact_email, body.contact_phone.strip()),
        ).fetchone()
        contact_phone = body.contact_phone.strip()
        contact_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM program_registrations "
            "WHERE program_id = %s AND status IN ('confirmed', 'waitlisted') "
            "AND ((%s <> '' AND LOWER(contact_email) = LOWER(%s)) OR (%s = '' AND contact_phone = %s))",
            (program_id, contact_email, contact_email, contact_email, contact_phone),
        ))[0]
        if contact_cnt >= _MAX_REGISTRATIONS_PER_CONTACT:
            raise HTTPException(status_code=429, detail="Maximum registrations reached for this contact on this program")

        enrolled_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'confirmed'",
            (program_id,),
        ))[0]
        capacity = int(prog["capacity"] or 0)
        if capacity == 0 and enrolled_cnt >= _MAX_UNLIMITED_PROGRAM_REGISTRATIONS:
            raise HTTPException(status_code=409, detail="Program registration cap reached")
        waitlist_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'waitlisted'",
            (program_id,),
        ))[0]
        if capacity > 0 and (enrolled_cnt >= capacity or waitlist_cnt > 0):
            waitlist_cap = max(50, capacity * 2)
            if waitlist_cnt >= waitlist_cap:
                raise HTTPException(status_code=409, detail="Program waitlist is full")
            reg_status = "waitlisted"
        else:
            reg_status = "confirmed"
        fee_str = (prog["fee_amount"] or "$0.00").strip()
        is_free = parse_fee_cents(fee_str) == 0
        pay_status = "waived" if is_free else "unpaid"
        user = current_user(request) or {}
        email_proven = bool(
            contact_email and user.get("email_verified") and (user.get("email") or "").strip().lower() == contact_email.lower()
        )
        # Saying so to anyone else would tell them who is enrolled. They get a hold like any other, the
        # email says they are already registered, and its link does not keep a second spot.
        if dup and email_proven:
            raise HTTPException(status_code=409, detail=_ALREADY_REGISTERED)
        confirmed_now = is_free and email_proven
        held = reg_status == "confirmed" and not confirmed_now
        token = secrets.token_urlsafe(24) if held and is_free and contact_email else ""
        hold_days = _EMAIL_CONFIRM_DAYS if token else _HOLD_DAYS

        yr = city_today(conn).year
        tmp_num = f"REG-{yr}-{secrets.token_hex(6).upper()}"
        inserted = returned_row(conn.execute(
            "INSERT INTO program_registrations "
            "(registration_number, program_id, participant_name, participant_age, guardian_name, "
            "contact_email, contact_phone, emergency_contact, notes, status, fee_amount, payment_status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                tmp_num,
                program_id,
                participant_name,
                body.participant_age.strip(),
                body.guardian_name.strip(),
                body.contact_email.strip(),
                body.contact_phone.strip(),
                body.emergency_contact.strip(),
                body.notes.strip(),
                reg_status,
                fee_str,
                pay_status,
            ),
        ))
        reg_id = inserted[0]
        reg_num = f"REG-{yr}-{reg_id:04d}-{secrets.token_hex(4).upper()}"
        row = returned_row(conn.execute(
            "UPDATE program_registrations SET registration_number = %s, confirm_token_hash = %s, "
            "confirmed_at = CASE WHEN %s THEN now() END, "
            "hold_expires_at = CASE WHEN %s THEN now() + make_interval(days => %s) END WHERE id = %s "
            "RETURNING id, registration_number, program_id, participant_name, participant_age, guardian_name, "
            "contact_email, contact_phone, emergency_contact, notes, status, fee_amount, payment_status, "
            "staff_notes, created_at, updated_at, hold_expires_at",
            (reg_num, _hash_token(token) if token else "", confirmed_now, held, hold_days, reg_id),
        ))
        _email_promotions(promoted, prog["title"], conn=conn)

        out = _row_to_registration(row)
        hold_expires_at = row["hold_expires_at"]
        out["program_title"] = prog["title"]
        out["schedule_summary"] = prog["schedule_summary"]
        out["start_date"] = prog["start_date"].isoformat() if prog["start_date"] else ""
        webhooks.dispatch_webhook_event("program.registered", {"registration_number": reg_num, "program_id": program_id, "program_title": prog["title"], "status": reg_status}, conn=conn)

        emailed = 0
        if body.contact_email.strip() and check_public_confirm_email_rate_limit(body.contact_email):
            if held:
                status_note = _hold_note(fee_str, hold_days, bool(token))
            elif reg_status == "confirmed":
                status_note = "Your spot is confirmed."
            else:
                status_note = "The program is currently at capacity, so you have been placed on the waitlist."
            if dup:
                status_note += "\n\nThis participant already has a registration for this program with this email address. You need only one."
            emailed = send_direct_email(
                to_emails=[body.contact_email.strip()],
                subject=f"Program Registration {reg_num} — {prog['title']}",
                body=(
                    f"Hello,\n\n"
                    f"Registration Number: {reg_num}\n"
                    f"Program: {prog['title']}\n"
                    f"Schedule: {prog['schedule_summary'] or (prog['start_date'].isoformat() if prog['start_date'] else '')}\n"
                    f"Status: {'Held' if held else reg_status.title()}\n"
                    f"Fee: {fee_str} ({pay_status})\n\n"
                    f"{status_note}\n"
                ),
                link_path=_confirm_link(program_id, token),
                conn=conn,
            )
        if token and not emailed:
            # No link went out, so staff must confirm this spot: allow them the longer hold.
            hold_expires_at += timedelta(days=_HOLD_DAYS - _EMAIL_CONFIRM_DAYS)
            conn.execute(
                "UPDATE program_registrations SET hold_expires_at = %s WHERE id = %s AND hold_expires_at IS NOT NULL",
                (hold_expires_at, reg_id),
            )
        out["hold_expires_at"] = _hold_until(hold_expires_at, reg_status, pay_status)
        out["confirmation_emailed"] = bool(token and emailed)
        send_notification_email(
            "calendar_program_registration",
            f"[DocketHall] New Program Registration: {reg_num} — {prog['title']}",
            f"Participant: {participant_name}\nStatus: {reg_status.title()}\nContact: {body.contact_email.strip() or body.contact_phone.strip()}"
            + ("\nPossible duplicate: this name and contact are already registered." if dup else ""),
            link_path="/app#calendar-manage/programs",
            request=request,
            conn=conn,
        )

    return out


@router.get(
    "/programs/registrations/public-lookup", dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=RegistrationLookupOut,
    response_model_exclude_unset=True,
)
def lookup_public_registration(registration_number: str = Query(..., min_length=3, max_length=64)):
    """Look up a program registration by registration number (PII & staff notes redacted)."""
    _sweep_program_holds()
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT r.id, r.registration_number, r.program_id, r.status, r.fee_amount, "
            "r.payment_status, r.created_at, r.updated_at, "
            "p.title, p.schedule_summary, p.start_date, r.hold_expires_at "
            "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
            "WHERE UPPER(r.registration_number) = UPPER(%s)",
            (registration_number.strip(),),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    return {
        "id": row["id"],
        "registration_number": row["registration_number"],
        "program_id": row["program_id"],
        "status": row["status"],
        "fee_amount": row["fee_amount"] or "$0.00",
        "payment_status": row["payment_status"] or "unpaid",
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "program_title": row["title"] or "",
        "schedule_summary": row["schedule_summary"] or "",
        "start_date": row["start_date"].isoformat() if row["start_date"] else None,
        "hold_expires_at": _hold_until(row["hold_expires_at"], row["status"], row["payment_status"] or "unpaid"),
    }


@router.get("/programs")
def list_programs(
    response: Response,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    _sweep_program_holds()
    with pool.connection() as conn:
        rows = conn.execute(
            _PROG_SELECT + "GROUP BY p.id ORDER BY p.start_date DESC, p.id DESC LIMIT %s OFFSET %s",
            (limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_program(r) for r in rows]


@router.post("/programs", status_code=201)
def create_program(body: ProgramIn, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Creating recreation programs")
    s_date = _parse_date_opt(body.start_date, "start_date")
    if not s_date:
        raise HTTPException(status_code=400, detail="Start date is required")
    e_date = _parse_date_opt(body.end_date, "end_date")
    d_date = _parse_date_opt(body.registration_deadline, "registration_deadline")
    require_fee(body.fee_amount, "fee_amount")
    with pool.connection() as conn:
        row = returned_row(conn.execute(
            "INSERT INTO recreation_programs "
            "(title, category, description, instructor, location, age_group, schedule_summary, "
            "start_date, end_date, registration_deadline, capacity, fee_amount, is_public, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                body.title.strip(),
                body.category.strip() or "Recreation",
                body.description.strip(),
                body.instructor.strip(),
                body.location.strip(),
                body.age_group.strip(),
                body.schedule_summary.strip(),
                s_date,
                e_date,
                d_date,
                body.capacity,
                body.fee_amount.strip() or "$0.00",
                body.is_public,
                body.status,
            ),
        ))
        full = conn.execute(_PROG_SELECT + "WHERE p.id = %s GROUP BY p.id", (row[0],)).fetchone()
    record_audit(user["username"], "calendar.program_create", "recreation_programs", str(row[0]), f"Created program {body.title.strip()}")
    return _row_to_program(full)


@router.patch("/programs/{program_id}")
def update_program(
    program_id: int,
    body: ProgramPatch,
    user: dict = Depends(require_permission("calendar.manage")),
):
    require_not_demo_mode("Updating recreation programs")
    clean_title = None
    if body.title is not None:
        clean_title = body.title.strip()
        if not clean_title:
            raise HTTPException(status_code=400, detail="Program title cannot be empty")
    s_date = _parse_date_opt(body.start_date, "start_date") if body.start_date is not None else None
    e_date = _parse_date_opt(body.end_date, "end_date") if body.end_date is not None else None
    d_date = _parse_date_opt(body.registration_deadline, "registration_deadline") if body.registration_deadline is not None else None

    promoted: list[tuple] = []
    with pool.connection() as conn, conn.transaction():
        if body.fee_amount is not None:
            stored = conn.execute("SELECT fee_amount FROM recreation_programs WHERE id = %s FOR UPDATE", (program_id,)).fetchone()
            # A fee saved before it was checked must not stop other changes.
            if stored and body.fee_amount.strip() != stored[0]:
                require_fee(body.fee_amount, "fee_amount")
        row = conn.execute(
            "UPDATE recreation_programs SET "
            "title = COALESCE(%s, title), "
            "category = COALESCE(%s, category), "
            "description = COALESCE(%s, description), "
            "instructor = COALESCE(%s, instructor), "
            "location = COALESCE(%s, location), "
            "age_group = COALESCE(%s, age_group), "
            "schedule_summary = COALESCE(%s, schedule_summary), "
            "start_date = COALESCE(%s, start_date), "
            "end_date = CASE WHEN %s THEN %s ELSE end_date END, "
            "registration_deadline = CASE WHEN %s THEN %s ELSE registration_deadline END, "
            "capacity = COALESCE(%s, capacity), "
            "fee_amount = COALESCE(%s, fee_amount), "
            "is_public = COALESCE(%s, is_public), "
            "status = COALESCE(%s, status), "
            "updated_at = now() "
            "WHERE id = %s RETURNING id, capacity, status, title",
            (
                clean_title,
                body.category.strip() if body.category is not None else None,
                body.description.strip() if body.description is not None else None,
                body.instructor.strip() if body.instructor is not None else None,
                body.location.strip() if body.location is not None else None,
                body.age_group.strip() if body.age_group is not None else None,
                body.schedule_summary.strip() if body.schedule_summary is not None else None,
                s_date,
                "end_date" in body.model_fields_set,
                e_date,
                "registration_deadline" in body.model_fields_set,
                d_date,
                body.capacity,
                body.fee_amount.strip() if body.fee_amount is not None else None,
                body.is_public,
                body.status,
                program_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Program not found")
        if body.capacity is not None and row["status"] != "cancelled":
            promoted = _promote_waitlist(conn, program_id, int(row["capacity"] or 0))
        full = conn.execute(_PROG_SELECT + "WHERE p.id = %s GROUP BY p.id", (program_id,)).fetchone()
        _email_promotions(promoted, row["title"], conn=conn)
    record_audit(user["username"], "calendar.program_update", "recreation_programs", str(program_id), f"Updated program #{program_id}" + (f"; confirmed {len(promoted)} from the waitlist" if promoted else ""))
    out = _row_to_program(full)
    if promoted:
        out["promoted_registration_numbers"] = [p[0] for p in promoted]
    return out


@router.delete("/programs/{program_id}")
def delete_program(program_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting recreation programs")
    with pool.connection() as conn, conn.transaction():
        prog = conn.execute(
            "SELECT id, title FROM recreation_programs WHERE id = %s FOR UPDATE",
            (program_id,),
        ).fetchone()
        if not prog:
            raise HTTPException(status_code=404, detail="Program not found")
        paid = conn.execute(
            "SELECT 1 FROM program_registrations "
            "WHERE program_id = %s AND LOWER(payment_status) = 'paid' LIMIT 1",
            (program_id,),
        ).fetchone()
        if paid:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete a program with paid registrations; cancel or close it instead",
            )
        conn.execute("DELETE FROM recreation_programs WHERE id = %s", (program_id,))
    record_audit(user["username"], "calendar.program_delete", "recreation_programs", str(program_id), f"Deleted program {prog['title']}")
    return {"deleted": True, "id": program_id}


@router.get("/programs/{program_id}/registrations")
def list_program_registrations(
    response: Response,
    program_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    _sweep_program_holds()
    with pool.connection() as conn:
        exists = conn.execute("SELECT 1 FROM recreation_programs WHERE id = %s", (program_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Program not found")
        rows = conn.execute(
            "SELECT r.id, r.registration_number, r.program_id, r.participant_name, r.participant_age, "
            "r.guardian_name, r.contact_email, r.contact_phone, r.emergency_contact, r.notes, "
            "r.status, r.fee_amount, r.payment_status, r.staff_notes, r.created_at, r.updated_at, "
            "p.title AS program_title, p.schedule_summary, p.start_date, r.hold_expires_at "
            "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
            "WHERE r.program_id = %s "
            "ORDER BY CASE r.status WHEN 'confirmed' THEN 0 WHEN 'waitlisted' THEN 1 ELSE 2 END, r.created_at ASC "
            "LIMIT %s OFFSET %s",
            (program_id, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_registration(r) for r in rows]


@router.get("/programs/{program_id}/registrations/export")
def export_program_roster_csv(
    program_id: int,
    user: dict = Depends(require_permission("calendar.manage")),
):
    with pool.connection() as conn:
        prog = conn.execute("SELECT title FROM recreation_programs WHERE id = %s", (program_id,)).fetchone()
        if not prog:
            raise HTTPException(status_code=404, detail="Program not found")
        rows = conn.execute(
            "SELECT registration_number, participant_name, participant_age, guardian_name, "
            "contact_email, contact_phone, emergency_contact, status, fee_amount, payment_status, notes, created_at "
            "FROM program_registrations WHERE program_id = %s ORDER BY created_at ASC LIMIT 10000",
            (program_id,),
        ).fetchall()

    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow([
        "Registration #", "Participant", "Age", "Guardian", "Email", "Phone",
        "Emergency Contact", "Status", "Fee", "Payment Status", "Notes", "Registered At",
    ])
    for r in rows:
        w.writerow([r["registration_number"], r["participant_name"], r["participant_age"], r["guardian_name"], r["contact_email"], r["contact_phone"], r["emergency_contact"], r["status"], r["fee_amount"], r["payment_status"], r["notes"], r["created_at"].isoformat() if r["created_at"] else ""])
    buf.seek(0)
    record_audit(
        user["username"],
        "calendar.program_roster_export",
        "recreation_programs",
        str(program_id),
        f"Exported roster CSV ({len(rows)} row(s)) for '{prog[0]}'",
    )
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", prog[0]).strip("_") or f"program_{program_id}"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_slug}_roster.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.patch("/programs/registrations/{reg_id}")
def update_program_registration(
    reg_id: int,
    body: RegistrationPatch,
    user: dict = Depends(require_permission("calendar.manage")),
):
    require_not_demo_mode("Updating program registrations")
    with pool.connection() as conn, conn.transaction():
        # Lock parent recreation_programs row before child program_registrations to match register_for_program lock order
        prog_ref = conn.execute(
            "SELECT program_id FROM program_registrations WHERE id = %s",
            (reg_id,),
        ).fetchone()
        if not prog_ref:
            raise HTTPException(status_code=404, detail="Registration not found")
        prog = conn.execute(
            "SELECT capacity, title FROM recreation_programs WHERE id = %s FOR UPDATE",
            (prog_ref[0],),
        ).fetchone()
        cur = conn.execute(
            "SELECT program_id, status FROM program_registrations WHERE id = %s FOR UPDATE",
            (reg_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Registration not found")
        prog_id, old_status = cur["program_id"], cur["status"]

        if body.status == "confirmed" and old_status != "confirmed":
            cap = int(prog["capacity"] or 0) if prog else 0
            if cap > 0:
                confirmed_cnt = returned_row(conn.execute(
                    "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'confirmed'",
                    (prog_id,),
                ))[0]
                if confirmed_cnt >= cap:
                    raise HTTPException(status_code=409, detail="Program is already at capacity")

        # A spot staff confirm, or whose fee they settle, no longer expires.
        staff_confirmed = body.status == "confirmed" or body.payment_status in ("paid", "waived")
        row = returned_row(conn.execute(
            "UPDATE program_registrations SET "
            "status = COALESCE(%s, status), "
            "payment_status = COALESCE(%s, payment_status), "
            "staff_notes = COALESCE(%s, staff_notes), "
            "confirmed_at = CASE WHEN %s THEN COALESCE(confirmed_at, now()) ELSE confirmed_at END, "
            "hold_expires_at = CASE WHEN %s THEN NULL ELSE hold_expires_at END, "
            "updated_at = now() "
            "WHERE id = %s "
            "RETURNING id, registration_number, program_id, participant_name, participant_age, guardian_name, "
            "contact_email, contact_phone, emergency_contact, notes, status, fee_amount, payment_status, "
            "staff_notes, created_at, updated_at, hold_expires_at",
            (
                body.status,
                body.payment_status,
                body.staff_notes.strip() if body.staff_notes is not None else None,
                staff_confirmed,
                staff_confirmed,
                reg_id,
            ),
        ))

        # Auto-promote earliest waitlisted participant when a confirmed spot opens
        promoted = []
        if old_status == "confirmed" and body.status == "cancelled":
            promoted = _promote_waitlist(conn, prog_id, int(prog["capacity"] or 0) if prog else 0, limit=1)
        _email_promotions(promoted, prog["title"] if prog else "", conn=conn)

    record_audit(user["username"], "calendar.registration_update", "program_registrations", str(reg_id), f"Updated registration #{reg_id}")
    out = _row_to_registration(row)
    out["hold_expires_at"] = _hold_until(row["hold_expires_at"], row["status"], row["payment_status"])
    if promoted:
        out["promoted_registration_number"] = promoted[0][0]
    return out


def program_registration_items(cur: Cursor) -> list[dict]:
    """Recent program registrations, for the notification bell."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT r.id, r.registration_number, p.title, r.participant_name, r.status, r.created_at
        FROM program_registrations r
        JOIN recreation_programs p ON p.id = r.program_id
        WHERE r.created_at > now() - interval '14 days'
        ORDER BY r.id DESC
        LIMIT 20
        """
    )
    for r in cur.fetchall():
        reg_id, reg_num, ptitle = r["id"], r["registration_number"], r["title"]
        pname, st, created_at = r["participant_name"], r["status"], r["created_at"]
        items.append({
            "key": f"program-reg-{reg_id}",
            "category": "calendar",
            "badge": "Program Reg",
            "severity": "action",
            "title": f"{reg_num} · {ptitle}",
            "detail": f"{pname} ({st})",
            "route": "#calendar-manage/programs",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
