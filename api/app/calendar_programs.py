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

import io
import logging
import re
import secrets
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from .audit import record_audit
from .auth import require_not_demo_mode, require_permission
from .blog_utils import validate_optional_email
from .csv_utils import safe_csv_writer
from .db import pool
from .integrations import send_direct_email, send_notification_email
from .registry import require_public_card_enabled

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
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_program_registrations_program
    ON program_registrations(program_id, status, created_at);
"""

_MONEY_RE = re.compile(r"([0-9]+(?:\.[0-9]{1,2})?)")


def _parse_date_opt(val: str | None, label: str = "Date") -> date | None:
    s = (val or "").strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {label} (expected YYYY-MM-DD)") from exc


def _parse_money_cents(raw: str | None) -> int:
    m = _MONEY_RE.search(str(raw or "").replace(",", ""))
    if not m:
        return 0
    return int(round(float(m.group(1)) * 100))


def _row_to_program(r) -> dict:
    capacity = int(r[11] or 0)
    enrolled = int(r[17] or 0)
    waitlist = int(r[18] or 0)
    spots_remaining = max(0, capacity - enrolled) if capacity > 0 else None
    return {
        "id": r[0],
        "title": r[1],
        "category": r[2],
        "description": r[3],
        "instructor": r[4],
        "location": r[5],
        "age_group": r[6],
        "schedule_summary": r[7],
        "start_date": r[8].isoformat() if r[8] else "",
        "end_date": r[9].isoformat() if r[9] else "",
        "registration_deadline": r[10].isoformat() if r[10] else "",
        "capacity": capacity,
        "fee_amount": r[12],
        "is_public": bool(r[13]),
        "status": r[14],
        "created_at": r[15].isoformat() if r[15] else None,
        "updated_at": r[16].isoformat() if r[16] else None,
        "enrolled_count": enrolled,
        "waitlist_count": waitlist,
        "spots_remaining": spots_remaining,
        "is_full": bool(capacity > 0 and enrolled >= capacity),
    }


def _row_to_registration(r) -> dict:
    return {
        "id": r[0],
        "registration_number": r[1],
        "program_id": r[2],
        "participant_name": r[3],
        "participant_age": r[4],
        "guardian_name": r[5],
        "contact_email": r[6],
        "contact_phone": r[7],
        "emergency_contact": r[8],
        "notes": r[9],
        "status": r[10],
        "fee_amount": r[11],
        "payment_status": r[12],
        "staff_notes": r[13],
        "created_at": r[14].isoformat() if r[14] else None,
        "updated_at": r[15].isoformat() if r[15] else None,
        "program_title": r[16] if len(r) > 16 else "",
        "schedule_summary": r[17] if len(r) > 17 else "",
        "start_date": r[18].isoformat() if len(r) > 18 and r[18] else "",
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
    participant_name: str = Field(..., min_length=1, max_length=160)
    participant_age: str = Field("", max_length=40)
    guardian_name: str = Field("", max_length=160)
    contact_email: str = Field("", max_length=254)
    contact_phone: str = Field("", max_length=60)
    emergency_contact: str = Field("", max_length=200)
    notes: str = Field("", max_length=2000)

    @field_validator("contact_email")
    @classmethod
    def _check_contact_email(cls, v: str) -> str:
        return validate_optional_email(v)


class RegistrationPatch(BaseModel):
    status: Literal["confirmed", "waitlisted", "cancelled"] | None = None
    payment_status: Literal["unpaid", "paid", "waived"] | None = None
    staff_notes: str | None = Field(default=None, max_length=20000)


@router.get("/programs/public", dependencies=[Depends(require_public_card_enabled("calendar"))])
def list_public_programs(category: str = Query("", max_length=80)):
    """Publicly list active Parks & Recreation programs with live seat availability."""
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


@router.post("/programs/{program_id}/register", status_code=201, dependencies=[Depends(require_public_card_enabled("calendar"))])
def register_for_program(program_id: int, body: PublicProgramRegisterIn, request: Request):
    """Register a participant for a public program (automatically waitlists if full)."""
    participant_name = body.participant_name.strip()
    if not participant_name:
        raise HTTPException(status_code=400, detail="Participant name is required")
    contact_email = body.contact_email.strip()
    if not contact_email and not body.contact_phone.strip():
        raise HTTPException(status_code=400, detail="Please provide a contact email or phone number")

    with pool.connection() as conn, conn.transaction():
        prog = conn.execute(
            "SELECT id, title, status, is_public, registration_deadline, capacity, fee_amount, schedule_summary, start_date "
            "FROM recreation_programs WHERE id = %s FOR UPDATE",
            (program_id,),
        ).fetchone()
        if not prog or not prog[3]:
            raise HTTPException(status_code=404, detail="Program not found")
        if prog[2] != "open":
            raise HTTPException(status_code=400, detail=f"Registration is currently {prog[2]} for this program")
        if prog[4] and prog[4] < date.today():
            raise HTTPException(status_code=400, detail="Registration deadline has passed")

        dup = conn.execute(
            "SELECT 1 FROM program_registrations "
            "WHERE program_id = %s AND status IN ('confirmed', 'waitlisted') "
            "AND LOWER(participant_name) = LOWER(%s) "
            "AND ((%s <> '' AND LOWER(contact_email) = LOWER(%s)) OR (%s = '' AND contact_phone = %s))",
            (program_id, participant_name, contact_email, contact_email, contact_email, body.contact_phone.strip()),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="This participant is already registered for this program")

        contact_phone = body.contact_phone.strip()
        contact_cnt = conn.execute(
            "SELECT COUNT(*) FROM program_registrations "
            "WHERE program_id = %s AND status IN ('confirmed', 'waitlisted') "
            "AND ((%s <> '' AND LOWER(contact_email) = LOWER(%s)) OR (%s = '' AND contact_phone = %s))",
            (program_id, contact_email, contact_email, contact_email, contact_phone),
        ).fetchone()[0]
        if contact_cnt >= _MAX_REGISTRATIONS_PER_CONTACT:
            raise HTTPException(status_code=429, detail="Maximum registrations reached for this contact on this program")

        enrolled_cnt = conn.execute(
            "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'confirmed'",
            (program_id,),
        ).fetchone()[0]
        capacity = int(prog[5] or 0)
        if capacity == 0 and enrolled_cnt >= _MAX_UNLIMITED_PROGRAM_REGISTRATIONS:
            raise HTTPException(status_code=409, detail="Program registration cap reached")
        if capacity > 0 and enrolled_cnt >= capacity:
            waitlist_cnt = conn.execute(
                "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'waitlisted'",
                (program_id,),
            ).fetchone()[0]
            waitlist_cap = max(50, capacity * 2)
            if waitlist_cnt >= waitlist_cap:
                raise HTTPException(status_code=409, detail="Program waitlist is full")
            reg_status = "waitlisted"
        else:
            reg_status = "confirmed"
        fee_str = (prog[6] or "$0.00").strip()
        pay_status = "waived" if _parse_money_cents(fee_str) == 0 else "unpaid"

        yr = datetime.now(timezone.utc).year
        tmp_num = f"REG-{yr}-{secrets.token_hex(6).upper()}"
        inserted = conn.execute(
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
        ).fetchone()
        reg_id = inserted[0]
        reg_num = f"REG-{yr}-{reg_id:04d}-{secrets.token_hex(4).upper()}"
        row = conn.execute(
            "UPDATE program_registrations SET registration_number = %s WHERE id = %s "
            "RETURNING id, registration_number, program_id, participant_name, participant_age, guardian_name, "
            "contact_email, contact_phone, emergency_contact, notes, status, fee_amount, payment_status, "
            "staff_notes, created_at, updated_at",
            (reg_num, reg_id),
        ).fetchone()

    out = _row_to_registration(row)
    out["program_title"] = prog[1]
    out["schedule_summary"] = prog[7]
    out["start_date"] = prog[8].isoformat() if prog[8] else ""
    try:
        from .webhooks import dispatch_webhook_event
        dispatch_webhook_event("program.registered", {"registration_number": reg_num, "program_id": program_id, "program_title": prog[1], "status": reg_status})
    except Exception:
        pass

    if body.contact_email.strip():
        try:
            from .rate_limit import check_public_confirm_email_rate_limit
            if check_public_confirm_email_rate_limit(body.contact_email):
                status_note = (
                    "Your spot is confirmed."
                    if reg_status == "confirmed"
                    else "The program is currently at capacity, so you have been placed on the waitlist."
                )
                send_direct_email(
                    to_emails=[body.contact_email.strip()],
                    subject=f"Program Registration {reg_num} — {prog[1]}",
                    body=(
                        f"Hello,\n\n"
                        f"Registration Number: {reg_num}\n"
                        f"Program: {prog[1]}\n"
                        f"Schedule: {prog[7] or (prog[8].isoformat() if prog[8] else '')}\n"
                        f"Status: {reg_status.title()}\n"
                        f"Fee: {fee_str} ({pay_status})\n\n"
                        f"{status_note}\n"
                    ),
                    link_path="/#calendar",
                )
        except Exception:
            logger.debug("Program confirmation email failed", exc_info=True)
    send_notification_email(
        "calendar_program_registration",
        f"[DocketHall] New Program Registration: {reg_num} — {prog[1]}",
        f"Participant: {participant_name}\nStatus: {reg_status.title()}\nContact: {body.contact_email.strip() or body.contact_phone.strip()}",
        link_path="/app#calendar-manage/programs",
        request=request,
    )

    return out


@router.get("/programs/registrations/public-lookup", dependencies=[Depends(require_public_card_enabled("calendar"))])
def lookup_public_registration(registration_number: str = Query(..., min_length=3, max_length=64)):
    """Look up a program registration by registration number (PII & staff notes redacted)."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT r.id, r.registration_number, r.program_id, r.status, r.fee_amount, "
            "r.payment_status, r.created_at, r.updated_at, "
            "p.title, p.schedule_summary, p.start_date "
            "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
            "WHERE UPPER(r.registration_number) = UPPER(%s)",
            (registration_number.strip(),),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    return {
        "id": row[0],
        "registration_number": row[1],
        "program_id": row[2],
        "status": row[3],
        "fee_amount": row[4] or "$0.00",
        "payment_status": row[5] or "unpaid",
        "created_at": row[6].isoformat() if row[6] else None,
        "updated_at": row[7].isoformat() if row[7] else None,
        "program_title": row[8] or "",
        "schedule_summary": row[9] or "",
        "start_date": row[10].isoformat() if row[10] else None,
    }


@router.get("/programs")
def list_programs(
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            _PROG_SELECT + "GROUP BY p.id ORDER BY p.start_date DESC, p.id DESC LIMIT %s OFFSET %s",
            (limit, offset),
        ).fetchall()
    return [_row_to_program(r) for r in rows]


@router.post("/programs", status_code=201)
def create_program(body: ProgramIn, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Creating recreation programs")
    s_date = _parse_date_opt(body.start_date, "start_date")
    if not s_date:
        raise HTTPException(status_code=400, detail="Start date is required")
    e_date = _parse_date_opt(body.end_date, "end_date")
    d_date = _parse_date_opt(body.registration_deadline, "registration_deadline")
    with pool.connection() as conn:
        row = conn.execute(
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
        ).fetchone()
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

    with pool.connection() as conn:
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
            "WHERE id = %s RETURNING id",
            (
                clean_title,
                body.category.strip() if body.category is not None else None,
                body.description.strip() if body.description is not None else None,
                body.instructor.strip() if body.instructor is not None else None,
                body.location.strip() if body.location is not None else None,
                body.age_group.strip() if body.age_group is not None else None,
                body.schedule_summary.strip() if body.schedule_summary is not None else None,
                s_date,
                body.end_date is not None,
                e_date,
                body.registration_deadline is not None,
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
        full = conn.execute(_PROG_SELECT + "WHERE p.id = %s GROUP BY p.id", (program_id,)).fetchone()
    record_audit(user["username"], "calendar.program_update", "recreation_programs", str(program_id), f"Updated program #{program_id}")
    return _row_to_program(full)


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
    record_audit(user["username"], "calendar.program_delete", "recreation_programs", str(program_id), f"Deleted program {prog[1]}")
    return {"deleted": True, "id": program_id}


@router.get("/programs/{program_id}/registrations")
def list_program_registrations(
    program_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    with pool.connection() as conn:
        exists = conn.execute("SELECT 1 FROM recreation_programs WHERE id = %s", (program_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Program not found")
        rows = conn.execute(
            "SELECT r.id, r.registration_number, r.program_id, r.participant_name, r.participant_age, "
            "r.guardian_name, r.contact_email, r.contact_phone, r.emergency_contact, r.notes, "
            "r.status, r.fee_amount, r.payment_status, r.staff_notes, r.created_at, r.updated_at, "
            "p.title, p.schedule_summary, p.start_date "
            "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
            "WHERE r.program_id = %s "
            "ORDER BY CASE r.status WHEN 'confirmed' THEN 0 WHEN 'waitlisted' THEN 1 ELSE 2 END, r.created_at ASC "
            "LIMIT %s OFFSET %s",
            (program_id, limit, offset),
        ).fetchall()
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
        w.writerow([r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11].isoformat() if r[11] else ""])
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
    promoted_reg_num = ""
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
        prog_id, old_status = cur[0], cur[1]

        if body.status == "confirmed" and old_status != "confirmed":
            cap = int(prog[0] or 0) if prog else 0
            if cap > 0:
                confirmed_cnt = conn.execute(
                    "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'confirmed'",
                    (prog_id,),
                ).fetchone()[0]
                if confirmed_cnt >= cap:
                    raise HTTPException(status_code=409, detail="Program is already at capacity")

        row = conn.execute(
            "UPDATE program_registrations SET "
            "status = COALESCE(%s, status), "
            "payment_status = COALESCE(%s, payment_status), "
            "staff_notes = COALESCE(%s, staff_notes), "
            "updated_at = now() "
            "WHERE id = %s "
            "RETURNING id, registration_number, program_id, participant_name, participant_age, guardian_name, "
            "contact_email, contact_phone, emergency_contact, notes, status, fee_amount, payment_status, "
            "staff_notes, created_at, updated_at",
            (
                body.status,
                body.payment_status,
                body.staff_notes.strip() if body.staff_notes is not None else None,
                reg_id,
            ),
        ).fetchone()

        # Auto-promote earliest waitlisted participant when a confirmed spot opens
        promoted_info = None
        if old_status == "confirmed" and body.status == "cancelled":
            cap = int(prog[0] or 0) if prog else 0
            confirmed_cnt = conn.execute(
                "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'confirmed'",
                (prog_id,),
            ).fetchone()[0]
            if cap == 0 or confirmed_cnt < cap:
                nxt = conn.execute(
                    "SELECT id, registration_number, participant_name, contact_email FROM program_registrations "
                    "WHERE program_id = %s AND status = 'waitlisted' "
                    "ORDER BY created_at ASC, id ASC LIMIT 1 FOR UPDATE",
                    (prog_id,),
                ).fetchone()
                if nxt:
                    conn.execute(
                        "UPDATE program_registrations SET status = 'confirmed', updated_at = now() WHERE id = %s",
                        (nxt[0],),
                    )
                    promoted_reg_num = nxt[1]
                    promoted_info = (nxt[1], nxt[2] or "", (nxt[3] or "").strip(), prog[1] if prog else "")

    if promoted_info and promoted_info[2]:
        try:
            send_direct_email(
                to_emails=[promoted_info[2]],
                subject=f"Waitlist Spot Confirmed: {promoted_info[0]} — {promoted_info[3]}",
                body=(
                    f"Good news! A spot has opened up in {promoted_info[3]}.\n\n"
                    f"Participant: {promoted_info[1]}\n"
                    f"Registration #: {promoted_info[0]}\n"
                    f"Status: Confirmed\n"
                ),
                link_path="/#calendar",
            )
        except Exception:
            logger.debug("Waitlist promotion email failed", exc_info=True)

    record_audit(user["username"], "calendar.registration_update", "program_registrations", str(reg_id), f"Updated registration #{reg_id}")
    out = _row_to_registration(row)
    if promoted_reg_num:
        out["promoted_registration_number"] = promoted_reg_num
    return out


@router.delete("/programs/registrations/{reg_id}")
def delete_program_registration(reg_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting program registrations")
    promoted_reg_num = ""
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
            "SELECT id, registration_number, program_id, status, payment_status "
            "FROM program_registrations WHERE id = %s FOR UPDATE",
            (reg_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Registration not found")
        if (cur[4] or "").lower() == "paid":
            raise HTTPException(status_code=409, detail="Cannot delete a paid program registration")
        prog_id, old_status = cur[2], cur[3]
        conn.execute("DELETE FROM program_registrations WHERE id = %s", (reg_id,))
        promoted_info = None
        if old_status == "confirmed":
            cap = int(prog[0] or 0) if prog else 0
            confirmed_cnt = conn.execute(
                "SELECT COUNT(*) FROM program_registrations WHERE program_id = %s AND status = 'confirmed'",
                (prog_id,),
            ).fetchone()[0]
            if cap == 0 or confirmed_cnt < cap:
                nxt = conn.execute(
                    "SELECT id, registration_number, participant_name, contact_email FROM program_registrations "
                    "WHERE program_id = %s AND status = 'waitlisted' "
                    "ORDER BY created_at ASC, id ASC LIMIT 1 FOR UPDATE",
                    (prog_id,),
                ).fetchone()
                if nxt:
                    conn.execute(
                        "UPDATE program_registrations SET status = 'confirmed', updated_at = now() WHERE id = %s",
                        (nxt[0],),
                    )
                    promoted_reg_num = nxt[1]
                    promoted_info = (nxt[1], nxt[2] or "", (nxt[3] or "").strip(), prog[1] if prog else "")
    if promoted_info and promoted_info[2]:
        try:
            send_direct_email(
                to_emails=[promoted_info[2]],
                subject=f"Waitlist Spot Confirmed: {promoted_info[0]} — {promoted_info[3]}",
                body=(
                    f"Good news! A spot has opened up in {promoted_info[3]}.\n\n"
                    f"Participant: {promoted_info[1]}\n"
                    f"Registration #: {promoted_info[0]}\n"
                    f"Status: Confirmed\n"
                ),
                link_path="/#calendar",
            )
        except Exception:
            logger.debug("Waitlist promotion email failed", exc_info=True)
    record_audit(user["username"], "calendar.registration_delete", "program_registrations", str(reg_id), f"Deleted registration {cur[1]}")
    out = {"deleted": True, "id": reg_id}
    if promoted_reg_num:
        out["promoted_registration_number"] = promoted_reg_num
    return out
