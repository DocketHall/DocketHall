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

"""Spot reservation endpoints: public checkout and staff management."""
from __future__ import annotations

import io
import json
import logging
import os
import secrets
import urllib.parse
import uuid
from datetime import datetime, time, timedelta, UTC
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from psycopg.errors import DeadlockDetected, ExclusionViolation, UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from ...paging import Limit, Offset, cut_page
from ...env import settings as env_settings
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...blog_utils import validate_optional_email
from ...bounded_types import EmailStr, NameStr, ShortStr, TextStr
from ...civic_time import city_timezone, city_today
from ...db import pool
from ...registry import get_hidden_home_cards
from ...reserve_links import LINK_NAME_MAX, is_link_name
from ...mail import send_direct_email, send_notification_email
from ...permits.sold_permits import revoke_sold_permit
from .links import new_link_name, period_link_name, spot_order_page
from .orders import PERMIT_SOURCE, UNPAID_STATES, confirm_order, expire_holds
from ...storage import get_object_or_404, get_storage_client, read_object_limited, staged_object, validate_document_upload
from ... import tenancy
from ... import stripe_api
from ...rate_limit import check_public_confirm_email_rate_limit
from .answers import PublicSpotMapOut, PublicSpotOrderOut, ReleasedOut, SpotPeriodsOut
from ...rows import Conn, Row, returned_row

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/calendar/spots", tags=["spots"])

MAX_SPOTS_PER_ORDER = 50
MAX_ACTIVE_HOLDS_PER_EMAIL = 3
MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024
ATTACHMENT_EXTS = frozenset({".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic"})

def _require_shown() -> None:
    """The public side is part of Reservations & Rentals, so it is hidden with that card."""
    if "reservations" in get_hidden_home_cards():
        raise HTTPException(status_code=404, detail='Public feature "reservations" is disabled')


_PUBLIC = [Depends(_require_shown)]


def _bucket() -> str:
    return ("records" if env_settings.s3_bucket is None else env_settings.s3_bucket)


# ------------------------------------------------------------------ models


class FieldDef(BaseModel):
    key: str = Field(..., max_length=40, pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(..., min_length=1, max_length=120)
    type: Literal["text", "select"] = "text"
    options: list[ShortStr] = Field(default_factory=list, max_length=50)
    required: bool = False


Scene = Literal["", "lake", "road"]
GroupStyle = Literal["", "rack"]


class MapIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: TextStr = ""
    permit_type_id: int | None = None
    is_active: bool = True
    sort_order: int = Field(default=0, ge=-10000, le=10000)
    scene_above: Scene = ""
    scene_below: Scene = ""
    group_style: GroupStyle = ""


class MapPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: TextStr | None = None
    permit_type_id: int | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=-10000, le=10000)
    scene_above: Scene | None = None
    scene_below: Scene | None = None
    group_style: GroupStyle | None = None


class GroupIn(BaseModel):
    label: ShortStr = ""
    rows: int = Field(..., ge=1, le=100)
    cols: int = Field(..., ge=1, le=100)
    first_number: int = Field(default=1, ge=0, le=1_000_000)
    prefix: str = Field(default="", max_length=12)
    pos_row: int = Field(default=1, ge=1, le=50)
    pos_col: int = Field(default=1, ge=1, le=12)
    price_cents: int | None = Field(default=None, ge=50, le=10_000_000)


class GroupPatch(BaseModel):
    label: ShortStr | None = None
    pos_row: int | None = Field(default=None, ge=1, le=50)
    pos_col: int | None = Field(default=None, ge=1, le=12)
    price_cents: int | None = Field(default=None, ge=50, le=10_000_000)


class SpotPatch(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=24)
    is_blocked: bool | None = None


class PeriodIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    # City-local wall clock times, "YYYY-MM-DDTHH:MM".
    sales_open_at: str = Field(..., max_length=32)
    starts_at: str = Field(..., max_length=32)
    ends_at: str = Field(..., max_length=32)
    price_cents: int = Field(..., ge=50, le=10_000_000)
    hold_minutes: int = Field(default=10, ge=2, le=120)
    fields: list[FieldDef] = Field(default_factory=list, max_length=20)
    waiver_text: TextStr = ""
    address_required: bool = False
    attachment_required: bool = False
    attachment_label: NameStr = ""
    is_active: bool = True
    # Days a buyer may take to pay by check or in person. 0 turns that choice off.
    pay_later_days: int = Field(default=0, ge=0, le=60)
    pay_later_instructions: TextStr = ""
    # The public address, /reserve/<link_name>. Blank keeps the current one, or makes one from the name.
    link_name: str = Field(default="", max_length=LINK_NAME_MAX)
    map_ids: list[int] = Field(..., min_length=1, max_length=100)


class BuyerIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    email: EmailStr = ""
    phone: ShortStr = ""

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return validate_optional_email(v)


class HoldIn(BuyerIn):
    period_id: int
    spot_ids: list[int] = Field(..., min_length=1, max_length=MAX_SPOTS_PER_ORDER)


class StaffOrderIn(HoldIn):
    address: NameStr = ""
    payment_method: Literal["check", "cash"] = "check"
    payment_ref: ShortStr = ""
    application_received: bool = False
    answers: dict[int, dict[str, ShortStr]] = Field(default_factory=dict, max_length=MAX_SPOTS_PER_ORDER)


class PaymentIn(BaseModel):
    payment_method: Literal["check", "cash"] = "check"
    payment_ref: ShortStr = ""


class BookingPatch(BaseModel):
    tag_number: ShortStr


class CancelIn(BaseModel):
    refund: bool = False
    refund_ref: ShortStr = ""


# ------------------------------------------------------------------ helpers


def _local(value: str, tz, label: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{label} must be a date and time") from None
    return parsed.replace(tzinfo=tz) if parsed.tzinfo is None else parsed


def _wall(value: datetime, tz) -> str:
    return value.astimezone(tz).strftime("%Y-%m-%dT%H:%M")


_PERIOD_COLS = (
    "id, name, sales_open_at, starts_at, ends_at, price_cents, hold_minutes, fields, waiver_text, "
    "address_required, attachment_required, attachment_label, is_active, pay_later_days, pay_later_instructions, "
    "link_name"
)


def _period_dict(conn: Conn, row: Row, tz) -> dict:
    now = datetime.now(UTC)
    return {
        "id": row["id"],
        "name": row["name"],
        "sales_open_at": _wall(row["sales_open_at"], tz),
        "starts_at": _wall(row["starts_at"], tz),
        "ends_at": _wall(row["ends_at"], tz),
        "price_cents": row["price_cents"],
        "hold_minutes": row["hold_minutes"],
        "fields": row["fields"] or [],
        "waiver_text": row["waiver_text"],
        "address_required": row["address_required"],
        "attachment_required": row["attachment_required"],
        "attachment_label": row["attachment_label"],
        "is_active": row["is_active"],
        "pay_later_days": row["pay_later_days"],
        "pay_later_instructions": row["pay_later_instructions"],
        "link_name": period_link_name(row["link_name"], row["name"]),
        "on_sale": bool(row["is_active"]) and row["sales_open_at"] <= now < row["ends_at"],
        "map_ids": [
            r[0]
            for r in conn.execute(
                "SELECT pm.map_id FROM spot_period_maps pm JOIN spot_maps m ON m.id = pm.map_id "
                "WHERE pm.period_id = %s ORDER BY m.sort_order, m.name",
                (row["id"],),
            ).fetchall()
        ],
    }


def _get_period(conn: Conn, period_id: int) -> Row:
    row = conn.execute(f"SELECT {_PERIOD_COLS} FROM spot_periods WHERE id = %s", (period_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Period not found")
    return row


def _map_dict(conn: Conn, map_id: int) -> dict:
    m = conn.execute(
        "SELECT id, name, description, permit_type_id, is_active, sort_order, scene_above, scene_below, group_style "
        "FROM spot_maps WHERE id = %s",
        (map_id,),
    ).fetchone()
    if not m:
        raise HTTPException(status_code=404, detail="Map not found")
    spots: dict[int, list[dict]] = {}
    for s in conn.execute(
        "SELECT id, group_id, label, row_num, col_num, is_blocked FROM spots "
        "WHERE map_id = %s ORDER BY row_num, col_num, id",
        (map_id,),
    ).fetchall():
        spots.setdefault(s["group_id"], []).append(
            {"id": s["id"], "label": s["label"], "row": s["row_num"], "col": s["col_num"], "is_blocked": s["is_blocked"]}
        )
    groups = [
        {"id": g["id"], "label": g["label"], "pos_row": g["pos_row"], "pos_col": g["pos_col"], "price_cents": g["price_cents"], "spots": spots.get(g["id"], [])}
        for g in conn.execute(
            "SELECT id, label, pos_row, pos_col, price_cents FROM spot_groups "
            "WHERE map_id = %s ORDER BY pos_row, pos_col, id",
            (map_id,),
        ).fetchall()
    ]
    return {
        "id": m["id"], "name": m["name"], "description": m["description"], "permit_type_id": m["permit_type_id"],
        "is_active": m["is_active"], "sort_order": m["sort_order"], "groups": groups,
        "scene_above": m["scene_above"], "scene_below": m["scene_below"], "group_style": m["group_style"],
    }


def _bookings_for_order(conn: Conn, order_id: int) -> list[dict]:
    return [
        {
            "id": r["id"], "spot_id": r["spot_id"], "spot_label": r["label"], "map_id": r["map_id"], "map_name": r["name"],
            "price_cents": r["price_cents"], "status": r["status"], "answers": r["answers"] or {}, "tag_number": r["tag_number"],
            "permit_id": r["permit_id"], "refunded_cents": r["refunded_cents"],
        }
        for r in conn.execute(
            "SELECT b.id, s.id AS spot_id, s.label, m.id AS map_id, m.name, b.price_cents, b.status, b.answers, b.tag_number, "
            "       b.permit_id, b.refunded_cents "
            "FROM spot_bookings b JOIN spots s ON s.id = b.spot_id JOIN spot_maps m ON m.id = s.map_id "
            "WHERE b.order_id = %s ORDER BY m.sort_order, m.name, s.id",
            (order_id,),
        ).fetchall()
    ]


def _clean_answers(fields: list[dict], answers: dict, *, spot_label: str) -> dict:
    out = {}
    for f in fields:
        value = str(answers.get(f["key"], "") or "").strip()
        if f.get("required") and not value:
            raise HTTPException(status_code=400, detail=f"{f['label']} is required for spot {spot_label}")
        if value and f.get("type") == "select" and value not in f.get("options", []):
            raise HTTPException(status_code=400, detail=f"Choose a listed value for {f['label']}")
        if len(value) > 128:
            raise HTTPException(status_code=400, detail=f"{f['label']} is too long")
        out[f["key"]] = value
    return out


def _create_held_order(conn: Conn, body: HoldIn, period, *, hold_until: datetime, created_by: str) -> tuple[int, str]:
    """Insert an order and hold its spots. Raises 409 when any spot is already taken."""
    spot_ids = sorted(set(body.spot_ids))
    rows = conn.execute(
        "SELECT s.id, s.label, s.is_blocked, COALESCE(g.price_cents, %s) AS price_cents, m.is_active "
        "FROM spots s JOIN spot_groups g ON g.id = s.group_id JOIN spot_maps m ON m.id = s.map_id "
        "JOIN spot_period_maps pm ON pm.map_id = s.map_id AND pm.period_id = %s "
        "WHERE s.id = ANY(%s) ORDER BY s.id",
        (period["price_cents"], period["id"], spot_ids),
    ).fetchall()
    if len(rows) != len(spot_ids) or any(r["is_blocked"] or not r["is_active"] for r in rows):
        raise HTTPException(status_code=409, detail="One of those spots is not available")

    expire_holds(conn)
    year = city_today(conn).year
    # The order number is the buyer's only credential, so it must not be guessable.
    number = f"SPT-{year}-{secrets.token_hex(8).upper()}"
    order_id = returned_row(conn.execute(
        "INSERT INTO spot_orders (order_number, period_id, buyer_name, buyer_email, buyer_phone, total_cents, "
        "hold_expires_at, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (
            number, period["id"], body.name.strip(), body.email.strip().lower(), body.phone.strip(),
            sum(r["price_cents"] for r in rows), hold_until, created_by,
        ),
    ))[0]
    for db_row in rows:
        spot_id, label, price = db_row["id"], db_row["label"], db_row["price_cents"]
        try:
            with conn.transaction():
                conn.execute(
                    "INSERT INTO spot_bookings (order_id, spot_id, starts_at, ends_at, price_cents) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (order_id, spot_id, period["starts_at"], period["ends_at"], price),
                )
        except (ExclusionViolation, DeadlockDetected):
            raise HTTPException(status_code=409, detail=f"Spot {label} was just taken") from None
    return order_id, number


def _public_order(conn: Conn, number: str, *, lock: bool = False) -> Row:
    row = conn.execute(
        "SELECT id, order_number, period_id, status, payment_status, total_cents, hold_expires_at, "
        "details_completed_at, buyer_name FROM spot_orders WHERE order_number = %s" + (" FOR UPDATE" if lock else ""),
        (number.strip().upper(),),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Reservation not found")
    return row


def _public_order_dict(conn: Conn, row: Row) -> dict:
    tz = city_timezone(conn)
    period = _period_dict(conn, _get_period(conn, row["period_id"]), tz)
    return {
        "id": row["id"],
        "order_number": row["order_number"],
        "status": row["status"],
        "payment_status": row["payment_status"],
        "total_cents": row["total_cents"],
        "hold_expires_at": row["hold_expires_at"].isoformat() if row["hold_expires_at"] else "",
        "details_complete": row["details_completed_at"] is not None,
        "buyer_name": row["buyer_name"],
        "pay_by": row["hold_expires_at"].astimezone(tz).date().isoformat() if row["status"] == "awaiting_payment" and row["hold_expires_at"] else "",
        "period": period,
        "bookings": [
            {k: b[k] for k in ("id", "spot_id", "spot_label", "map_name", "price_cents", "status", "tag_number")}
            for b in _bookings_for_order(conn, row["id"])
        ],
    }


# ------------------------------------------------------------------ public


@router.get("/public", dependencies=_PUBLIC, response_model=SpotPeriodsOut, response_model_exclude_unset=True)
def list_public_periods(response: Response, limit: Limit = 50, offset: Offset = 0):
    """Periods that are on sale or coming up, with the maps each one covers."""
    with pool.connection() as conn:
        tz = city_timezone(conn)
        rows = conn.execute(
            f"SELECT {_PERIOD_COLS} FROM spot_periods WHERE is_active AND ends_at > now() "
            "ORDER BY starts_at, name, id LIMIT %s OFFSET %s",
            (limit + 1, offset),
        ).fetchall()
        periods = [_period_dict(conn, r, tz) for r in cut_page(response, rows, limit, offset)]
        maps = {
            r["id"]: {"id": r["id"], "name": r["name"], "description": r["description"]}
            for r in conn.execute("SELECT id, name, description FROM spot_maps WHERE is_active").fetchall()
        }
    for p in periods:
        p["maps"] = [maps[i] for i in p.pop("map_ids") if i in maps]
    return {"periods": [p for p in periods if p["maps"]]}


@router.get(
    "/public/periods/{period_id}/maps/{map_id}", dependencies=_PUBLIC,
    response_model=PublicSpotMapOut,
    response_model_exclude_unset=True,
)
def public_map(period_id: int, map_id: int):
    """One diagram. Each spot is open or not; nothing says who holds it."""
    with pool.connection() as conn:
        period = _get_period(conn, period_id)
        linked = conn.execute(
            "SELECT 1 FROM spot_period_maps WHERE period_id = %s AND map_id = %s", (period_id, map_id)
        ).fetchone()
        layout = _map_dict(conn, map_id) if linked else None
        if not layout or not layout["is_active"] or not period["is_active"] or period["ends_at"] <= datetime.now(UTC):
            raise HTTPException(status_code=404, detail="Map not found")
        taken = {
            r[0]
            for r in conn.execute(
                "SELECT b.spot_id FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id "
                "JOIN spots s ON s.id = b.spot_id "
                "WHERE s.map_id = %s AND tstzrange(b.starts_at, b.ends_at) && tstzrange(%s, %s) "
                "AND (b.status = 'confirmed' OR (b.status = 'held' AND o.hold_expires_at >= now()))",
                (map_id, period["starts_at"], period["ends_at"]),
            ).fetchall()
        }
    groups = [
        {
            "id": g["id"], "label": g["label"], "pos_row": g["pos_row"], "pos_col": g["pos_col"],
            "spots": [
                {
                    "id": s["id"], "label": s["label"], "row": s["row"], "col": s["col"],
                    "price_cents": g["price_cents"] or period["price_cents"],
                    "state": "unavailable" if s["is_blocked"] else ("taken" if s["id"] in taken else "open"),
                }
                for s in g["spots"]
            ],
        }
        for g in layout["groups"]
    ]
    shown = ("id", "name", "description", "scene_above", "scene_below", "group_style")
    return {**{key: layout[key] for key in shown}, "groups": groups}


@router.post(
    "/public/orders", status_code=201, dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut,
    response_model_exclude_unset=True,
)
def hold_spots(body: HoldIn):
    require_not_demo_mode("Online reservations")

    card_payments = bool(stripe_api.get_active_stripe_secrets())
    email = body.email.strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="An email address is required")
    with pool.connection() as conn, conn.transaction():
        period = _get_period(conn, body.period_id)
        now = datetime.now(UTC)
        if not period["is_active"] or not (period["sales_open_at"] <= now < period["ends_at"]):
            raise HTTPException(status_code=409, detail="These spots are not on sale right now")
        if not card_payments and not period["pay_later_days"]:
            raise HTTPException(status_code=400, detail="Online reservations are not available. Please contact city hall.")
        expire_holds(conn)
        active = returned_row(conn.execute(
            "SELECT COUNT(*) FROM spot_orders WHERE status = ANY(%s) AND buyer_email = %s", (list(UNPAID_STATES), email)
        ))[0]
        if active >= MAX_ACTIVE_HOLDS_PER_EMAIL:
            raise HTTPException(status_code=429, detail="Finish or release your other reservations first")
        order_id, number = _create_held_order(
            conn, body, period, hold_until=now + timedelta(minutes=period["hold_minutes"]), created_by=""
        )
        return _public_order_dict(conn, _public_order(conn, number))


@router.get(
    "/public/orders/{order_number}", dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut,
    response_model_exclude_unset=True,
)
def get_public_order(order_number: str):
    with pool.connection() as conn:
        expire_holds(conn)
        return _public_order_dict(conn, _public_order(conn, order_number))


@router.delete(
    "/public/orders/{order_number}", dependencies=_PUBLIC,
    response_model=ReleasedOut,
    response_model_exclude_unset=True,
)
def release_order(order_number: str):  # audit-exempt: a buyer dropping their own unpaid hold
    require_not_demo_mode("Releasing reservations")
    with pool.connection() as conn, conn.transaction():
        row = _public_order(conn, order_number, lock=True)
        if row["status"] not in UNPAID_STATES:
            raise HTTPException(status_code=409, detail="Only an unpaid reservation can be released")
        conn.execute("UPDATE spot_orders SET status = 'cancelled' WHERE id = %s", (row["id"],))
        conn.execute("UPDATE spot_bookings SET status = 'cancelled' WHERE order_id = %s", (row["id"],))
    return {"released": True}


@router.post(
    "/public/orders/{order_number}/details", dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut,
    response_model_exclude_unset=True,
)
def save_order_details(  # noqa: C901
    order_number: str,
    payload: Annotated[str, Form(max_length=40_000)],
    file: Annotated[UploadFile | None, File()] = None,
):
    """Application answers, address, waiver and attachment for a held order."""
    require_not_demo_mode("Online reservations")
    try:
        data = json.loads(payload)
        address = str(data.get("address") or "").strip()
        accepted = bool(data.get("waiver_accepted"))
        answers = {int(k): dict(v) for k, v in (data.get("answers") or {}).items()}
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid application details") from None
    if len(address) > 300:
        raise HTTPException(status_code=400, detail="Address is too long")

    raw, ctype, filename = b"", "", ""
    if file is not None and file.filename:
        raw = file.file.read(MAX_ATTACHMENT_BYTES + 1)
        if len(raw) > MAX_ATTACHMENT_BYTES:
            raise HTTPException(status_code=413, detail="The file must be 8 MB or smaller")
        filename = os.path.basename(file.filename)[:200]
        ctype = validate_document_upload(filename, raw, allowed_exts=ATTACHMENT_EXTS)

    with pool.connection() as conn:
        _public_order(conn, order_number)  # refuse unknown numbers before storing anything

    def _save(key: str, name: str) -> tuple[dict, str]:
        with pool.connection() as conn, conn.transaction():
            expire_holds(conn)
            row = _public_order(conn, order_number, lock=True)
            if row["status"] != "held":
                raise HTTPException(status_code=409, detail="This hold has ended. Please choose your spots again.")
            period = _get_period(conn, row["period_id"])
            found = returned_row(conn.execute(
                "SELECT attachment_key, attachment_name FROM spot_orders WHERE id = %s", (row["id"],)
            ))
            old_key, old_name = found["attachment_key"], found["attachment_name"]
            if period["address_required"] and not address:
                raise HTTPException(status_code=400, detail="Address is required")
            if period["waiver_text"].strip() and not accepted:
                raise HTTPException(status_code=400, detail="Please accept the agreement to continue")
            if period["attachment_required"] and not key and not old_key:
                raise HTTPException(status_code=400, detail=f"Please attach: {period['attachment_label'] or 'the required document'}")
            for booking in _bookings_for_order(conn, row["id"]):
                clean = _clean_answers(period["fields"] or [], answers.get(booking["id"], {}), spot_label=booking["spot_label"])
                conn.execute("UPDATE spot_bookings SET answers = %s WHERE id = %s", (Jsonb(clean), booking["id"]))
            conn.execute(
                "UPDATE spot_orders SET buyer_address = %s, waiver_text = %s, "
                "waiver_accepted_at = CASE WHEN %s THEN now() END, attachment_key = %s, attachment_name = %s, "
                "details_completed_at = now() WHERE id = %s",
                (address, period["waiver_text"], accepted, key or old_key, name or old_name, row["id"]),
            )
            return _public_order_dict(conn, _public_order(conn, order_number)), old_key if key else ""

    if not raw:
        return _save("", "")[0]
    key = f"spot-orders/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"
    with staged_object(get_storage_client(), _bucket(), key, io.BytesIO(raw), length=len(raw), content_type=ctype):
        result, replaced = _save(key, filename)
    if replaced:
        try:
            get_storage_client().remove_object(_bucket(), replaced)
        except Exception:  # left behind, it shows up as an orphan in storage admin
            logger.warning("Could not remove replaced attachment %s", replaced, exc_info=True)
    return result


@router.post(
    "/public/orders/{order_number}/pay-later", dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut,
    response_model_exclude_unset=True,
)
def promise_to_pay(order_number: str, request: Request):
    """Keep the spots while the buyer brings or drops off payment. No permit until it arrives."""
    require_not_demo_mode("Online reservations")
    with pool.connection() as conn, conn.transaction():
        expire_holds(conn)
        row = _public_order(conn, order_number, lock=True)
        if row["status"] != "held":
            raise HTTPException(status_code=409, detail="This hold has ended. Please choose your spots again.")
        if row["details_completed_at"] is None:
            raise HTTPException(status_code=400, detail="Complete the application details first")
        period = _get_period(conn, row["period_id"])
        if not period["pay_later_days"]:
            raise HTTPException(status_code=400, detail="Paying later is not offered for these spots")
        tz = city_timezone(conn)
        # The whole of the last day counts, but never past the end of the period.
        due = datetime.combine(city_today(conn) + timedelta(days=period["pay_later_days"]), time(23, 59), tzinfo=tz)
        due = min(due, period["ends_at"])
        conn.execute(
            "UPDATE spot_orders SET status = 'awaiting_payment', hold_expires_at = %s WHERE id = %s", (due, row["id"])
        )
        email = returned_row(conn.execute("SELECT buyer_email FROM spot_orders WHERE id = %s", (row["id"],)))[0]
        result = _public_order_dict(conn, _public_order(conn, order_number))
        spots = ", ".join(f"{b['map_name']} #{b['spot_label']}" for b in result["bookings"])
        owed = f"${result['total_cents'] / 100:.2f}"
        due_day = due.astimezone(tz).strftime("%B %d, %Y")
        send_notification_email(
            "calendar_reservation_requested",
            f"[DocketHall] Spot reservation awaiting payment: {result['order_number']}",
            f"{spots}\n{owed} is due by {due_day}.",
            link_path="/app#spots",
            request=request,
            conn=conn,
        )

        if check_public_confirm_email_rate_limit(email):
            send_direct_email(
                [email],
                f"[DocketHall] Pay by {due_day} to keep your spot: {result['order_number']}",
                f"{spots}\nPlease pay {owed} by {due_day}, or the spot goes back on sale.\n\n"
                f"{period['pay_later_instructions']}\n\nReference number: {result['order_number']}",
                link_path=f"/reserve/{period_link_name(period['link_name'], period['name'])}",
                request=request,
                conn=conn,
            )
    return result


# ------------------------------------------------------------------ staff: layout


@router.get("/maps")
def list_maps(_: dict = Depends(require_permission("calendar.manage"))):
    with pool.connection() as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM spot_maps ORDER BY sort_order, name").fetchall()]
        return [_map_dict(conn, i) for i in ids]


@router.get("/permit-types")
def list_permit_type_choices(_: dict = Depends(require_permission("calendar.manage"))):
    with pool.connection() as conn:
        if not returned_row(conn.execute("SELECT to_regclass('permit_types')"))[0]:
            return []
        rows = conn.execute("SELECT id, name FROM permit_types WHERE is_active ORDER BY name").fetchall()
    return [{"id": r["id"], "name": r["name"]} for r in rows]


def _check_permit_type(conn: Conn, permit_type_id: int | None) -> None:
    if permit_type_id is not None and not conn.execute(
        "SELECT 1 FROM permit_types WHERE id = %s", (permit_type_id,)
    ).fetchone():
        raise HTTPException(status_code=400, detail="Permit type not found")


@router.post("/maps", status_code=201)
def create_map(body: MapIn, user: dict = Depends(require_permission("calendar.manage"))):
    try:
        with pool.connection() as conn, conn.transaction():
            _check_permit_type(conn, body.permit_type_id)
            map_id = returned_row(conn.execute(
                "INSERT INTO spot_maps (name, description, permit_type_id, is_active, sort_order, "
                "scene_above, scene_below, group_style) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (body.name.strip(), body.description, body.permit_type_id, body.is_active, body.sort_order,
                 body.scene_above, body.scene_below, body.group_style),
            ))[0]
            result = _map_dict(conn, map_id)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="A map with that name already exists") from None
    record_audit(user["username"], "spot_map.created", "spot_maps", map_id, body.name)
    return result


@router.patch("/maps/{map_id}")
def update_map(map_id: int, body: MapPatch, user: dict = Depends(require_permission("calendar.manage"))):
    changes = body.model_dump(exclude_unset=True)
    changes = {k: v for k, v in changes.items() if v is not None or k == "permit_type_id"}
    try:
        with pool.connection() as conn, conn.transaction():
            _map_dict(conn, map_id)
            _check_permit_type(conn, changes.get("permit_type_id"))
            for column, value in changes.items():
                # Column names come from the model above, never from the request.
                conn.execute(f"UPDATE spot_maps SET {column} = %s WHERE id = %s", (value, map_id))
            result = _map_dict(conn, map_id)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="A map with that name already exists") from None
    record_audit(user["username"], "spot_map.updated", "spot_maps", map_id, result["name"])
    return result


def _refuse_if_booked(conn: Conn, where: str, ident: int, what: str) -> None:
    # Abandoned checkouts are not reservations, so they do not stop a deletion.
    conn.execute(
        "DELETE FROM spot_bookings b USING spots s, spot_orders o "
        f"WHERE s.id = b.spot_id AND o.id = b.order_id AND s.{where} = %s "
        "AND o.payment_status = 'unpaid' AND o.status IN ('expired', 'cancelled')",
        (ident,),
    )
    if conn.execute(
        f"SELECT 1 FROM spot_bookings b JOIN spots s ON s.id = b.spot_id WHERE s.{where} = %s LIMIT 1", (ident,)
    ).fetchone():
        raise HTTPException(status_code=409, detail=f"This {what} has reservations. Block or hide it instead.")


@router.delete("/maps/{map_id}")
def delete_map(map_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting spot maps")
    with pool.connection() as conn, conn.transaction():
        name = _map_dict(conn, map_id)["name"]
        expire_holds(conn)
        _refuse_if_booked(conn, "map_id", map_id, "map")
        conn.execute("DELETE FROM spot_maps WHERE id = %s", (map_id,))
    record_audit(user["username"], "spot_map.deleted", "spot_maps", map_id, name)
    return {"deleted": True}


@router.post("/maps/{map_id}/groups", status_code=201)
def add_group(map_id: int, body: GroupIn, user: dict = Depends(require_permission("calendar.manage"))):
    """Add a block of rows x cols spots, numbered left to right, then top to bottom."""
    if body.rows * body.cols > 2000:
        raise HTTPException(status_code=400, detail="A group can hold at most 2000 spots")
    try:
        with pool.connection() as conn, conn.transaction():
            _map_dict(conn, map_id)
            group_id = returned_row(conn.execute(
                "INSERT INTO spot_groups (map_id, label, pos_row, pos_col, price_cents) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (map_id, body.label.strip(), body.pos_row, body.pos_col, body.price_cents),
            ))[0]
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO spots (map_id, group_id, label, row_num, col_num) VALUES (%s, %s, %s, %s, %s)",
                    [
                        (map_id, group_id, f"{body.prefix}{body.first_number + r * body.cols + c}", r + 1, c + 1)
                        for r in range(body.rows)
                        for c in range(body.cols)
                    ],
                )
            result = _map_dict(conn, map_id)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="Those spot numbers are already used on this map") from None
    record_audit(user["username"], "spot_group.created", "spot_maps", map_id, body.label)
    return result


@router.patch("/groups/{group_id}")
def update_group(group_id: int, body: GroupPatch, user: dict = Depends(require_permission("calendar.manage"))):
    changes = body.model_dump(exclude_unset=True)
    changes = {k: v for k, v in changes.items() if v is not None or k == "price_cents"}
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("SELECT map_id FROM spot_groups WHERE id = %s", (group_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Group not found")
        for column, value in changes.items():
            conn.execute(f"UPDATE spot_groups SET {column} = %s WHERE id = %s", (value, group_id))
        result = _map_dict(conn, row[0])
    record_audit(user["username"], "spot_group.updated", "spot_groups", group_id, "")
    return result


@router.delete("/groups/{group_id}")
def delete_group(group_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting spot groups")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("SELECT map_id FROM spot_groups WHERE id = %s", (group_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Group not found")
        expire_holds(conn)
        _refuse_if_booked(conn, "group_id", group_id, "group")
        conn.execute("DELETE FROM spot_groups WHERE id = %s", (group_id,))
        result = _map_dict(conn, row[0])
    record_audit(user["username"], "spot_group.deleted", "spot_groups", group_id, "")
    return result


@router.patch("/spots/{spot_id}")
def update_spot(spot_id: int, body: SpotPatch, user: dict = Depends(require_permission("calendar.manage"))):
    try:
        with pool.connection() as conn, conn.transaction():
            row = conn.execute("SELECT map_id FROM spots WHERE id = %s", (spot_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Spot not found")
            if body.label is not None:
                conn.execute("UPDATE spots SET label = %s WHERE id = %s", (body.label.strip(), spot_id))
            if body.is_blocked is not None:
                conn.execute("UPDATE spots SET is_blocked = %s WHERE id = %s", (body.is_blocked, spot_id))
            result = _map_dict(conn, row[0])
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="That spot number is already used on this map") from None
    record_audit(user["username"], "spot.updated", "spots", spot_id, "")
    return result


# ------------------------------------------------------------------ staff: periods


def _write_period(conn: Conn, body: PeriodIn, period_id: int | None) -> int:
    tz = city_timezone(conn)
    opens = _local(body.sales_open_at, tz, "Sales open")
    starts = _local(body.starts_at, tz, "Start")
    ends = _local(body.ends_at, tz, "End")
    if ends <= starts:
        raise HTTPException(status_code=400, detail="The end must be after the start")
    if opens >= ends:
        raise HTTPException(status_code=400, detail="Sales must open before the period ends")
    keys = [f.key for f in body.fields]
    if len(keys) != len(set(keys)):
        raise HTTPException(status_code=400, detail="Application field keys must be unique")
    map_ids = sorted(set(body.map_ids))
    found = returned_row(conn.execute("SELECT COUNT(*) FROM spot_maps WHERE id = ANY(%s)", (map_ids,)))[0]
    if found != len(map_ids):
        raise HTTPException(status_code=400, detail="Map not found")
    link_name = body.link_name.strip().lower()
    if link_name and not is_link_name(link_name):
        raise HTTPException(
            status_code=400,
            detail="Link name may use letters, numbers and single hyphens, and cannot be a facility or program address",
        )
    if not link_name:
        current = _get_period(conn, period_id) if period_id is not None else None
        link_name = period_link_name(current["link_name"], current["name"]) if current else new_link_name(conn, body.name)
    values = (
        body.name.strip(), opens, starts, ends, body.price_cents, body.hold_minutes,
        Jsonb([f.model_dump() for f in body.fields]), body.waiver_text, body.address_required,
        body.attachment_required, body.attachment_label.strip(), body.is_active,
        body.pay_later_days, body.pay_later_instructions.strip(), link_name,
    )
    columns = (
        "name, sales_open_at, starts_at, ends_at, price_cents, hold_minutes, fields, waiver_text, "
        "address_required, attachment_required, attachment_label, is_active, pay_later_days, pay_later_instructions, link_name"
    )
    marks = ", ".join(["%s"] * len(values))
    if period_id is None:
        period_id = returned_row(conn.execute(
            f"INSERT INTO spot_periods ({columns}) VALUES ({marks}) RETURNING id", values
        ))[0]
    else:
        old = _get_period(conn, period_id)
        sold = conn.execute(
            "SELECT 1 FROM spot_orders WHERE period_id = %s "
            "AND status IN ('held', 'awaiting_payment', 'confirmed') LIMIT 1",
            (period_id,),
        ).fetchone()
        if sold and (old["starts_at"] != starts or old["ends_at"] != ends):
            raise HTTPException(status_code=409, detail="Dates cannot change once spots are reserved")
        conn.execute(f"UPDATE spot_periods SET ({columns}) = ({marks}) WHERE id = %s", (*values, period_id))
        conn.execute("DELETE FROM spot_period_maps WHERE period_id = %s", (period_id,))
    for map_id in map_ids:
        conn.execute("INSERT INTO spot_period_maps (period_id, map_id) VALUES (%s, %s)", (period_id, map_id))
    return period_id


@router.get("/periods")
def list_periods(_: dict = Depends(require_permission("calendar.manage"))):
    with pool.connection() as conn:
        tz = city_timezone(conn)
        rows = conn.execute(f"SELECT {_PERIOD_COLS} FROM spot_periods ORDER BY starts_at DESC, id DESC").fetchall()
        return [_period_dict(conn, r, tz) for r in rows]


@router.post("/periods", status_code=201)
def create_period(body: PeriodIn, user: dict = Depends(require_permission("calendar.manage"))):
    with pool.connection() as conn, conn.transaction():
        period_id = _write_period(conn, body, None)
        result = _period_dict(conn, _get_period(conn, period_id), city_timezone(conn))
    record_audit(user["username"], "spot_period.created", "spot_periods", period_id, body.name)
    return result


@router.put("/periods/{period_id}")
def replace_period(period_id: int, body: PeriodIn, user: dict = Depends(require_permission("calendar.manage"))):
    with pool.connection() as conn, conn.transaction():
        _get_period(conn, period_id)
        _write_period(conn, body, period_id)
        result = _period_dict(conn, _get_period(conn, period_id), city_timezone(conn))
    record_audit(user["username"], "spot_period.updated", "spot_periods", period_id, body.name)
    return result


def _next_year(value: str) -> str:
    dt = datetime.fromisoformat(value)
    try:
        dt = dt.replace(year=dt.year + 1)
    except ValueError:  # 29 February
        dt = dt.replace(year=dt.year + 1, day=28)
    return dt.strftime("%Y-%m-%dT%H:%M")


@router.post("/periods/{period_id}/copy", status_code=201)
def copy_period(period_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    """Next year's period: same maps, price and form, every date moved one year on."""
    with pool.connection() as conn, conn.transaction():
        src = _period_dict(conn, _get_period(conn, period_id), city_timezone(conn))
        old_year = src["starts_at"][:4]
        name = src["name"]
        src["name"] = name.replace(old_year, str(int(old_year) + 1)) if old_year in name else f"{name} (copy)"
        for key in ("sales_open_at", "starts_at", "ends_at"):
            src[key] = _next_year(src[key])
        src["is_active"] = False
        body = PeriodIn.model_validate({k: src[k] for k in PeriodIn.model_fields})
        new_id = _write_period(conn, body, None)
        result = _period_dict(conn, _get_period(conn, new_id), city_timezone(conn))
    record_audit(user["username"], "spot_period.copied", "spot_periods", new_id, result["name"])
    return result


@router.delete("/periods/{period_id}")
def delete_period(period_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting reservation periods")
    with pool.connection() as conn, conn.transaction():
        name = _get_period(conn, period_id)["name"]
        expire_holds(conn)
        conn.execute(
            "DELETE FROM spot_orders WHERE period_id = %s AND payment_status = 'unpaid' "
            "AND status IN ('expired', 'cancelled')",
            (period_id,),
        )
        if conn.execute("SELECT 1 FROM spot_orders WHERE period_id = %s LIMIT 1", (period_id,)).fetchone():
            raise HTTPException(status_code=409, detail="This period has reservations. Turn it off instead.")
        conn.execute("DELETE FROM spot_periods WHERE id = %s", (period_id,))
    record_audit(user["username"], "spot_period.deleted", "spot_periods", period_id, name)
    return {"deleted": True}


# ------------------------------------------------------------------ staff: orders


def _staff_order_dict(conn: Conn, row: Row) -> dict:
    return {
        "id": row["id"], "order_number": row["order_number"], "period_id": row["period_id"], "buyer_name": row["buyer_name"], "buyer_email": row["buyer_email"],
        "buyer_phone": row["buyer_phone"], "buyer_address": row["buyer_address"], "total_cents": row["total_cents"], "status": row["status"],
        "payment_status": row["payment_status"], "payment_method": row["payment_method"], "payment_ref": row["payment_ref"],
        "has_attachment": bool(row["attachment_key"]), "attachment_name": row["attachment_name"], "created_at": row["created_at"].isoformat(),
        "pay_by": row["hold_expires_at"].astimezone(city_timezone(conn)).date().isoformat() if row["status"] == "awaiting_payment" else "",
        "bookings": _bookings_for_order(conn, row["id"]),
    }


_ORDER_COLS = (
    "id, order_number, period_id, buyer_name, buyer_email, buyer_phone, buyer_address, total_cents, status, "
    "payment_status, payment_method, payment_ref, attachment_key, attachment_name, created_at, hold_expires_at"
)


@router.get("/orders")
def list_orders(
    response: Response,
    period_id: int,
    q: str = Query("", max_length=100),
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    """Paid and held orders for one period. Abandoned checkouts are left out."""
    term = q.strip().lower()
    with pool.connection() as conn:
        expire_holds(conn)
        rows = conn.execute(
            f"SELECT {_ORDER_COLS} FROM spot_orders o WHERE period_id = %s "
            "AND (status IN ('held', 'awaiting_payment', 'confirmed') OR payment_status <> 'unpaid') "
            "AND (%s = '' OR position(%s in lower(buyer_name || ' ' || buyer_email || ' ' || order_number)) > 0 "
            "     OR EXISTS (SELECT 1 FROM spot_bookings b JOIN spots s ON s.id = b.spot_id "
            "                WHERE b.order_id = o.id AND (lower(s.label) = %s OR lower(b.tag_number) = %s))) "
            "ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            (period_id, term, term, term, term, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        return [_staff_order_dict(conn, r) for r in rows]


@router.post("/orders", status_code=201)
def create_staff_order(body: StaffOrderIn, user: dict = Depends(require_permission("calendar.manage"))):
    """Record a paper application. The spots are taken only with both application and payment."""
    if not body.application_received:
        raise HTTPException(status_code=400, detail="Confirm that the signed application has been received")
    if body.payment_method == "check" and not body.payment_ref.strip():
        raise HTTPException(status_code=400, detail="Enter the check number")
    with pool.connection() as conn, conn.transaction():
        period = _get_period(conn, body.period_id)
        order_id, number = _create_held_order(
            conn, body, period,
            hold_until=datetime.now(UTC) + timedelta(minutes=5), created_by=user["username"],
        )
        for booking in _bookings_for_order(conn, order_id):
            clean = _clean_answers(period["fields"] or [], body.answers.get(booking["spot_id"], {}), spot_label=booking["spot_label"])
            conn.execute("UPDATE spot_bookings SET answers = %s WHERE id = %s", (Jsonb(clean), booking["id"]))
        conn.execute(
            "UPDATE spot_orders SET buyer_address = %s, waiver_text = %s, waiver_accepted_at = now(), "
            "details_completed_at = now() WHERE id = %s",
            (body.address.strip(), period["waiver_text"], order_id),
        )
        if not confirm_order(
            conn, order_id, method=body.payment_method, reference=body.payment_ref.strip(), actor=user["username"]
        ):
            raise HTTPException(status_code=409, detail="Those spots are no longer available")
        row = returned_row(conn.execute(f"SELECT {_ORDER_COLS} FROM spot_orders WHERE id = %s", (order_id,)))
        result = _staff_order_dict(conn, row)
    record_audit(user["username"], "spot_order.counter_sale", "spot_orders", order_id, number)
    return result


@router.post("/orders/{order_id}/payment")
def record_payment(order_id: int, body: PaymentIn, user: dict = Depends(require_permission("calendar.manage"))):
    """The check or cash promised online has arrived: the spots are now taken and permits issue."""
    if body.payment_method == "check" and not body.payment_ref.strip():
        raise HTTPException(status_code=400, detail="Enter the check number")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("SELECT status FROM spot_orders WHERE id = %s FOR UPDATE", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found")
        # A late payment is accepted while nobody else has taken the spot.
        if row[0] not in ("awaiting_payment", "expired") or not confirm_order(
            conn, order_id, method=body.payment_method, reference=body.payment_ref.strip(), actor=user["username"]
        ):
            raise HTTPException(status_code=409, detail="This reservation can no longer be paid")
        result = _staff_order_dict(
            conn, returned_row(conn.execute(f"SELECT {_ORDER_COLS} FROM spot_orders WHERE id = %s", (order_id,)))
        )
        page = spot_order_page(conn, order_id)
        if result["buyer_email"]:
            send_direct_email(
                [result["buyer_email"]],
                f"[DocketHall] Payment received: {result['order_number']}",
                "Your reservation is confirmed: "
                + ", ".join(f"{b['map_name']} #{b['spot_label']}" for b in result["bookings"]),
                link_path=page,
                conn=conn,
            )
    record_audit(user["username"], "spot_order.payment_recorded", "spot_orders", order_id, result["order_number"])
    return result


@router.post("/orders/{order_id}/release")
def release_unpaid_order(order_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    """Put the spots of an unpaid reservation back on sale."""
    require_not_demo_mode("Releasing reservations")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "UPDATE spot_orders SET status = 'cancelled' WHERE id = %s AND status = 'awaiting_payment' "
            "RETURNING order_number",
            (order_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=409, detail="Only a reservation awaiting payment can be released")
        conn.execute("UPDATE spot_bookings SET status = 'cancelled' WHERE order_id = %s", (order_id,))
    record_audit(user["username"], "spot_order.released", "spot_orders", order_id, row[0])
    return {"released": True}


@router.get("/orders/{order_id}/attachment")
def download_attachment(order_id: int, _: dict = Depends(require_permission("calendar.manage"))):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT attachment_key, attachment_name FROM spot_orders WHERE id = %s", (order_id,)
        ).fetchone()
    if not row or not row["attachment_key"]:
        raise HTTPException(status_code=404, detail="No attachment")
    obj = get_object_or_404(_bucket(), row["attachment_key"])
    try:
        data = read_object_limited(obj, MAX_ATTACHMENT_BYTES)
    finally:
        obj.close()
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(row['attachment_name'] or 'attachment')}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/bookings/{booking_id}")
def update_booking(booking_id: int, body: BookingPatch, user: dict = Depends(require_permission("calendar.manage"))):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE spot_bookings SET tag_number = %s WHERE id = %s RETURNING id",
            (body.tag_number.strip(), booking_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Booking not found")
    record_audit(user["username"], "spot_booking.tagged", "spot_bookings", booking_id, body.tag_number)
    return {"id": booking_id, "tag_number": body.tag_number.strip()}


def _stripe_refund(session_id: str, booking_id: int, amount_cents: int) -> str:
    stripe = stripe_api.get_active_stripe_secrets()
    if not stripe:
        raise HTTPException(status_code=400, detail="Stripe is not enabled, so the card cannot be refunded")
    session = stripe_api.stripe_request("GET", f"/v1/checkout/sessions/{urllib.parse.quote(session_id, safe='')}", stripe[0])
    intent = session.get("payment_intent")
    if not intent:
        raise HTTPException(status_code=409, detail="No card payment was found to refund")
    refund = stripe_api.stripe_request(
        "POST", "/v1/refunds", stripe[0],
        form_data={"payment_intent": intent, "amount": str(amount_cents)},
        # A retry after a lost response must not refund twice.
        idempotency_key=f"spot-refund-{tenancy.get_current_tenant_slug() or 'default'}-{booking_id}",
    )
    return str(refund.get("id") or "")


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, body: CancelIn, user: dict = Depends(require_permission("calendar.manage"))):
    """Free the spot, revoke its permit and, if asked, refund that spot's price."""
    require_not_demo_mode("Cancelling reservations")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT b.status, b.price_cents, b.permit_id, o.id, o.payment_status, o.payment_method, o.payment_ref "
            "FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id WHERE b.id = %s FOR UPDATE OF b, o",
            (booking_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Booking not found")
        status, price, permit_id = row["status"], row["price_cents"], row["permit_id"]
        order_id, pay_status, method = row["id"], row["payment_status"], row["payment_method"]
        pay_ref = row["payment_ref"]
        if status != "confirmed":
            raise HTTPException(status_code=409, detail="Only a confirmed reservation can be cancelled")
        refunded, ref = 0, ""
        if body.refund:
            if pay_status not in ("paid", "partial_refund"):
                raise HTTPException(status_code=409, detail="There is no payment to refund")
            if method == "stripe":
                ref = _stripe_refund(pay_ref, booking_id, price)
            else:
                ref = body.refund_ref.strip()
                if not ref:
                    raise HTTPException(status_code=400, detail="Enter the refund check number or receipt")
            refunded = price
        conn.execute(
            "UPDATE spot_bookings SET status = 'cancelled', refunded_cents = %s WHERE id = %s", (refunded, booking_id)
        )
        revoke_sold_permit(
            conn, permit_id, actor=user["username"], refund_cents=refunded, method=method, reference=ref,
            source=PERMIT_SOURCE,
        )
        found = returned_row(conn.execute(
            "SELECT COUNT(*) FILTER (WHERE b.status = 'confirmed') AS still_booked, SUM(b.refunded_cents) AS refunded, "
            "MAX(o.total_cents) AS total_cents "
            "FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id WHERE o.id = %s",
            (order_id,),
        ))
        left, total_refunded, total = found["still_booked"], found["refunded"], found["total_cents"]
        if total_refunded:
            pay_status = "refunded" if total_refunded >= total else "partial_refund"
        conn.execute(
            "UPDATE spot_orders SET status = %s, payment_status = %s WHERE id = %s",
            ("confirmed" if left else "cancelled", pay_status, order_id),
        )
        result = _staff_order_dict(
            conn, returned_row(conn.execute(f"SELECT {_ORDER_COLS} FROM spot_orders WHERE id = %s", (order_id,)))
        )
    record_audit(
        user["username"], "spot_booking.cancelled", "spot_bookings", booking_id,
        f"{result['order_number']}: refunded ${refunded / 100:.2f}" if refunded else result["order_number"],
    )
    return result
