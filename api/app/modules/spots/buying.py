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
import hashlib
import io
import math
import os
import secrets
from urllib.parse import urlencode
import uuid

from fastapi import Request
from psycopg.errors import DeadlockDetected, ExclusionViolation

from ...refusals import Conflict, NotAllowed, NotFound, Refusal, TooMany
from ...registry.file_use import remove_unused_files
from ...values.money import format_cents
from ...values.dates import long_date
from ...payments import stripe_api
from ...people import residency
from ...auth.sessions import current_user, in_person
from ...values.civic_time import city_timezone, city_today
from ...db import pool
from ...env import settings as env_settings
from ...values.field_errors import REQUIRED, field_error, require_contact
from ...messages.mail import email_base_url, send_direct_email, send_notification_email
from ...messages.mail_server import get_smtp_config
from ...payments.payment_links import build_external_payment_url
from ...limits.public_limits import visitor_key
from ...limits.rate_limit import check_public_confirm_email_rate_limit
from ...db.rows import Conn, Row
from ...site_settings.contact import pay_at_city_hall
from ...storage import get_storage_client, staged_object
from ...tenancy import tenant_object_key
from . import queries
from .layout import load_map
from .links import unpaid_order_path
from .models import HoldIn
from .orders import UNPAID_STATES, expire_holds
from .periods import get_period, is_on_sale, period_dict
from .renewals import is_kept_from, kept_spots, own_email, refuse_kept

MAX_ACTIVE_HOLDS_PER_EMAIL = 3
# A household or a small group. Staff may record more at the counter.
MAX_SPOTS_ONLINE = 10
# Unpaid spots held from one internet address. Many buyers may share one when sales open, and each spot stops counting
# once it is paid for, released, or kept for a buyer who confirmed their email.
MAX_SPOTS_PER_CLIENT = 60
# Of those, spots kept for days for buyers whose email nobody could confirm, because the city sends no mail.
MAX_UNCONFIRMED_PROMISES_PER_CLIENT = 20
# Time to open the emailed link that keeps spots for a later payment.
CONFIRM_LINK_MINUTES = 30
# Time to look over the order after the application is sent, so that checking it does not cost the buyer their spots.
CHECK_ORDER_MINUTES = 5
CONFIRM_ADDRESS = "/api/calendar/spots/public/confirm"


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


def clean_answers(fields: list[dict], answers: dict, *, asked_for: int, spot_label: str) -> dict:
    """The answers for one spot. ``asked_for`` is the id they were sent under, which names the field in an error."""
    out = {}
    for f in fields:
        control = ("answers", f"answers.{asked_for}.{f['key']}")
        value = str(answers.get(f["key"], "") or "").strip()
        if f.get("required") and not value:
            raise field_error(f"{f['label']} is required for spot {spot_label}", control)
        if value and f.get("type") == "select" and value not in f.get("options", []):
            raise field_error(f"{f['label']} for spot {spot_label} must be one of the listed choices", control)
        if len(value) > 128:
            raise field_error(f"{f['label']} for spot {spot_label} must be 128 characters or fewer", control)
        out[f["key"]] = value
    return out


def create_held_order(
    conn: Conn, body: HoldIn, period: Row, *, hold_until: datetime, created_by: str, client_key: str = "",
    household_key: str = "", reduced_to: int | None = None, price_reason: str = "",
) -> tuple[int, str]:
    """Add an order and hold its spots. Returns its id and number. Raises 409 when any spot is already taken.

    ``reduced_to`` is what staff ask for each spot instead of its price.
    """
    spot_ids = sorted(set(body.spot_ids))
    spots = queries.spots_for_sale(conn, period["id"], period["price_cents"], spot_ids)
    if len(spots) != len(spot_ids) or any(s["is_blocked"] or not s["is_active"] for s in spots):
        raise Conflict("One of those spots is not available")
    if reduced_to is not None and any(reduced_to >= s["price_cents"] for s in spots):
        raise field_error("A reduced price must be lower than the price of every spot chosen", "reduced_price_cents")
    prices = {s["id"]: s["price_cents"] if reduced_to is None else reduced_to for s in spots}

    expire_holds(conn)
    # The order number is the buyer's only credential, so it must not be guessable.
    number = f"SPT-{city_today(conn).year}-{secrets.token_hex(8).upper()}"
    order_id = queries.insert_order(conn, {
        "order_number": number, "period_id": period["id"], "buyer_name": body.name,
        "buyer_email": body.email.lower(), "buyer_phone": body.phone,
        "total_cents": sum(prices.values()), "hold_expires_at": hold_until, "created_by": created_by,
        "client_key": client_key, "household_key": household_key, "price_reason": price_reason,
    })
    for spot in spots:
        try:
            with conn.transaction():
                queries.insert_booking(conn, {
                    "order_id": order_id, "spot_id": spot["id"], "starts_at": period["starts_at"],
                    "ends_at": period["ends_at"], "price_cents": prices[spot["id"]],
                })
        except (ExclusionViolation, DeadlockDetected):
            raise Conflict(f"Spot {spot['label']} was just taken") from None
    return order_id, number


# ------------------------------------------------------------------ what is on sale


def public_periods(limit: int, offset: int) -> list[dict]:
    """Periods that are on sale or coming up, each with the active maps it covers."""
    with pool.connection() as conn:
        tz = city_timezone(conn)
        periods = [period_dict(conn, r, tz) for r in queries.public_periods(conn, limit, offset)]
        sends_links = bool(get_smtp_config(conn))
        maps = {m["id"]: {"id": m["id"], "name": m["name"], "description": m["description"]} for m in queries.active_maps(conn)}
    for p in periods:
        p["maps"] = [maps[i] for i in p.pop("map_ids") if i in maps]
        p["email_required"] = sends_links and p["pay_later_days"] > 0
    return periods


def _spot_state(spot: dict, taken: set[int], kept: dict[int, str], email: str) -> str:
    if spot["is_blocked"]:
        return "unavailable"
    if spot["id"] in taken:
        return "taken"
    if spot["id"] not in kept:
        return "open"
    return "kept" if is_kept_from(kept, spot["id"], email) else "yours"


def public_map(period_id: int, map_id: int, user: dict | None) -> dict:
    """One diagram. Each spot is open or not; nothing says who holds it, except to somebody who can renew their own."""
    with pool.connection() as conn:
        period = get_period(conn, period_id)
        layout = load_map(conn, map_id) if queries.period_covers_map(conn, period_id, map_id) else None
        if not layout or not layout["is_active"] or not period["is_active"] or period["ends_at"] <= datetime.now(UTC):
            raise NotFound("Map not found")
        taken = queries.taken_spots(conn, map_id, period["starts_at"], period["ends_at"])
        kept = kept_spots(conn, period)
    groups = [
        {
            "id": g["id"], "label": g["label"], "pos_row": g["pos_row"], "pos_col": g["pos_col"],
            "spots": [
                {
                    "id": s["id"], "label": s["label"], "row": s["row"], "col": s["col"],
                    "price_cents": g["price_cents"] or period["price_cents"],
                    "state": _spot_state(s, taken, kept, own_email(user)),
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
        raise NotFound("Reservation not found")
    return row


def _find_held(conn: Conn, number: str) -> Row:
    """The order, locked, while its hold still runs."""
    expire_holds(conn)
    row = _find(conn, number, lock=True)
    if row["status"] != "held":
        raise Conflict("This hold has ended. Please choose your spots again.")
    return row


def _can_extend(order: Row) -> bool:
    """Whether asking for more time would still give at least a minute."""
    return order["status"] == "held" and order["hold_expires_at"] + timedelta(minutes=1) <= order["created_at"] + queries.MAX_HOLD


def _seconds_left(order: Row) -> int:
    if order["status"] != "held":
        return 0
    return max(1, math.ceil((order["hold_expires_at"] - datetime.now(UTC)).total_seconds()))


def _payment_url(base_url: str, order: Row) -> str:
    """The city's payment page, with this order's amount and reference number, and the buyer's name where supported.

    Anyone with the order number is shown this address, so it does not hold the buyer's email address or phone number.
    """
    return build_external_payment_url(base_url, order["order_number"], order["total_cents"], payer={"name": order["buyer_name"]})


def _order_dict(conn: Conn, number: str) -> dict:
    row = _find(conn, number)
    tz = city_timezone(conn)
    period = period_dict(conn, get_period(conn, row["period_id"]), tz)
    pay_page = stripe_api.get_external_payment_url(conn)
    return {
        "id": row["id"],
        "order_number": row["order_number"],
        "status": row["status"],
        "payment_status": row["payment_status"],
        "total_cents": row["total_cents"],
        "hold_expires_at": row["hold_expires_at"].isoformat() if row["hold_expires_at"] else "",
        "hold_seconds_left": _seconds_left(row),
        "can_extend_hold": _can_extend(row),
        "details_complete": row["details_completed_at"] is not None,
        "buyer_name": row["buyer_name"],
        "pay_by": row["hold_expires_at"].astimezone(tz).date().isoformat() if row["status"] == "awaiting_payment" and row["hold_expires_at"] else "",
        "payment_url": _payment_url(pay_page, row) if row["status"] == "awaiting_payment" else "",
        "other_ways_to_pay": period["pay_later_instructions"] or pay_at_city_hall(conn, f"reference number {row['order_number']}"),
        "online_payment": bool(pay_page),
        "emails_payment_link": bool(pay_page and row["buyer_email"] and get_smtp_config(conn)),
        "needs_email_confirmation": row["status"] == "held" and bool(row["confirm_token_hash"]),
        "period": period,
        "bookings": [
            {k: b[k] for k in ("id", "spot_id", "spot_label", "map_name", "price_cents", "status", "tag_number")}
            for b in bookings_for_order(conn, row["id"])
        ],
    }


def _refuse_too_many_for_client(conn: Conn, client_key: str, more: int) -> None:
    if client_key and queries.count_client_spots(conn, client_key) + more > MAX_SPOTS_PER_CLIENT:
        raise TooMany(
            "Many unpaid spots are being held from your internet connection. Pay for or release some, or try again in a few minutes.",
        )


def _household_for(conn: Conn, period: Row, user: dict | None, wanted: int) -> str:
    """The verified address that a residents-only order counts toward. Refuses anyone who has none, or no room left."""
    if not user:
        raise NotAllowed("These spots are for residents. Sign in to reserve one.")
    # A platform support session has no account in the city, and its id may be somebody else's.
    households = [] if user.get("is_platform_support") else residency.resident_households(conn, user["id"])
    if not households:
        raise NotAllowed(
            "These spots are for residents. Ask the city to verify your address under My Account, or contact city hall.",
        )
    limit = period["household_limit"]
    if not limit:
        return households[0]
    for key in households:
        queries.lock_household(conn, period["id"], key)
    expire_holds(conn)
    left = {key: limit - queries.count_household_spots(conn, period["id"], key) for key in households}
    best = max(households, key=lambda key: left[key])
    if left[best] < wanted:
        raise Conflict(
            f"Each household can have {limit} {'spot' if limit == 1 else 'spots'} here, counting everyone at your address. "
            + (f"You can reserve {left[best]} more." if left[best] > 0 else "Yours has them already."),
        )
    return best


def hold_spots(body: HoldIn, request: Request) -> dict:
    card_payments = bool(stripe_api.get_active_stripe_secrets())
    email = body.email.lower()
    require_contact(email, body.phone, "email", "phone")
    wanted = len(set(body.spot_ids))
    if wanted > MAX_SPOTS_ONLINE:
        raise Refusal(f"Choose at most {MAX_SPOTS_ONLINE} spots at a time. For a larger group, contact city hall.")
    client_key = visitor_key(request)
    user = in_person(current_user(request))
    with pool.connection() as conn, conn.transaction():
        card_payments = card_payments and not stripe_api.key_rejected(conn)
        period = get_period(conn, body.period_id)
        now = datetime.now(UTC)
        if not is_on_sale(period, now):
            raise Conflict("These spots are not on sale right now")
        if not card_payments and not period["pay_later_days"]:
            raise Refusal("Online reservations are not available. Please contact city hall.")
        if not email and period["pay_later_days"] and get_smtp_config(conn):
            raise field_error("Enter an email address: paying later depends on a link that we email to you", "email")
        refuse_kept(conn, period, body.spot_ids, user)
        if client_key:
            queries.lock_client(conn, client_key)
        household_key = _household_for(conn, period, user, wanted) if period["residents_only"] else ""
        expire_holds(conn)
        _refuse_too_many_for_client(conn, client_key, wanted)
        if queries.count_unpaid_orders(conn, email, body.phone) >= MAX_ACTIVE_HOLDS_PER_EMAIL:
            raise TooMany("Finish or release your other reservations first")
        _, number = create_held_order(
            conn, body, period, hold_until=now + timedelta(minutes=period["hold_minutes"]), created_by="",
            client_key=client_key, household_key=household_key,
        )
        return _order_dict(conn, number)


def get_order(number: str) -> dict:
    with pool.connection() as conn:
        expire_holds(conn)
        return _order_dict(conn, number)


def extend_hold(number: str) -> dict:
    """Start the time to finish again, up to queries.MAX_HOLD from when the spots were chosen."""
    with pool.connection() as conn, conn.transaction():
        order = _find_held(conn, number)
        if not _can_extend(order):
            raise Conflict("These spots cannot be held any longer without payment. Finish before the time runs out.")
        period = get_period(conn, order["period_id"])
        minutes = max(period["hold_minutes"], CONFIRM_LINK_MINUTES) if order["confirm_token_hash"] else period["hold_minutes"]
        queries.extend_hold(conn, order["id"], minutes)
        return _order_dict(conn, number)


def release(number: str) -> None:
    with pool.connection() as conn, conn.transaction():
        row = _find(conn, number, lock=True)
        if row["status"] not in UNPAID_STATES:
            raise Conflict("Only an unpaid reservation can be released")
        queries.cancel_orders(conn, [row["id"]])
        files = queries.forget_attachments(conn, order_ids=[row["id"]])
    remove_unused_files(files)


def save_application(number: str, application: Application, attachment: Attachment | None) -> dict:
    """Save the answers, address, waiver and attachment for a held order."""
    with pool.connection() as conn:
        _find(conn, number)  # refuse unknown numbers before storing anything
    if attachment is None:
        return _save_application(number, application, "", "")[0]
    key = tenant_object_key(f"spot-orders/{uuid.uuid4().hex}{os.path.splitext(attachment.filename)[1].lower()}")
    raw = attachment.content
    with staged_object(
        get_storage_client(), attachment_bucket(), key, io.BytesIO(raw), length=len(raw), content_type=attachment.content_type
    ):
        result, replaced = _save_application(number, application, key, attachment.filename)
    remove_unused_files([replaced])
    return result


def _save_application(number: str, application: Application, key: str, filename: str) -> tuple[dict, str]:
    """Returns the order and the stored file that ``key`` replaced, if any."""
    with pool.connection() as conn, conn.transaction():
        order = _find_held(conn, number)
        period = get_period(conn, order["period_id"])
        old_key = order["attachment_key"]
        if period["address_required"] and not application.address:
            raise field_error(REQUIRED, "address")
        if period["waiver_text"].strip() and not application.waiver_accepted:
            raise field_error("Please accept the agreement to continue", "waiver_accepted")
        if period["attachment_required"] and not key and not old_key:
            raise field_error(f"Please attach: {period['attachment_label'] or 'the required document'}", "file")
        for booking in bookings_for_order(conn, order["id"]):
            given = application.answers.get(booking["id"], {})
            queries.save_answers(conn, booking["id"], clean_answers(period["fields"] or [], given, asked_for=booking["id"], spot_label=booking["spot_label"]))
        queries.save_details(
            conn, order["id"], address=application.address, waiver_text=period["waiver_text"],
            accepted=application.waiver_accepted, attachment_key=key or old_key,
            attachment_name=filename or order["attachment_name"],
        )
        queries.extend_hold(conn, order["id"], CHECK_ORDER_MINUTES)
        return _order_dict(conn, number), old_key if key else ""


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def confirm_link(token: str) -> str:
    return f"{CONFIRM_ADDRESS}?{urlencode({'token': token})}"


def _is_own_address(user: dict | None, email: str) -> bool:
    """Whether the person signed in has proven that this address is theirs."""
    return bool(email) and own_email(user) == email


def _period_to_pay_later(conn: Conn, order: Row) -> Row:
    if order["details_completed_at"] is None:
        raise Refusal("Complete the application details first")
    period = get_period(conn, order["period_id"])
    if not period["pay_later_days"]:
        raise Refusal("Paying later is not offered for these spots")
    return period


def _ask_to_confirm(conn: Conn, order: Row, period: Row, link_base: str) -> bool:
    """Email the link that keeps the spots. False when the city sends no mail."""
    email = order["buyer_email"]
    if not link_base or not get_smtp_config(conn):
        return False
    if not email:
        raise Refusal(
            "Paying later depends on a link that we email to you. Pay now, or release these spots and choose them again with an email address.",
        )
    if not check_public_confirm_email_rate_limit(email, "spot"):
        raise TooMany(
            f"We already sent several emails to {email}. Open the link in the latest one, pay now, or contact city hall.",
        )
    token = secrets.token_urlsafe(32)
    queries.wait_for_link(conn, order["id"], _hash_token(token), CONFIRM_LINK_MINUTES)
    return bool(send_direct_email(
        [email],
        f"Confirm your reservation: {order['order_number']}",
        f"Someone used this address to reserve spots for {period['name']} and pay later.\n\n"
        f"To keep the spots, open this link and press Keep My Spots: {link_base}{confirm_link(token)}\n\n"
        f"The link works for up to {CONFIRM_LINK_MINUTES} minutes, unless you ask for more time on the reservation page. After that the spots go back on sale. "
        "If you did not ask for this, ignore this email.",
        conn=conn,
        expires_in=timedelta(minutes=CONFIRM_LINK_MINUTES),
    ))


def promise_to_pay(number: str, request: Request) -> dict:
    """Keep the spots while the buyer brings or drops off payment. No permit until it arrives.

    Only a buyer who can be reached keeps them for days. Unless they are signed in with that address, they first open an
    emailed link. Where the city sends no mail nobody can be asked, so each client keeps only a few this way.
    """
    user = in_person(current_user(request))
    link_base = email_base_url()
    with pool.connection() as conn, conn.transaction():
        client_key = _find(conn, number)["client_key"]
        if client_key:
            queries.lock_client(conn, client_key)
        order = _find_held(conn, number)
        period = _period_to_pay_later(conn, order)
        if _is_own_address(user, order["buyer_email"]):
            return _keep_until_paid(conn, order, period, confirmed=True)
        if _ask_to_confirm(conn, order, period, link_base):
            return _order_dict(conn, number)
        spots = len(bookings_for_order(conn, order["id"]))
        if client_key and queries.count_client_spots(conn, client_key, promised_only=True) + spots > MAX_UNCONFIRMED_PROMISES_PER_CLIENT:
            raise TooMany(
                "Many spots are already kept for later payment from your internet connection. Pay now, sign in with a confirmed email address, or contact city hall.",
            )
        return _keep_until_paid(conn, order, period, confirmed=False)


def find_unconfirmed(token: str) -> dict | None:
    """The order an emailed link was sent for, while the link still works."""
    with pool.connection() as conn:
        row = queries.order_by_token(conn, _hash_token(token))
        return _order_dict(conn, row["order_number"]) if row else None


def confirm(token: str) -> dict | None:
    """Keep the spots of the order an emailed link was sent for. None when the link no longer works."""
    token_hash = _hash_token(token)
    with pool.connection() as conn, conn.transaction():
        found = queries.order_by_token(conn, token_hash)
        order = _find(conn, found["order_number"], lock=True) if found else None
        # Paid, released or sent a newer link meanwhile.
        if not order or order["status"] != "held" or order["confirm_token_hash"] != token_hash:
            return None
        return _keep_until_paid(conn, order, _period_to_pay_later(conn, order), confirmed=True)


def _keep_until_paid(conn: Conn, order: Row, period: Row, *, confirmed: bool) -> dict:
    tz = city_timezone(conn)
    # The whole of the last day counts, but never past the end of the period.
    due = datetime.combine(city_today(conn) + timedelta(days=period["pay_later_days"]), time(23, 59), tzinfo=tz)
    due = min(due, period["ends_at"])
    queries.await_payment(conn, order["id"], due, client_key="" if confirmed else order["client_key"])
    result = _order_dict(conn, order["order_number"])
    due_day = long_date(due.astimezone(tz))
    _send_payment_reminder(conn, result, order["buyer_email"], period, due_day, confirmed=confirmed)
    return result


def _send_payment_reminder(
    conn: Conn, order: dict, email: str, period: Row, due_day: str, *, confirmed: bool
) -> None:
    """Tell staff to expect a payment, and the buyer when it is due."""
    spots = ", ".join(f"{b['map_name']} #{b['spot_label']}" for b in order["bookings"])
    owed = format_cents(order['total_cents'])
    send_notification_email(
        "calendar_reservation_requested",
        f"Spot reservation awaiting payment: {order['order_number']}",
        f"{spots}\n{owed} is due by {due_day}.",
        link_path="/app#spots",
        conn=conn,
        actor="",
    )
    if email and (confirmed or check_public_confirm_email_rate_limit(email, "spot")):
        payment_url = order["payment_url"] or ""
        send_direct_email(
            [email],
            f"Pay by {due_day} to keep your spot: {order['order_number']}",
            f"{spots}\nPlease pay {owed} by {due_day}, or the spot goes back on sale.\n\n"
            + (
                f"PAY ONLINE NOW\nOpen this link. Check that the amount is {owed} and the reference number is "
                f"{order['order_number']}, then enter your own name and address:\n"
                f"{payment_url}\n\nOr pay another way:\n"
                if payment_url else ""
            )
            + f"{order['other_ways_to_pay']}\n\nReference number: {order['order_number']}",
            link_path=unpaid_order_path(order["order_number"], period["link_name"], period["name"]),
            conn=conn,
            action_label=f"Pay {owed} Online Now" if payment_url else "",
            action_url=payment_url,
        )
