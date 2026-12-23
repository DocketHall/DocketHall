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

"""Reserving spots online: see what is open, hold it, fill in the application, and promise to pay."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, UTC
import io
import logging
import os
import secrets
import uuid

from fastapi import HTTPException, Request
from psycopg.errors import DeadlockDetected, ExclusionViolation

from ... import stripe_api
from ...civic_time import city_timezone, city_today
from ...db import pool
from ...env import settings as env_settings
from ...mail import send_direct_email, send_notification_email
from ...rate_limit import check_public_confirm_email_rate_limit
from ...rows import Conn, Row
from ...storage import get_storage_client, staged_object
from . import queries
from .layout import load_map
from .links import period_link_name
from .models import HoldIn
from .orders import UNPAID_STATES, expire_holds
from .periods import get_period, period_dict

logger = logging.getLogger(__name__)

MAX_ACTIVE_HOLDS_PER_EMAIL = 3


def attachment_bucket() -> str:
    return "records" if env_settings.s3_bucket is None else env_settings.s3_bucket


# ------------------------------------------------------------------ shared with staff orders


def bookings_for_order(conn: Conn, order_id: int) -> list[dict]:
    return [
        {
            "id": r["id"], "spot_id": r["spot_id"], "spot_label": r["label"], "map_id": r["map_id"], "map_name": r["name"],
            "price_cents": r["price_cents"], "status": r["status"], "answers": r["answers"] or {}, "tag_number": r["tag_number"],
            "permit_id": r["permit_id"], "refunded_cents": r["refunded_cents"],
        }
        for r in queries.bookings_of_order(conn, order_id)
    ]


def clean_answers(fields: list[dict], answers: dict, *, spot_label: str) -> dict:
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


def create_held_order(conn: Conn, body: HoldIn, period: Row, *, hold_until: datetime, created_by: str) -> tuple[int, str]:
    """Add an order and hold its spots. Returns its id and number. Raises 409 when any spot is already taken."""
    spot_ids = sorted(set(body.spot_ids))
    spots = queries.spots_for_sale(conn, period["id"], period["price_cents"], spot_ids)
    if len(spots) != len(spot_ids) or any(s["is_blocked"] or not s["is_active"] for s in spots):
        raise HTTPException(status_code=409, detail="One of those spots is not available")

    expire_holds(conn)
    # The order number is the buyer's only credential, so it must not be guessable.
    number = f"SPT-{city_today(conn).year}-{secrets.token_hex(8).upper()}"
    order_id = queries.insert_order(conn, {
        "order_number": number, "period_id": period["id"], "buyer_name": body.name.strip(),
        "buyer_email": body.email.strip().lower(), "buyer_phone": body.phone.strip(),
        "total_cents": sum(s["price_cents"] for s in spots), "hold_expires_at": hold_until, "created_by": created_by,
    })
    for spot in spots:
        try:
            with conn.transaction():
                queries.insert_booking(conn, {
                    "order_id": order_id, "spot_id": spot["id"], "starts_at": period["starts_at"],
                    "ends_at": period["ends_at"], "price_cents": spot["price_cents"],
                })
        except (ExclusionViolation, DeadlockDetected):
            raise HTTPException(status_code=409, detail=f"Spot {spot['label']} was just taken") from None
    return order_id, number


# ------------------------------------------------------------------ what is on sale


def public_periods(limit: int, offset: int) -> list[dict]:
    """Periods that are on sale or coming up, each with the active maps it covers."""
    with pool.connection() as conn:
        tz = city_timezone(conn)
        periods = [period_dict(conn, r, tz) for r in queries.public_periods(conn, limit, offset)]
        maps = {m["id"]: {"id": m["id"], "name": m["name"], "description": m["description"]} for m in queries.active_maps(conn)}
    for p in periods:
        p["maps"] = [maps[i] for i in p.pop("map_ids") if i in maps]
    return periods


def public_map(period_id: int, map_id: int) -> dict:
    """One diagram. Each spot is open or not; nothing says who holds it."""
    with pool.connection() as conn:
        period = get_period(conn, period_id)
        layout = load_map(conn, map_id) if queries.period_covers_map(conn, period_id, map_id) else None
        if not layout or not layout["is_active"] or not period["is_active"] or period["ends_at"] <= datetime.now(UTC):
            raise HTTPException(status_code=404, detail="Map not found")
        taken = queries.taken_spots(conn, map_id, period["starts_at"], period["ends_at"])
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


# ------------------------------------------------------------------ a buyer's order


@dataclass(frozen=True)
class Application:
    address: str
    waiver_accepted: bool
    answers: dict[int, dict]  # by booking


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes
    content_type: str


def _find(conn: Conn, number: str, *, lock: bool = False) -> Row:
    row = queries.order_by_number(conn, number.strip().upper(), lock=lock)
    if not row:
        raise HTTPException(status_code=404, detail="Reservation not found")
    return row


def _find_held(conn: Conn, number: str) -> Row:
    """The order, locked, while its hold still runs."""
    expire_holds(conn)
    row = _find(conn, number, lock=True)
    if row["status"] != "held":
        raise HTTPException(status_code=409, detail="This hold has ended. Please choose your spots again.")
    return row


def _order_dict(conn: Conn, number: str) -> dict:
    row = _find(conn, number)
    tz = city_timezone(conn)
    period = period_dict(conn, get_period(conn, row["period_id"]), tz)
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
            for b in bookings_for_order(conn, row["id"])
        ],
    }


def hold_spots(body: HoldIn) -> dict:
    card_payments = bool(stripe_api.get_active_stripe_secrets())
    email = body.email.strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="An email address is required")
    with pool.connection() as conn, conn.transaction():
        period = get_period(conn, body.period_id)
        now = datetime.now(UTC)
        if not period["is_active"] or not (period["sales_open_at"] <= now < period["ends_at"]):
            raise HTTPException(status_code=409, detail="These spots are not on sale right now")
        if not card_payments and not period["pay_later_days"]:
            raise HTTPException(status_code=400, detail="Online reservations are not available. Please contact city hall.")
        expire_holds(conn)
        if queries.count_unpaid_orders(conn, email) >= MAX_ACTIVE_HOLDS_PER_EMAIL:
            raise HTTPException(status_code=429, detail="Finish or release your other reservations first")
        _, number = create_held_order(
            conn, body, period, hold_until=now + timedelta(minutes=period["hold_minutes"]), created_by=""
        )
        return _order_dict(conn, number)


def get_order(number: str) -> dict:
    with pool.connection() as conn:
        expire_holds(conn)
        return _order_dict(conn, number)


def release(number: str) -> None:
    with pool.connection() as conn, conn.transaction():
        row = _find(conn, number, lock=True)
        if row["status"] not in UNPAID_STATES:
            raise HTTPException(status_code=409, detail="Only an unpaid reservation can be released")
        queries.cancel_order(conn, row["id"])


def save_application(number: str, application: Application, attachment: Attachment | None) -> dict:
    """Save the answers, address, waiver and attachment for a held order."""
    with pool.connection() as conn:
        _find(conn, number)  # refuse unknown numbers before storing anything
    if attachment is None:
        return _save_application(number, application, "", "")[0]
    key = f"spot-orders/{uuid.uuid4().hex}{os.path.splitext(attachment.filename)[1].lower()}"
    raw = attachment.content
    with staged_object(
        get_storage_client(), attachment_bucket(), key, io.BytesIO(raw), length=len(raw), content_type=attachment.content_type
    ):
        result, replaced = _save_application(number, application, key, attachment.filename)
    if replaced:
        try:
            get_storage_client().remove_object(attachment_bucket(), replaced)
        except Exception:  # left behind, it shows up as an orphan in storage admin
            logger.warning("Could not remove replaced attachment %s", replaced, exc_info=True)
    return result


def _save_application(number: str, application: Application, key: str, filename: str) -> tuple[dict, str]:
    """Returns the order and the stored file that ``key`` replaced, if any."""
    with pool.connection() as conn, conn.transaction():
        order = _find_held(conn, number)
        period = get_period(conn, order["period_id"])
        old_key = order["attachment_key"]
        if period["address_required"] and not application.address:
            raise HTTPException(status_code=400, detail="Address is required")
        if period["waiver_text"].strip() and not application.waiver_accepted:
            raise HTTPException(status_code=400, detail="Please accept the agreement to continue")
        if period["attachment_required"] and not key and not old_key:
            raise HTTPException(status_code=400, detail=f"Please attach: {period['attachment_label'] or 'the required document'}")
        for booking in bookings_for_order(conn, order["id"]):
            given = application.answers.get(booking["id"], {})
            queries.save_answers(conn, booking["id"], clean_answers(period["fields"] or [], given, spot_label=booking["spot_label"]))
        queries.save_details(
            conn, order["id"], address=application.address, waiver_text=period["waiver_text"],
            accepted=application.waiver_accepted, attachment_key=key or old_key,
            attachment_name=filename or order["attachment_name"],
        )
        return _order_dict(conn, number), old_key if key else ""


def promise_to_pay(number: str, request: Request) -> dict:
    """Keep the spots while the buyer brings or drops off payment. No permit until it arrives."""
    with pool.connection() as conn, conn.transaction():
        order = _find_held(conn, number)
        if order["details_completed_at"] is None:
            raise HTTPException(status_code=400, detail="Complete the application details first")
        period = get_period(conn, order["period_id"])
        if not period["pay_later_days"]:
            raise HTTPException(status_code=400, detail="Paying later is not offered for these spots")
        tz = city_timezone(conn)
        # The whole of the last day counts, but never past the end of the period.
        due = datetime.combine(city_today(conn) + timedelta(days=period["pay_later_days"]), time(23, 59), tzinfo=tz)
        due = min(due, period["ends_at"])
        queries.await_payment(conn, order["id"], due)
        result = _order_dict(conn, number)
        _send_payment_reminder(conn, result, order["buyer_email"], period, due.astimezone(tz).strftime("%B %d, %Y"), request)
    return result


def _send_payment_reminder(conn: Conn, order: dict, email: str, period: Row, due_day: str, request: Request) -> None:
    """Tell staff to expect a payment, and the buyer when it is due."""
    spots = ", ".join(f"{b['map_name']} #{b['spot_label']}" for b in order["bookings"])
    owed = f"${order['total_cents'] / 100:.2f}"
    send_notification_email(
        "calendar_reservation_requested",
        f"[DocketHall] Spot reservation awaiting payment: {order['order_number']}",
        f"{spots}\n{owed} is due by {due_day}.",
        link_path="/app#spots",
        request=request,
        conn=conn,
    )
    if check_public_confirm_email_rate_limit(email):
        send_direct_email(
            [email],
            f"[DocketHall] Pay by {due_day} to keep your spot: {order['order_number']}",
            f"{spots}\nPlease pay {owed} by {due_day}, or the spot goes back on sale.\n\n"
            f"{period['pay_later_instructions']}\n\nReference number: {order['order_number']}",
            link_path=f"/reserve/{period_link_name(period['link_name'], period['name'])}",
            request=request,
            conn=conn,
        )
