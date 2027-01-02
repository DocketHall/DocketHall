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

"""What staff do with orders: counter sales, payments that arrive later, releases, cancellations and refunds."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, UTC
import urllib.parse


from ...refusals import Conflict, NotFound, Refusal
from ...values.money import format_cents
from ... import registry, tenancy
from ...payments import stripe_api
from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...registry.file_use import remove_unused_files
from ...values.civic_time import city_timezone
from ...db import pool
from ...values.field_errors import field_error
from ...messages.mail import send_direct_email
from ...registry.offers import PermitSales
from ...db.rows import Conn, Row, require_row
from ...messages.told import who_is_told
from ...storage import SPOT_APPLICATION, get_object_or_404, read_object_limited
from . import queries
from .buying import attachment_bucket, bookings_for_order, clean_answers, create_held_order
from .links import spot_order_page
from .models import CancelIn, PaymentIn, StaffOrderIn
from .orders import KEEP_CONFIRMATION, PERMIT_SOURCE, confirm_order, expire_holds, paid_text
from .periods import get_period
from ...text.words import counted



def _staff_order_dict(conn: Conn, row: Row) -> dict:
    return {
        "id": row["id"], "order_number": row["order_number"], "period_id": row["period_id"], "buyer_name": row["buyer_name"], "buyer_email": row["buyer_email"],
        "buyer_phone": row["buyer_phone"], "buyer_address": row["buyer_address"], "total_cents": row["total_cents"], "status": row["status"],
        "payment_status": row["payment_status"], "payment_method": row["payment_method"], "payment_ref": row["payment_ref"], "price_reason": row["price_reason"],
        "has_attachment": bool(row["attachment_key"]), "attachment_name": row["attachment_name"], "created_at": row["created_at"].isoformat(),
        "pay_by": row["hold_expires_at"].astimezone(city_timezone(conn)).date().isoformat() if row["status"] == "awaiting_payment" else "",
        "bookings": bookings_for_order(conn, row["id"]),
    }


def _load(conn: Conn, order_id: int) -> dict:
    return _staff_order_dict(conn, require_row(queries.order_row(conn, order_id)))


def list_orders(period_id: int, search: str, limit: int, offset: int) -> list[dict]:
    with pool.connection() as conn:
        expire_holds(conn)
        return [_staff_order_dict(conn, r) for r in queries.search_orders(conn, period_id, search.strip().lower(), limit, offset)]


def _check_payment(body: PaymentIn | StaffOrderIn) -> str:
    """The payment reference. A check needs its number."""
    reference = body.payment_ref.strip()
    free = isinstance(body, StaffOrderIn) and body.reduced_price_cents == 0
    if body.payment_method == "check" and not reference and not free:
        raise field_error("Enter the check number", "payment_ref")
    return reference


def _load_and_confirm(conn: Conn, order_id: int) -> dict:
    """An order that staff took payment for, once its buyer is emailed the proof."""
    order = _load(conn, order_id)
    if order["buyer_email"]:
        send_direct_email(
            [order["buyer_email"]],
            f"Payment received: {order['order_number']}",
            "Your reservation is confirmed: "
            + ", ".join(f"{b['map_name']} #{b['spot_label']}" for b in order["bookings"])
            + f"\n{paid_text(conn, order_id)}\n\n{KEEP_CONFIRMATION}",
            link_path=spot_order_page(conn, order_id),
            conn=conn,
        )
    return order


def create_order(body: StaffOrderIn, username: str) -> dict:
    """Record a paper application. The spots are taken only with both application and payment."""
    if not body.application_received:
        raise field_error("Confirm that the signed application has been received", "application_received")
    reference = _check_payment(body)
    reason = body.price_reason.strip()
    if body.reduced_price_cents is not None and not reason:
        raise field_error("Write why the price is reduced", "price_reason")
    if reason and body.reduced_price_cents is None:
        raise field_error("Enter the reduced price", "reduced_price_cents")
    with pool.connection() as conn, conn.transaction():
        period = get_period(conn, body.period_id)
        order_id, _ = create_held_order(
            conn, body, period, hold_until=datetime.now(UTC) + timedelta(minutes=5), created_by=username,
            reduced_to=body.reduced_price_cents, price_reason=reason,
        )
        for booking in bookings_for_order(conn, order_id):
            given = body.answers.get(booking["spot_id"], {})
            queries.save_answers(conn, booking["id"], clean_answers(period["fields"] or [], given, asked_for=booking["spot_id"], spot_label=booking["spot_label"]))
        queries.save_details(conn, order_id, address=body.address.strip(), waiver_text=period["waiver_text"], accepted=True)
        if not confirm_order(conn, order_id, method=body.payment_method, reference=reference, actor=username):
            raise Conflict("Those spots are no longer available")
        order = _load_and_confirm(conn, order_id)
        record_audit(username, "spot_order.counter_sale", "spot_orders", order_id, order["order_number"] + (
            f": reduced to {format_cents(body.reduced_price_cents)} a spot, {reason}" if body.reduced_price_cents is not None else ""
        ), conn=conn)
        return order


def record_payment(order_id: int, body: PaymentIn, username: str) -> dict:
    """The check or cash promised online has arrived: the spots are now taken and permits issue."""
    reference = _check_payment(body)
    with pool.connection() as conn, conn.transaction():
        row = queries.order_row(conn, order_id, lock=True)
        if not row:
            raise NotFound("Order not found")
        # A late payment is accepted while nobody else has taken the spot.
        if row["status"] not in ("awaiting_payment", "expired") or not confirm_order(
            conn, order_id, method=body.payment_method, reference=reference, actor=username
        ):
            raise Conflict("This reservation can no longer be paid")
        order = _load_and_confirm(conn, order_id)
        record_audit(username, "spot_order.payment_recorded", "spot_orders", order_id, order["order_number"], conn=conn)
        return order


def _ask_before_release(title: str, told: str) -> None:
    """A released reservation is over: somebody else may take the spots at once."""
    ask_first(
        "release_spots", title, because=[told, "This cannot be undone."], button="Put back on sale", danger=True,
    )


def _tell_released(conn: Conn, order: Row) -> None:
    """The buyer was asked to pay by a day, and could still bring the money."""
    if order["buyer_email"]:
        send_direct_email(
            [order["buyer_email"]],
            f"Reservation cancelled: {order['order_number']}",
            f"City staff cancelled your reservation {order['order_number']}, which was not paid, and put its spots back on sale. "
            "You owe nothing for it. Contact City Hall with any questions.",
            conn=conn,
        )


def release(order_id: int, username: str) -> None:
    """Put the spots of an unpaid reservation back on sale."""
    with pool.connection() as conn, conn.transaction():
        row = queries.order_row(conn, order_id, lock=True)
        if not row or row["status"] != "awaiting_payment":
            raise Conflict("Only a reservation awaiting payment can be released")
        _ask_before_release(f"Put the spots of {row['buyer_name']} back on sale?", who_is_told(conn, [row["buyer_email"]]))
        _tell_released(conn, row)
        queries.cancel_orders(conn, [order_id])
        files = queries.forget_attachments(conn, order_ids=[order_id])
        record_audit(username, "spot_order.released", "spot_orders", order_id, row["order_number"], conn=conn)
    remove_unused_files(files)


def release_all_unpaid(period_id: int, username: str) -> int:
    """Put every spot of a period that awaits payment back on sale. Returns how many orders those were.

    Checkouts still in progress are left alone: they end by themselves within minutes, and one may be paying by card.
    """
    with pool.connection() as conn, conn.transaction():
        name = get_period(conn, period_id)["name"]
        orders = queries.lock_orders_awaiting_payment(conn, period_id)
        if orders:
            _ask_before_release(
                f"Release {counted(len(orders), 'reservation')} awaiting payment for {name}?",
                "Every spot goes back on sale. " + who_is_told(conn, [r["buyer_email"] for r in orders]),
            )
        for order in orders:
            _tell_released(conn, order)
            record_audit(username, "spot_order.released", "spot_orders", order["id"], order["order_number"], conn=conn)
        order_ids = [r["id"] for r in orders]
        queries.cancel_orders(conn, order_ids)
        files = queries.forget_attachments(conn, order_ids=order_ids)
    remove_unused_files(files)
    return len(orders)


def read_attachment(order_id: int) -> tuple[str, bytes]:
    """The name and content of the file sent with an order."""
    with pool.connection() as conn:
        row = queries.order_row(conn, order_id)
    if not row or not row["attachment_key"]:
        raise NotFound("No attachment")
    obj = get_object_or_404(attachment_bucket(), row["attachment_key"])
    try:
        return row["attachment_name"] or "attachment", read_object_limited(obj, SPOT_APPLICATION.max_bytes)
    finally:
        obj.close()


def tag_booking(booking_id: int, tag_number: str, username: str) -> None:
    with pool.connection() as conn:
        if not queries.tag_booking(conn, booking_id, tag_number):
            raise NotFound("Booking not found")
        record_audit(username, "spot_booking.tagged", "spot_bookings", booking_id, tag_number, conn=conn)


# ------------------------------------------------------------------ cancelling


@dataclass(frozen=True)
class Refund:
    cents: int = 0
    reference: str = ""


def _stripe_refund(session_id: str, booking_id: int, amount_cents: int) -> str:
    stripe = stripe_api.get_active_stripe_secrets()
    if not stripe:
        raise Refusal("Stripe is not enabled, so the card cannot be refunded")
    session = stripe_api.stripe_request("GET", f"/v1/checkout/sessions/{urllib.parse.quote(session_id, safe='')}", stripe[0])
    intent = session.get("payment_intent")
    if not intent:
        raise Conflict("No card payment was found to refund")
    refund = stripe_api.stripe_request(
        "POST", "/v1/refunds", stripe[0],
        form_data={
            "payment_intent": intent, "amount": str(amount_cents),
            f"metadata[{stripe_api.APP_REFUND_METADATA[0]}]": stripe_api.APP_REFUND_METADATA[1],
        },
        # A retry after a lost response must not refund twice.
        idempotency_key=f"spot-refund-{tenancy.get_current_tenant_slug()}-{booking_id}",
    )
    # Stripe can accept the request and still not send the money. A later failure arrives by webhook (payments/reversals.py).
    if refund.get("status") in ("failed", "canceled"):
        raise Conflict(
            "Stripe could not refund the card, so nothing was changed. "
                "To free the spot, choose Cancel only, and repay the buyer another way.",
        )
    return str(refund.get("id") or "")


def _require_refundable(booking: Row, body: CancelIn) -> None:
    if not body.refund:
        return
    if booking["payment_status"] not in ("paid", "partial_refund"):
        raise Conflict("There is no payment to refund")
    if not booking["price_cents"]:
        raise Conflict("Nothing was paid for this spot, so choose Cancel only")
    if booking["payment_method"] != "stripe" and not body.refund_ref.strip():
        raise field_error("Enter the refund check number or receipt", "refund_ref")


def _ask_before_cancelling(conn: Conn, booking: Row, booking_id: int, body: CancelIn) -> None:
    order = _load(conn, booking["order_id"])
    spot = next(b for b in order["bookings"] if b["id"] == booking_id)
    price = format_cents(booking["price_cents"])
    if not body.refund:
        money = "No money is returned."
    elif booking["payment_method"] == "stripe":
        money = f"{price} goes back to the card."
    else:
        money = f"A refund of {price} is recorded. Return the money yourself."
    ask_first(
        "cancel_spot",
        f"Cancel {spot['map_name']} {spot['spot_label']} for {order['buyer_name']}?",
        because=[money, who_is_told(conn, [order["buyer_email"]]), "This cannot be undone."],
        button="Cancel and refund" if body.refund else "Cancel without a refund",
        danger=True,
    )


def _refund(booking: Row, booking_id: int, body: CancelIn) -> Refund:
    """Give back the price of one spot, by card or as staff recorded it."""
    if not body.refund:
        return Refund()
    if booking["payment_method"] == "stripe":
        return Refund(booking["price_cents"], _stripe_refund(booking["payment_ref"], booking_id, booking["price_cents"]))
    return Refund(booking["price_cents"], body.refund_ref.strip())


def cancel_booking(booking_id: int, body: CancelIn, username: str) -> dict:
    """Free the spot, revoke its permit and, if asked, refund that spot's price. Returns the order."""
    with pool.connection() as conn, conn.transaction():
        booking = queries.booking_with_payment(conn, booking_id)
        if not booking:
            raise NotFound("Booking not found")
        if booking["status"] != "confirmed":
            raise Conflict("Only a confirmed reservation can be cancelled")
        _require_refundable(booking, body)
        _ask_before_cancelling(conn, booking, booking_id, body)
        refund = _refund(booking, booking_id, body)
        queries.cancel_booking(conn, booking_id, refund.cents)
        permits = registry.find_offer(PermitSales, even_if_off=True)
        if permits:
            permits.revoke(
                conn, booking["permit_id"], actor=username, refund_cents=refund.cents, method=booking["payment_method"],
                reference=refund.reference, source=PERMIT_SOURCE,
            )
        order_id = booking["order_id"]
        totals = queries.order_totals(conn, order_id)
        payment_status = booking["payment_status"]
        if totals["refunded"]:
            payment_status = "refunded" if totals["refunded"] >= totals["total_cents"] else "partial_refund"
        queries.set_order_state(
            conn, order_id, status="confirmed" if totals["still_booked"] else "cancelled", payment_status=payment_status
        )
        order = _load(conn, order_id)
        _tell_cancelled(conn, order, booking_id, refund, booking["payment_method"])
        refunded = f": refunded {format_cents(refund.cents)}" if refund.cents else ""
        record_audit(username, "spot_booking.cancelled", "spot_bookings", booking_id, f"{order['order_number']}{refunded}", conn=conn)
        return order


def _tell_cancelled(conn: Conn, order: dict, booking_id: int, refund: Refund, method: str) -> None:
    """Email the buyer what staff cancelled, and what became of their money and permit."""
    if not order["buyer_email"]:  # harmless: the mailer drops an empty address anyway
        return
    spot = next(b for b in order["bookings"] if b["id"] == booking_id)
    lines = [f"City staff cancelled your reservation of {spot['map_name']} #{spot['spot_label']} ({order['order_number']})."]
    if refund.cents:
        amount = format_cents(refund.cents)
        lines.append(
            f"{amount} was refunded to your card." if method == "stripe"
            else f"A refund of {amount} was recorded, reference {refund.reference}."
        )
    else:
        lines.append("No refund was made. Contact City Hall with any questions.")
    if spot["permit_id"]:
        lines.append("The permit that came with this spot is revoked.")
    send_direct_email(
        [order["buyer_email"]],
        f"Reservation cancelled: {order['order_number']}",
        "\n\n".join(lines),
        link_path=spot_order_page(conn, order["id"]),
        conn=conn,
    )
