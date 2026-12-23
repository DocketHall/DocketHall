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

"""City Calendar & Configurable Facility Reservations module."""
from datetime import date, datetime, timedelta, UTC
import hashlib
import re
import secrets
from typing import Literal
from urllib.parse import urlencode
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, field_validator

from ..money import format_dollars, parse_plain_cents, require_fee, require_plain_amount
from ..audit import record_audit
from ..auth.sessions import current_user, require_permission
from ..auth.roles import has_permission
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..blog_utils import validate_email_field
from ..civic_time import city_timezone, city_today
from ..confirm_pages import email_link_page
from ..db import pool
from ..field_errors import field_error
from ..public_limits import enforce_visitor_limit
from ..rate_limit import check_public_confirm_email_rate_limit
from ..registry import is_feature_enabled, is_public_card_enabled, require_public_card_enabled
from ..reserve_links import facility_path
from ..mail import get_app_base_url, send_direct_email, send_notification_email
from ..mail_server import get_smtp_config
from .events import delete_event, insert_event, update_event
from .programs import PROGRAM_SCHEMA, router as _programs_router
from .spots import SPOT_SCHEMA
from ..locks import AdvisoryLock
from ..paging import cut_page

router = APIRouter(prefix="/api/calendar", tags=["calendar"])
# Facilities, programs and their bookings belong to the Reservations module.
rentals_router = APIRouter(prefix="/api/calendar", tags=["reservations"])

# Statuses staff can set. A request waiting for its email link is "unconfirmed" until the requester opens it.

PAYMENT_STATUSES = ("unpaid", "paid", "waived")
EVENT_CATEGORIES = ("Community Event", "Holiday / Closure", "Public Works", "Public Hearing", "Other")

SCHEMA = """
CREATE TABLE IF NOT EXISTS reservable_facilities (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL UNIQUE,
    description    TEXT NOT NULL DEFAULT '',
    daily_fee      TEXT NOT NULL DEFAULT '$0.00',
    hourly_fee     TEXT NOT NULL DEFAULT '',
    deposit_amount TEXT NOT NULL DEFAULT '',
    capacity       TEXT NOT NULL DEFAULT '',
    rules          TEXT NOT NULL DEFAULT '',
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE reservable_facilities ADD COLUMN IF NOT EXISTS hourly_fee TEXT NOT NULL DEFAULT '';
ALTER TABLE reservable_facilities ADD COLUMN IF NOT EXISTS deposit_amount TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS facility_reservations (
    id                 BIGSERIAL PRIMARY KEY,
    reservation_number TEXT NOT NULL UNIQUE,
    facility_id        BIGINT NOT NULL REFERENCES reservable_facilities(id) ON DELETE CASCADE,
    facility_name      TEXT NOT NULL DEFAULT '',
    event_date         DATE NOT NULL,
    rental_mode        TEXT NOT NULL DEFAULT 'full_day',
    start_time         TEXT NOT NULL DEFAULT '',
    end_time           TEXT NOT NULL DEFAULT '',
    event_title        TEXT NOT NULL DEFAULT '',
    requester_name     TEXT NOT NULL,
    requester_email    TEXT NOT NULL DEFAULT '',
    requester_phone    TEXT NOT NULL DEFAULT '',
    notes              TEXT NOT NULL DEFAULT '',
    fee_amount         TEXT NOT NULL DEFAULT '',
    payment_status     TEXT NOT NULL DEFAULT 'unpaid',
    status             TEXT NOT NULL DEFAULT 'pending',
    staff_notes        TEXT NOT NULL DEFAULT '',
    reviewed_by        TEXT NOT NULL DEFAULT '',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS rental_mode TEXT NOT NULL DEFAULT 'full_day';
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS start_time TEXT NOT NULL DEFAULT '';
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS end_time TEXT NOT NULL DEFAULT '';
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS contact_verified BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS confirm_token_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS confirm_expires_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS facility_res_date_idx ON facility_reservations(facility_id, event_date, status);
CREATE TABLE IF NOT EXISTS calendar_events (
    id          BIGSERIAL PRIMARY KEY,
    title       TEXT NOT NULL,
    event_date  DATE NOT NULL,
    start_time  TEXT NOT NULL DEFAULT '',
    end_time    TEXT NOT NULL DEFAULT '',
    location    TEXT NOT NULL DEFAULT '',
    category    TEXT NOT NULL DEFAULT 'Community Event',
    description TEXT NOT NULL DEFAULT '',
    is_public   BOOLEAN NOT NULL DEFAULT TRUE,
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS calendar_events_date_idx ON calendar_events(event_date);
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.CALENDAR_SCHEMA,))
        conn.execute(SCHEMA)
        conn.execute(PROGRAM_SCHEMA)
        conn.execute(SPOT_SCHEMA)


def _row_to_facility(r) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "description": r["description"],
        "daily_fee": r["daily_fee"],
        "hourly_fee": r["hourly_fee"],
        "deposit_amount": r["deposit_amount"],
        "capacity": r["capacity"],
        "rules": r["rules"],
        "is_active": bool(r["is_active"]),
        "sort_order": r["sort_order"],
    }


def _row_to_reservation(r) -> dict:
    return {
        "id": r["id"],
        "reservation_number": r["reservation_number"],
        "facility_id": r["facility_id"],
        "facility_name": r["facility_name"],
        "event_date": r["event_date"].isoformat() if r["event_date"] else None,
        "rental_mode": r["rental_mode"] or "full_day",
        "start_time": r["start_time"] or "",
        "end_time": r["end_time"] or "",
        "event_title": r["event_title"],
        "requester_name": r["requester_name"],
        "requester_email": r["requester_email"],
        "requester_phone": r["requester_phone"],
        "notes": r["notes"],
        "fee_amount": r["fee_amount"],
        "payment_status": r["payment_status"],
        "status": r["status"],
        "staff_notes": r["staff_notes"],
        "reviewed_by": r["reviewed_by"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "contact_verified": bool(r["contact_verified"]),
    }


def _row_to_event(r) -> dict:
    return {
        "id": r["id"],
        "title": r["title"],
        "event_date": r["event_date"].isoformat() if r["event_date"] else None,
        "start_time": r["start_time"],
        "end_time": r["end_time"],
        "location": r["location"],
        "category": r["category"],
        "description": r["description"],
        "is_public": bool(r["is_public"]),
        "created_by": r["created_by"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }


_FAC_COLS = "id, name, description, daily_fee, hourly_fee, deposit_amount, capacity, rules, is_active, sort_order"

_RES_COLS = (
    "id, reservation_number, facility_id, facility_name, event_date, "
    "rental_mode, start_time, end_time, event_title, "
    "requester_name, requester_email, requester_phone, notes, fee_amount, "
    "payment_status, status, staff_notes, reviewed_by, created_at, updated_at, contact_verified"
)


class FacilityIn(BaseModel):
    name: str = Field(..., max_length=200)
    description: str = Field("", max_length=5000)
    daily_fee: str = Field("$0.00", max_length=32)
    hourly_fee: str = Field("", max_length=32)
    deposit_amount: str = Field("", max_length=32)
    capacity: str = Field("", max_length=64)
    rules: str = Field("", max_length=10000)
    is_active: bool = True
    sort_order: int = 0


class FacilityPatch(BaseModel):
    name: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=5000)
    daily_fee: str | None = Field(None, max_length=32)
    hourly_fee: str | None = Field(None, max_length=32)
    deposit_amount: str | None = Field(None, max_length=32)
    capacity: str | None = Field(None, max_length=64)
    rules: str | None = Field(None, max_length=10000)
    is_active: bool | None = None
    sort_order: int | None = None


class PublicReservationIn(BaseModel):
    facility_id: int
    event_date: str = Field(..., max_length=20)
    rental_mode: Literal["full_day", "hourly"] = "full_day"
    start_time: str = Field("", max_length=16)
    end_time: str = Field("", max_length=16)
    event_title: str = Field("", max_length=200)
    requester_name: str = Field(..., min_length=1, max_length=160)
    requester_email: str = Field("", max_length=254)
    requester_phone: str = Field("", max_length=60)
    notes: str = Field("", max_length=2000)

    _validate_requester_email = field_validator("requester_email")(validate_email_field)


class ReservationPatch(BaseModel):
    status: Literal["pending", "approved", "declined", "cancelled"] | None = None
    payment_status: Literal["unpaid", "paid", "waived"] | None = None
    fee_amount: str | None = Field(None, max_length=64)
    staff_notes: str | None = Field(None, max_length=5000)


class CalendarEventIn(BaseModel):
    title: str = Field(..., max_length=200)
    event_date: str = Field(..., max_length=20)
    start_time: str = Field("", max_length=32)
    end_time: str = Field("", max_length=32)
    location: str = Field("", max_length=200)
    category: str = Field("Community Event", max_length=100)
    description: str = Field("", max_length=5000)
    is_public: bool = True


_CLOCK_RE = re.compile(r"(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*(?:([ap])\.?\s*m\b\.?)?", re.IGNORECASE)


def _parse_clock(raw: str) -> tuple[int, int] | None:
    """Read the first time in free text ("10:30 PM", "19:00", "7 pm") as 24-hour (hour, minute).

    A bare number without minutes or AM/PM is not treated as a time.
    """
    m = _CLOCK_RE.match((raw or "").strip())
    if not m or (m.group(2) is None and m.group(3) is None):
        return None
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3):
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if m.group(3).lower() == "p" else 0)
    if hour > 23 or minute > 59:
        return None
    return hour, minute


def _parse_date(val: str, label: str = "Date") -> date:
    try:
        return date.fromisoformat(val.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{label} must be YYYY-MM-DD") from None


# ------------------------------------------------------------------ public endpoints
@router.get("/public", dependencies=[Depends(require_public_card_enabled("calendar"))])
def get_public_calendar(month: str = Query("", max_length=16)):
    """Return public meetings, city events, approved facility bookings, and reservable facilities."""
    if month:
        try:
            parts = month.strip().split("-")
            y, m = int(parts[0]), int(parts[1])
            start_dt = date(y, m, 1)
            end_dt = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="month must be YYYY-MM") from exc
    else:
        today = city_today()
        start_dt = date(today.year, today.month, 1)
        end_dt = date(today.year + 1, 1, 1) if today.month == 12 else date(today.year, today.month + 1, 1)

    with pool.connection() as conn:
        fac_rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM reservable_facilities WHERE is_active = TRUE ORDER BY sort_order ASC, name ASC"
            ).format(sql.SQL(_FAC_COLS))
        ).fetchall()
        facilities = [_row_to_facility(r) for r in fac_rows]

        ev_rows = conn.execute(
            "SELECT id, title, event_date, start_time, end_time, location, category, description "
            "FROM calendar_events "
            "WHERE is_public = TRUE AND event_date >= %s AND event_date < %s "
            "ORDER BY event_date ASC, start_time ASC, id ASC",
            (start_dt, end_dt),
        ).fetchall()

        res_rows = conn.execute(
            "SELECT id, facility_id, facility_name, event_date, rental_mode, start_time, end_time "
            "FROM facility_reservations "
            "WHERE status = 'approved' AND event_date >= %s AND event_date < %s "
            "ORDER BY event_date ASC, start_time ASC, id ASC",
            (start_dt, end_dt),
        ).fetchall()

        if not is_feature_enabled("reservations", "reservations"):
            facilities, res_rows = [], []

        # Include finalized agendas on the City Calendar only when Agendas is publicly enabled
        if is_public_card_enabled("agendas"):
            ag_rows = conn.execute(
                "SELECT id, title, body, meeting_date, meeting_time "
                "FROM agendas "
                "WHERE (finalized_at IS NOT NULL OR LOWER(status) LIKE 'finalized%%') "
                "  AND meeting_date >= %s AND meeting_date < %s "
                "ORDER BY meeting_date ASC, id ASC",
                (start_dt, end_dt),
            ).fetchall()
        else:
            ag_rows = []

    items: list[dict] = []
    for r in ag_rows:
        items.append({
            "uid": f"agenda-{r['id']}",
            "kind": "meeting",
            "title": f"{r['body']}: {r['title']}" if r["body"] else r["title"],
            "event_date": r["meeting_date"].isoformat(),
            "start_time": r["meeting_time"] or "",
            "location": "",
            "category": "Public Meeting",
            "description": "Finalized meeting agenda published on Public Portal.",
        })
    for r in ev_rows:
        items.append({
            "uid": f"event-{r['id']}",
            "kind": "event",
            "title": r["title"],
            "event_date": r["event_date"].isoformat(),
            "start_time": r["start_time"] or "",
            "end_time": r["end_time"] or "",
            "location": r["location"] or "",
            "category": r["category"] or "Community Event",
            "description": r["description"] or "",
        })
    booked_slots: list[dict] = []
    for r in res_rows:
        r_mode = r["rental_mode"] or "full_day"
        r_start = r["start_time"] or ""
        r_end = r["end_time"] or ""
        booked_slots.append({
            "facility_id": r["facility_id"],
            "facility_name": r["facility_name"],
            "event_date": r["event_date"].isoformat(),
            "rental_mode": r_mode,
            "start_time": r_start,
            "end_time": r_end,
        })
        time_label = f"{r_start}-{r_end}" if (r_mode == "hourly" and r_start and r_end) else "All Day"
        items.append({
            "uid": f"res-{r['id']}",
            "kind": "reservation",
            "title": f"{r['facility_name']} — Reserved",
            "event_date": r["event_date"].isoformat(),
            "start_time": time_label,
            "location": r["facility_name"],
            "category": "Facility Reserved",
            "description": "",
        })

    items.sort(key=lambda x: (x["event_date"], _parse_clock(x.get("start_time") or "") or (-1, 0), x.get("start_time") or ""))
    return {
        "month": start_dt.strftime("%Y-%m"),
        "facilities": facilities,
        "items": items,
        "booked_slots": booked_slots,
    }


def parse_hhmm_minutes(raw: str, label: str) -> int:
    clean = (raw or "").strip()
    parts = clean.split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise HTTPException(status_code=400, detail=f"{label} must be HH:MM")
    h, m = int(parts[0]), int(parts[1])
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise HTTPException(status_code=400, detail=f"{label} must be a valid 24-hour time")
    return h * 60 + m


_FACILITY_FEE_CHECKS = (
    ("daily_fee", require_fee),
    ("hourly_fee", require_plain_amount),
    ("deposit_amount", require_plain_amount),
)


def find_reservation_conflict(
    conn,
    facility_id: int,
    ev_date,
    rental_mode: str,
    start_time: str = "",
    end_time: str = "",
    exclude_id: int | None = None,
    include_pending: bool = False,
    include_number: bool = True,
) -> tuple[str, str] | None:
    """Return (reservation_number, detail_suffix) if an existing reservation conflicts, else None.

    A pending request blocks the slot only when we know who sent it (``contact_verified``).
    """
    statuses = ("approved", "pending") if include_pending else ("approved",)
    sql = (
        "SELECT id, reservation_number, rental_mode, start_time, end_time FROM facility_reservations "
        "WHERE facility_id = %s AND event_date = %s AND status = ANY(%s) "
        "AND (status = 'approved' OR contact_verified)"
    )
    params: list = [facility_id, ev_date, list(statuses)]
    if exclude_id is not None:
        sql += " AND id <> %s"
        params.append(exclude_id)
    existing = conn.execute(sql, tuple(params)).fetchall()
    req_mode = rental_mode or "full_day"
    start_min = parse_hhmm_minutes(start_time, "Start time") if (req_mode == "hourly" and start_time) else 0
    end_min = parse_hhmm_minutes(end_time, "End time") if (req_mode == "hourly" and end_time) else 24 * 60
    for r in existing:
        ex_num, ex_mode, ex_start, ex_end = r["reservation_number"], r["rental_mode"], r["start_time"], r["end_time"]
        num_part = f" ({ex_num})" if include_number else ""
        if (ex_mode or "full_day") == "full_day" or req_mode == "full_day":
            return ex_num, f"already has a conflicting reservation{num_part} on {ev_date}"
        ex_s = parse_hhmm_minutes(ex_start, "Existing start") if ex_start else 0
        ex_e = parse_hhmm_minutes(ex_end, "Existing end") if ex_end else 24 * 60
        if start_min < ex_e and end_min > ex_s:
            return ex_num, f"is already reserved{num_part} from {ex_start} to {ex_end} on {ev_date}"
    return None


def compute_reservation_fee(rental_mode: str, start_min: int, end_min: int, daily_fee: str, hourly_fee: str, deposit_amount: str) -> str:
    if rental_mode == "hourly":
        hours = (end_min - start_min) / 60.0
        rate = parse_plain_cents(hourly_fee)
        # No rate, or "Free", is quoted as written.
        base = format_dollars(rate * hours / 100) if rate else (hourly_fee or "$0.00")
    else:
        base = daily_fee or "$0.00"
    dep = (deposit_amount or "").strip()
    if parse_plain_cents(dep):
        return f"{base} + {dep} deposit"
    return base


@router.get("/public/ics", dependencies=[Depends(require_public_card_enabled("calendar"))])
def download_event_ics(kind: Literal["meeting", "event"], item_id: int):
    if kind == "meeting" and not is_public_card_enabled("agendas"):
        raise HTTPException(status_code=404, detail="Meeting not found")
    with pool.connection() as conn:
        if kind == "meeting":
            row = conn.execute(
                "SELECT title, meeting_date, meeting_time, body FROM agendas "
                "WHERE id = %s AND (finalized_at IS NOT NULL OR STARTS_WITH(LOWER(status), 'finalized')) "
                "AND meeting_date IS NOT NULL",
                (item_id,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Meeting not found")
            title, ev_date, start_t, desc = row["title"], row["meeting_date"], row["meeting_time"] or "", row["body"] or ""
            end_t = ""
            loc = "City Hall"
        else:
            row = conn.execute(
                "SELECT title, event_date, start_time, location, description, end_time "
                "FROM calendar_events WHERE id = %s AND is_public = TRUE",
                (item_id,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Event not found")
            title, ev_date, start_t, loc, desc = row["title"], row["event_date"], row["start_time"] or "", row["location"] or "City Hall", row["description"] or ""
            end_t = row["end_time"] or ""

        tz = city_timezone(conn)

    start_clock = _parse_clock(start_t)
    if start_clock:
        # Emit UTC instants so the event is correct whatever zone the resident's calendar uses.
        def _utc(local: datetime) -> str:
            return local.replace(tzinfo=tz).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")

        start_local = datetime(ev_date.year, ev_date.month, ev_date.day, *start_clock)
        end_clock = _parse_clock(end_t)
        if end_clock:
            end_local = datetime(ev_date.year, ev_date.month, ev_date.day, *end_clock)
            if end_local <= start_local:
                end_local += timedelta(days=1)
        else:
            end_local = start_local + timedelta(hours=1)
        dtstart = f"DTSTART:{_utc(start_local)}"
        dtend = f"DTEND:{_utc(end_local)}"
    else:
        dtstart = f"DTSTART;VALUE=DATE:{ev_date.strftime('%Y%m%d')}"
        # An all-day DTEND is exclusive.
        dtend = f"DTEND;VALUE=DATE:{(ev_date + timedelta(days=1)).strftime('%Y%m%d')}"

    def _ics_esc(s: str) -> str:
        return (
            str(s or "")
            .replace("\r\n", "\n")
            .replace("\r", "\n")
            .replace("\\", "\\\\")
            .replace(",", "\\,")
            .replace(";", "\\;")
            .replace("\n", "\\n")
        )

    ics = "\r\n".join([
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//DocketHall//City Calendar//EN",
        "BEGIN:VEVENT",
        f"UID:{kind}-{item_id}@dockethall",
        f"DTSTAMP:{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}",
        dtstart,
        dtend,
        f"SUMMARY:{_ics_esc(title)}",
        f"LOCATION:{_ics_esc(loc)}",
        f"DESCRIPTION:{_ics_esc(desc)}",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ])
    return Response(
        content=ics.encode("utf-8"),
        media_type="text/calendar",
        headers={
            "Content-Disposition": f'attachment; filename="{kind}-{item_id}.ics"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@rentals_router.get("/reservations/public-lookup", dependencies=[Depends(require_public_card_enabled("reservations"))])
def lookup_public_reservation(reservation_number: str = Query("", max_length=64)):
    num = reservation_number.strip().upper()
    if not num:
        raise HTTPException(status_code=400, detail="Reservation number is required")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT reservation_number, facility_name, event_date, rental_mode, start_time, end_time, "
            "       event_title, fee_amount, payment_status, status, id "
            "FROM facility_reservations WHERE UPPER(reservation_number) = %s",
            (num,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Reservation not found")
    return {
        "id": row["id"],
        "reservation_number": row["reservation_number"],
        "facility_name": row["facility_name"],
        "event_date": row["event_date"].isoformat() if row["event_date"] else "",
        "rental_mode": row["rental_mode"] or "full_day",
        "start_time": row["start_time"] or "",
        "end_time": row["end_time"] or "",
        "event_title": row["event_title"] or "",
        "fee_amount": row["fee_amount"] or "",
        "payment_status": row["payment_status"] or "unpaid",
        "status": row["status"] or "pending",
    }


_CONFIRM_LINK_HOURS = 24
_MAX_PENDING_PER_FACILITY = 25
_MAX_PENDING_PER_REQUESTER = 3


def _hash_confirm_token(token: str) -> str:
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def _require_slot_available(
    conn, facility_id: int, facility_name: str, ev_date, rental_mode: str, start_time: str, end_time: str, email: str, phone: str
) -> None:
    """Raise unless a new request may wait for review. Lock the facility row first. Only verified requests use up capacity."""
    fac_pending = conn.execute(
        "SELECT COUNT(*) FROM facility_reservations WHERE facility_id = %s AND status = 'pending' AND contact_verified",
        (facility_id,),
    ).fetchone()[0]
    if fac_pending >= _MAX_PENDING_PER_FACILITY:
        raise HTTPException(status_code=429, detail="Too many pending reservation requests for this facility; please try again later")
    if email.strip():
        who = sql.SQL("contact_verified AND LOWER(requester_email) = LOWER(%s)")
    else:
        who = sql.SQL("requester_phone = %s")
    req_pending = conn.execute(
        sql.SQL("SELECT COUNT(*) FROM facility_reservations WHERE status = 'pending' AND {}").format(who),
        (email.strip() or phone.strip(),),
    ).fetchone()[0]
    if req_pending >= _MAX_PENDING_PER_REQUESTER:
        raise HTTPException(status_code=429, detail="You already have the maximum number of pending reservation requests")
    conflict = find_reservation_conflict(
        conn, facility_id, ev_date, rental_mode, start_time, end_time, include_pending=True, include_number=False
    )
    if conflict:
        raise HTTPException(status_code=409, detail=f"{facility_name} {conflict[1]}")


def _is_known_requester(user: dict | None, email: str) -> bool:
    """Staff who manage the calendar, or a resident using the verified email address of their own account."""
    if not user:
        return False
    if has_permission(user, "calendar.manage"):
        return True
    own = (user.get("email") or "").strip().lower()
    return bool(user.get("email_verified") and own and own == email.strip().lower())


def _reservation_when(res: dict) -> str:
    if res["rental_mode"] == "hourly":
        return f"{res['event_date']} ({res['start_time']}–{res['end_time']})"
    return f"{res['event_date']} (Full Day / 24hrs)"


def _announce_reservation_request(res: dict, request: Request, *, conn=None) -> None:
    unverified = "" if res["contact_verified"] else (
        "\nThe requester's contact details have not been verified, so this request does not hold the date."
    )
    send_notification_email(
        "calendar_reservation_requested",
        f"[DocketHall] New Facility Reservation Request {res['reservation_number']}: {res['facility_name']}",
        f"{res['requester_name']} requested to reserve {res['facility_name']} on {_reservation_when(res)} "
        f"(Fee: {res['fee_amount']}).{unverified}",
        link_path="/app#calendar-manage",
        request=request,
        conn=conn,
    )


def _send_reservation_received(res: dict, request: Request, *, conn=None) -> None:
    send_direct_email(
        [res["requester_email"]],
        f"[DocketHall] Reservation Request Received: {res['reservation_number']}",
        f"We received your request ({res['reservation_number']}) to reserve {res['facility_name']} on {_reservation_when(res)} "
        f"(Fee: {res['fee_amount']}). City staff will review and confirm your reservation.",
        link_path=facility_path(res["facility_id"], res["facility_name"]),
        request=request,
        conn=conn,
    )


@rentals_router.post("/reservations/public", status_code=201, dependencies=[Depends(require_public_card_enabled("reservations"))])
def create_public_reservation(body: PublicReservationIn, request: Request):  # noqa: C901, PLR0912, PLR0915
    name = body.requester_name.strip()
    if not name:
        raise field_error("Your name is required", "requester_name")
    if not body.requester_email.strip() and not body.requester_phone.strip():
        raise field_error("Please provide an email address or phone number", "requester_email", "requester_phone")
    ev_date = _parse_date(body.event_date, "Reservation date")
    today = city_today()
    if ev_date < today:
        raise field_error("Reservation date cannot be in the past", "event_date")
    if ev_date > today + timedelta(days=365):
        raise field_error("Reservations cannot be requested more than 365 days in advance", "event_date")

    rental_mode = body.rental_mode
    start_time = body.start_time.strip()
    end_time = body.end_time.strip()
    start_min = 0
    end_min = 24 * 60
    if rental_mode == "hourly":
        if not start_time or not end_time:
            missing = [f for f, v in (("start_time", start_time), ("end_time", end_time)) if not v]
            raise field_error("Start time and end time are required for hourly rentals", *missing)
        start_min = parse_hhmm_minutes(start_time, "Start time")
        end_min = parse_hhmm_minutes(end_time, "End time")
        if end_min <= start_min:
            raise field_error("End time must be after start time", "end_time")
        start_time = f"{start_min // 60:02d}:{start_min % 60:02d}"
        end_time = f"{end_min // 60:02d}:{end_min % 60:02d}"
    else:
        start_time = ""
        end_time = ""

    email = body.requester_email.strip()
    known = _is_known_requester(current_user(request), email)
    base = "" if (known or is_demo_mode()) else get_app_base_url(request, require_configured=True)
    with pool.connection() as conn:
        can_mail = bool(email and base and get_smtp_config(conn))
    confirm_by_email = can_mail and not known
    if not known and not confirm_by_email:
        # Nothing proves who sent this, so staff see it but it does not hold the date.
        enforce_visitor_limit(request, "reservation_unverified", 5, 3600)
    token = secrets.token_urlsafe(32)

    with pool.connection() as conn, conn.transaction():
        fac = conn.execute(
            "SELECT id, name, daily_fee, hourly_fee, deposit_amount, is_active "
            "FROM reservable_facilities WHERE id = %s FOR UPDATE",
            (body.facility_id,),
        ).fetchone()
        if not fac or not fac["is_active"]:
            raise HTTPException(status_code=400, detail="Selected facility is not available for reservation")
        if rental_mode == "hourly" and not (fac["hourly_fee"] or "").strip():
            raise HTTPException(status_code=400, detail=f"{fac['name']} only supports full-day rentals")

        # Requests nobody confirmed in time are dropped rather than kept as personal data.
        conn.execute("DELETE FROM facility_reservations WHERE status = 'unconfirmed' AND confirm_expires_at < now()")
        _require_slot_available(
            conn, fac["id"], fac["name"], ev_date, rental_mode, start_time, end_time, body.requester_email, body.requester_phone
        )

        if confirm_by_email and not check_public_confirm_email_rate_limit(email):
            raise HTTPException(
                status_code=429,
                detail=f"We already sent several confirmation emails to {email}. Check your inbox and spam folder, or try again in an hour.",
            )
        fee_str = compute_reservation_fee(rental_mode, start_min, end_min, fac["daily_fee"], fac["hourly_fee"], fac["deposit_amount"])
        year = city_today(conn).year
        temp_num = f"RES-{year}-{uuid.uuid4().hex[:8].upper()}"
        row = conn.execute(
            sql.SQL(
                "INSERT INTO facility_reservations "
                "(reservation_number, facility_id, facility_name, event_date, "
                " rental_mode, start_time, end_time, event_title, "
                " requester_name, requester_email, requester_phone, notes, fee_amount, status, "
                " contact_verified, confirm_token_hash, confirm_expires_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "RETURNING {}"
            ).format(sql.SQL(_RES_COLS)),
            (
                temp_num,
                fac["id"],
                fac["name"],
                ev_date,
                rental_mode,
                start_time,
                end_time,
                body.event_title.strip(),
                name,
                body.requester_email.strip(),
                body.requester_phone.strip(),
                body.notes.strip(),
                fee_str,
                "unconfirmed" if confirm_by_email else "pending",
                known,
                _hash_confirm_token(token) if confirm_by_email else "",
                datetime.now(UTC) + timedelta(hours=_CONFIRM_LINK_HOURS) if confirm_by_email else None,
            ),
        ).fetchone()
        res_id = row["id"]
        final_num = f"RES-{year}-{res_id:04d}-{secrets.token_hex(4).upper()}"
        row = conn.execute(
            sql.SQL("UPDATE facility_reservations SET reservation_number = %s WHERE id = %s RETURNING {}").format(
                sql.SQL(_RES_COLS)
            ),
            (final_num, res_id),
        ).fetchone()
        res = _row_to_reservation(row)
        if confirm_by_email:
            queued = send_direct_email(
                [email],
                f"[DocketHall] Confirm Your Reservation Request: {final_num}",
                f"Someone used this address to ask to reserve {res['facility_name']} on {_reservation_when(res)} (Fee: {fee_str}).\n\n"
                f"To send the request to city staff, open this link and press Confirm: "
                f"{base}/api/calendar/reservations/public/confirm?{urlencode({'token': token})}\n\n"
                f"The date is not held until you confirm. The link expires in {_CONFIRM_LINK_HOURS} hours. "
                "If you did not ask for this, ignore this email.",
                request=request,
                conn=conn,
            )
            if queued:
                return {**res, "needs_email_confirmation": True}
            # Email was switched off meanwhile: hand the request to staff as unverified instead of losing it.
            row = conn.execute(
                sql.SQL(
                    "UPDATE facility_reservations SET status = 'pending', confirm_token_hash = '', confirm_expires_at = NULL "
                    "WHERE id = %s AND status = 'unconfirmed' RETURNING {}"
                ).format(sql.SQL(_RES_COLS)),
                (res_id,),
            ).fetchone()
            res = _row_to_reservation(row) if row else res

        _announce_reservation_request(res, request, conn=conn)
        if known and email and check_public_confirm_email_rate_limit(email):
            _send_reservation_received(res, request, conn=conn)

    return {**res, "needs_email_confirmation": False}


def _confirm_link_invalid():
    return email_link_page(
        "Confirmation Link Invalid",
        "This link has expired or was already used. If you still need the reservation, check its status on the facility's page under Reservations & Rentals or send a new request.",
        status_code=404,
    )


_CONFIRM_WHERE = sql.SQL("confirm_token_hash = %s AND status = 'unconfirmed' AND confirm_expires_at > now()")


@rentals_router.get(
    "/reservations/public/confirm", response_class=HTMLResponse, dependencies=[Depends(require_public_card_enabled("reservations"))]
)
def confirm_reservation_page(token: str = Query(..., min_length=8, max_length=128)):
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT {} FROM facility_reservations WHERE {}").format(sql.SQL(_RES_COLS), _CONFIRM_WHERE),
            (_hash_confirm_token(token),),
        ).fetchone()
    if not row:
        return _confirm_link_invalid()
    res = _row_to_reservation(row)
    return email_link_page(
        "Confirm Reservation Request",
        f"Send your request to reserve {res['facility_name']} on {_reservation_when(res)} (Fee: {res['fee_amount']}) to city staff?",
        action=f"/api/calendar/reservations/public/confirm?{urlencode({'token': token.strip()})}",
        button="Confirm Request",
    )


@rentals_router.post(
    "/reservations/public/confirm", response_class=HTMLResponse, dependencies=[Depends(require_public_card_enabled("reservations"))]
)
def confirm_reservation(request: Request, token: str = Query(..., min_length=8, max_length=128)):
    token_hash = _hash_confirm_token(token)
    try:
        with pool.connection() as conn, conn.transaction():
            fac = conn.execute(
                sql.SQL(
                    "SELECT id, name, is_active FROM reservable_facilities "
                    "WHERE id = (SELECT facility_id FROM facility_reservations WHERE {}) FOR UPDATE"
                ).format(_CONFIRM_WHERE),
                (token_hash,),
            ).fetchone()
            row = conn.execute(
                sql.SQL("SELECT {} FROM facility_reservations WHERE {} FOR UPDATE").format(sql.SQL(_RES_COLS), _CONFIRM_WHERE),
                (token_hash,),
            ).fetchone() if fac else None
            if not row:
                return _confirm_link_invalid()
            res = _row_to_reservation(row)
            if not fac["is_active"] or row["event_date"] < city_today(conn):
                raise HTTPException(status_code=409, detail=f"{fac['name']} is no longer available on that date")
            _require_slot_available(
                conn, fac["id"], fac["name"], row["event_date"], res["rental_mode"], res["start_time"], res["end_time"],
                res["requester_email"], res["requester_phone"],
            )
            row = conn.execute(
                sql.SQL(
                    "UPDATE facility_reservations SET status = 'pending', contact_verified = TRUE, "
                    "confirm_token_hash = '', confirm_expires_at = NULL, updated_at = now() WHERE id = %s RETURNING {}"
                ).format(sql.SQL(_RES_COLS)),
                (res["id"],),
            ).fetchone()
            res = _row_to_reservation(row)
            _announce_reservation_request(res, request, conn=conn)
            _send_reservation_received(res, request, conn=conn)
    except HTTPException as exc:
        return email_link_page("Request Not Sent", f"{exc.detail}.", status_code=exc.status_code)
    return email_link_page(
        "Request Sent",
        f"City staff will review your request to reserve {res['facility_name']} on {_reservation_when(res)}. "
        f"Your reservation number is {res['reservation_number']}.",
    )


@rentals_router.get("/facilities/public", dependencies=[Depends(require_public_card_enabled("reservations"))])
def list_public_facilities():
    """What the reservation pages need. Works with the calendar module turned off."""
    with pool.connection() as conn:
        facilities = conn.execute(
            sql.SQL(
                "SELECT {} FROM reservable_facilities WHERE is_active = TRUE ORDER BY sort_order ASC, name ASC"
            ).format(sql.SQL(_FAC_COLS))
        ).fetchall()
        booked = conn.execute(
            "SELECT facility_id, event_date, rental_mode, start_time, end_time FROM facility_reservations "
            "WHERE status = 'approved' AND event_date >= %s ORDER BY event_date ASC, start_time ASC, id ASC",
            (city_today(),),
        ).fetchall()
    return {
        "facilities": [_row_to_facility(r) for r in facilities],
        "booked_slots": [
            {
                "facility_id": r["facility_id"],
                "event_date": r["event_date"].isoformat(),
                "rental_mode": r["rental_mode"] or "full_day",
                "start_time": r["start_time"] or "",
                "end_time": r["end_time"] or "",
            }
            for r in booked
        ],
    }


# ------------------------------------------------------------------ staff endpoints
@rentals_router.get("/facilities")
def list_facilities(_: dict = Depends(require_permission("calendar.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM reservable_facilities ORDER BY sort_order ASC, name ASC").format(
                sql.SQL(_FAC_COLS)
            )
        ).fetchall()
    return [_row_to_facility(r) for r in rows]


@rentals_router.post("/facilities", status_code=201)
def create_facility(body: FacilityIn, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Creating facilities")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Facility name is required")
    for field, check in _FACILITY_FEE_CHECKS:
        check(getattr(body, field), field)
    with pool.connection() as conn:
        try:
            with conn.transaction():
                row = conn.execute(
                    sql.SQL(
                        "INSERT INTO reservable_facilities (name, description, daily_fee, hourly_fee, deposit_amount, capacity, rules, is_active, sort_order) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "RETURNING {}"
                    ).format(sql.SQL(_FAC_COLS)),
                    (
                        name,
                        body.description.strip(),
                        body.daily_fee.strip() or "$0.00",
                        body.hourly_fee.strip(),
                        body.deposit_amount.strip(),
                        body.capacity.strip(),
                        body.rules.strip(),
                        body.is_active,
                        body.sort_order,
                    ),
                ).fetchone()
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Facility '{name}' already exists") from None
    record_audit(user["username"], "calendar.facility_create", "facility", str(row["id"]), f"Created facility {name}")
    return _row_to_facility(row)


@rentals_router.patch("/facilities/{fac_id}")
def update_facility(fac_id: int, body: FacilityPatch, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Updating facilities")
    clean_name = None
    if body.name is not None:
        clean_name = body.name.strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Facility name cannot be empty")
    with pool.connection() as conn:
        try:
            with conn.transaction():
                stored = conn.execute(
                    "SELECT daily_fee, hourly_fee, deposit_amount FROM reservable_facilities WHERE id = %s FOR UPDATE",
                    (fac_id,),
                ).fetchone()
                for (field, check), old in zip(_FACILITY_FEE_CHECKS, stored or (), strict=False):
                    new = getattr(body, field)
                    # A fee saved before it was checked must not stop other changes.
                    if new is not None and new.strip() != old:
                        check(new, field)
                row = conn.execute(
                    sql.SQL(
                        "UPDATE reservable_facilities SET "
                        "name = COALESCE(%s, name), "
                        "description = COALESCE(%s, description), "
                        "daily_fee = COALESCE(%s, daily_fee), "
                        "hourly_fee = COALESCE(%s, hourly_fee), "
                        "deposit_amount = COALESCE(%s, deposit_amount), "
                        "capacity = COALESCE(%s, capacity), "
                        "rules = COALESCE(%s, rules), "
                        "is_active = COALESCE(%s, is_active), "
                        "sort_order = COALESCE(%s, sort_order) "
                        "WHERE id = %s "
                        "RETURNING {}"
                    ).format(sql.SQL(_FAC_COLS)),
                    (
                        clean_name,
                        body.description.strip() if body.description is not None else None,
                        body.daily_fee.strip() if body.daily_fee is not None else None,
                        body.hourly_fee.strip() if body.hourly_fee is not None else None,
                        body.deposit_amount.strip() if body.deposit_amount is not None else None,
                        body.capacity.strip() if body.capacity is not None else None,
                        body.rules.strip() if body.rules is not None else None,
                        body.is_active,
                        body.sort_order,
                        fac_id,
                    ),
                ).fetchone()
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="A facility with that name already exists") from None
        if not row:
            raise HTTPException(status_code=404, detail="Facility not found")
    record_audit(user["username"], "calendar.facility_update", "facility", str(fac_id), f"Updated facility {row['name']}")
    return _row_to_facility(row)


@rentals_router.delete("/facilities/{fac_id}")
def delete_facility(fac_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting facilities")
    with pool.connection() as conn, conn.transaction():
        fac = conn.execute(
            "SELECT id, name FROM reservable_facilities WHERE id = %s FOR UPDATE",
            (fac_id,),
        ).fetchone()
        if not fac:
            raise HTTPException(status_code=404, detail="Facility not found")
        paid = conn.execute(
            "SELECT 1 FROM facility_reservations "
            "WHERE facility_id = %s AND LOWER(payment_status) = 'paid' LIMIT 1",
            (fac_id,),
        ).fetchone()
        if paid:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete a facility with paid reservations; deactivate it instead",
            )
        conn.execute("DELETE FROM reservable_facilities WHERE id = %s", (fac_id,))
    record_audit(user["username"], "calendar.facility_delete", "facility", str(fac_id), f"Deleted facility {fac['name']}")
    return {"deleted": True, "id": fac_id}


@rentals_router.get("/reservations")
def list_reservations(
    response: Response,
    status: str = "",
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    params: list = []
    where = sql.SQL("WHERE status <> 'unconfirmed' ")
    if status and status != "all":
        where = sql.SQL("WHERE status = %s AND (status <> 'unconfirmed' OR confirm_expires_at > now()) ")
        params.append(status)
    params.extend([limit + 1, offset])
    query = sql.SQL("SELECT {} FROM facility_reservations {}ORDER BY event_date ASC, id DESC LIMIT %s OFFSET %s").format(
        sql.SQL(_RES_COLS), where
    )
    with pool.connection() as conn:
        rows = conn.execute(query, params).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_reservation(r) for r in rows]


@rentals_router.patch("/reservations/{res_id}")
def update_reservation(
    res_id: int,
    body: ReservationPatch,
    request: Request,
    user: dict = Depends(require_permission("calendar.manage")),
):
    require_not_demo_mode("Updating reservations")
    with pool.connection() as conn, conn.transaction():
        if body.status == "approved":
            fac_ref = conn.execute(
                "SELECT facility_id FROM facility_reservations WHERE id = %s",
                (res_id,),
            ).fetchone()
            if not fac_ref:
                raise HTTPException(status_code=404, detail="Reservation not found")
            conn.execute(
                "SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE",
                (fac_ref[0],),
            )
        cur_row = conn.execute(
            sql.SQL("SELECT {} FROM facility_reservations WHERE id = %s FOR UPDATE").format(sql.SQL(_RES_COLS)),
            (res_id,),
        ).fetchone()
        if not cur_row:
            raise HTTPException(status_code=404, detail="Reservation not found")
        cur = _row_to_reservation(cur_row)
        if body.status == "approved":
            conflict = find_reservation_conflict(
                conn,
                cur["facility_id"],
                cur_row["event_date"],
                cur["rental_mode"],
                cur["start_time"],
                cur["end_time"],
                exclude_id=res_id,
            )
            if conflict:
                raise HTTPException(
                    status_code=409,
                    detail=f"Cannot approve: {cur['facility_name']} {conflict[1]}",
                )
        if body.fee_amount is not None and body.fee_amount.strip() != cur["fee_amount"]:
            require_fee(body.fee_amount, "fee_amount")
        row = conn.execute(
            sql.SQL(
                "UPDATE facility_reservations SET "
                "status = COALESCE(%s, status), "
                "payment_status = COALESCE(%s, payment_status), "
                "fee_amount = COALESCE(%s, fee_amount), "
                "staff_notes = COALESCE(%s, staff_notes), "
                "contact_verified = contact_verified OR COALESCE(%s, '') = 'approved', "
                "confirm_token_hash = CASE WHEN %s::text IS NULL THEN confirm_token_hash ELSE '' END, "
                "reviewed_by = %s, "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_RES_COLS)),
            (
                body.status,
                body.payment_status,
                body.fee_amount.strip() if body.fee_amount is not None else None,
                body.staff_notes.strip() if body.staff_notes is not None else None,
                body.status,
                body.status,
                user["username"],
                res_id,
            ),
        ).fetchone()
        updated = _row_to_reservation(row)
        if body.status and body.status != cur["status"] and updated["requester_email"]:
            send_direct_email(
                [updated["requester_email"]],
                f"[DocketHall] Reservation {updated['reservation_number']} {updated['status'].title()}",
                f"Your reservation ({updated['reservation_number']}) for {updated['facility_name']} on {updated['event_date']} "
                f"has been marked '{updated['status']}'.\nFee: {updated['fee_amount']} ({updated['payment_status']})"
                + (f"\nNote: {updated['staff_notes']}" if updated["staff_notes"] else "")
                + (
                    "\n\nTo see whether you can pay online, enter your reservation number under "
                    "'Check Existing Reservation Status' on the page linked below."
                    if updated["status"] == "approved" and updated["payment_status"] == "unpaid"
                    else ""
                ),
                link_path=facility_path(updated["facility_id"], updated["facility_name"]),
                request=request,
                conn=conn,
            )

    record_audit(
        user["username"],
        "calendar.reservation_update",
        "reservation",
        str(res_id),
        f"Updated reservation {updated['reservation_number']} (status={updated['status']}, payment={updated['payment_status']})",
    )
    return updated


@rentals_router.delete("/reservations/{res_id}")
def delete_reservation(res_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting reservations")
    with pool.connection() as conn, conn.transaction():
        cur = conn.execute(
            "SELECT id, payment_status, reservation_number FROM facility_reservations WHERE id = %s FOR UPDATE",
            (res_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Reservation not found")
        if (cur["payment_status"] or "").lower() == "paid":
            raise HTTPException(status_code=409, detail="Cannot delete a paid reservation")
        conn.execute("DELETE FROM facility_reservations WHERE id = %s", (res_id,))
    record_audit(user["username"], "calendar.reservation_delete", "reservation", str(res_id), f"Deleted reservation {cur['reservation_number']}")
    return {"deleted": True, "id": res_id}


@router.get("/events")
def list_calendar_events(
    response: Response,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, title, event_date, start_time, end_time, location, category, description, is_public, created_by, created_at "
            "FROM calendar_events ORDER BY event_date ASC, start_time ASC, id ASC LIMIT %s OFFSET %s",
            (limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_event(r) for r in rows]


@router.post("/events", status_code=201)
def create_calendar_event(body: CalendarEventIn, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Creating calendar events")
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Event title is required")
    ev_date = _parse_date(body.event_date, "Event date")
    cat = body.category.strip() if body.category.strip() in EVENT_CATEGORIES else "Community Event"
    with pool.connection() as conn:
        row = insert_event(conn, {
            "title": title,
            "event_date": ev_date,
            "start_time": body.start_time.strip(),
            "end_time": body.end_time.strip(),
            "location": body.location.strip(),
            "category": cat,
            "description": body.description.strip(),
            "is_public": body.is_public,
            "created_by": user["username"],
        })
        record_audit(user["username"], "calendar.event_created", "calendar_events", row["id"], f"Created event '{row['title']}'", conn=conn)
    return _row_to_event(row)


class CalendarEventPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    event_date: str | None = Field(None, max_length=20)
    start_time: str | None = Field(None, max_length=32)
    end_time: str | None = Field(None, max_length=32)
    location: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=100)
    description: str | None = Field(None, max_length=5000)
    is_public: bool | None = None


@router.patch("/events/{ev_id}")
def update_calendar_event(ev_id: int, body: CalendarEventPatch, user: dict = Depends(require_permission("calendar.manage"))):  # noqa: C901
    require_not_demo_mode("Updating calendar events")
    changes: dict = {}
    if body.title is not None:
        t = body.title.strip()
        if not t:
            raise HTTPException(status_code=400, detail="Event title cannot be empty")
        changes["title"] = t
    if body.event_date is not None:
        changes["event_date"] = _parse_date(body.event_date, "Event date")
    if body.start_time is not None:
        changes["start_time"] = body.start_time.strip()
    if body.end_time is not None:
        changes["end_time"] = body.end_time.strip()
    if body.location is not None:
        changes["location"] = body.location.strip()
    if body.category is not None:
        cat = body.category.strip() if body.category.strip() in EVENT_CATEGORIES else "Community Event"
        changes["category"] = cat
    if body.description is not None:
        changes["description"] = body.description.strip()
    if body.is_public is not None:
        changes["is_public"] = bool(body.is_public)
    if not changes:
        raise HTTPException(status_code=400, detail="No fields to update")
    with pool.connection() as conn:
        row = update_event(conn, ev_id, changes)
        if not row:
            raise HTTPException(status_code=404, detail="Event not found")
        record_audit(user["username"], "calendar.event_updated", "calendar_events", ev_id, f"Updated event '{row['title']}'", conn=conn)
    return _row_to_event(row)


@router.delete("/events/{ev_id}")
def delete_calendar_event(ev_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting calendar events")
    with pool.connection() as conn:
        title = delete_event(conn, ev_id)
        if title is None:
            raise HTTPException(status_code=404, detail="Event not found")
        record_audit(user["username"], "calendar.event_deleted", "calendar_events", ev_id, f"Deleted event '{title}'", conn=conn)
    return {"deleted": True, "id": ev_id}



rentals_router.include_router(_programs_router)


def reservation_request_items(cur) -> list[dict]:
    """Facility reservations waiting for approval, for the notification bell."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, reservation_number, facility_name, event_date, requester_name, event_title, created_at
        FROM facility_reservations
        WHERE status = 'pending'
        ORDER BY id DESC
        LIMIT 20
        """
    )
    for r in cur.fetchall():
        rid, rnum, fname = r["id"], r["reservation_number"], r["facility_name"]
        ev_date, req_name, ev_title = r["event_date"], r["requester_name"], r["event_title"]
        created_at = r["created_at"]
        date_str = ev_date.isoformat() if ev_date else ""
        items.append({
            "key": f"reservation-{rid}",
            "category": "calendar",
            "badge": "Reservation",
            "severity": "action",
            "title": f"{rnum} · {fname or 'Facility'} ({date_str})",
            "detail": f"Requested by {req_name}" + (f" for {ev_title}" if ev_title else ""),
            "route": "#calendar-manage/reservations",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
