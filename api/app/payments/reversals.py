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


"""Online payments that Stripe reports as disputed or refunded outside DocketHall, and refunds that failed.

They are listed for staff. Nothing is reversed by itself: a dispute may be won, and only staff know whether a bill is
owed again or a permit still stands.
"""
import logging
import re
import urllib.parse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..stand_ins import STRIPE
from ..bounded_types import RequiredText
from ..money import format_cents
from .. import stripe_api
from ..ask_first import ask_first
from ..audit import record_audit
from ..db import pool
from ..rows import Conn
from ..tenancy import get_current_tenant_slug
from .bill_checkout import payable_kind
from .bills import require_billing_staff
from .models import OkOut, PaymentReversalOut
from .refunds import can_see_payment

logger = logging.getLogger(__name__)
router = APIRouter()

_PAYMENT_INTENT_RE = re.compile(r"pi_[A-Za-z0-9_]+")


def is_for_this_city(metadata: dict) -> bool:
    """Whether a checkout session was made by this city. Several cities may share a Stripe account."""
    current = get_current_tenant_slug() or "default"
    return (str(metadata.get("tenant_slug") or "").strip() or "default") == current


def _checkout_session(payment_intent: str, secret_key: str) -> dict | None:
    """The checkout this city started for a payment, or None if the payment was made some other way."""
    query = urllib.parse.urlencode({"payment_intent": payment_intent, "limit": 1})
    found = stripe_api.stripe_request("GET", f"/v1/checkout/sessions?{query}", secret_key).get("data") or []
    if not found:
        return None
    meta = found[0].get("metadata") or {}
    is_ours = payable_kind(str(meta.get("item_type") or "")) is not None and str(meta.get("item_id") or "").isdigit()
    return found[0] if is_ours and is_for_this_city(meta) else None


def _refunds_made_in_stripe(payment_intent: str, secret_key: str) -> list[dict]:
    query = urllib.parse.urlencode({"payment_intent": payment_intent, "limit": 100})
    refunds = stripe_api.stripe_request("GET", f"/v1/refunds?{query}", secret_key).get("data") or []
    key, value = stripe_api.APP_REFUND_METADATA
    return [
        r for r in refunds
        if r.get("status") not in ("failed", "canceled") and (r.get("metadata") or {}).get(key) != value
    ]


def _credited_item(conn: Conn, session: dict) -> tuple[str, int]:
    """What the payment was credited to, which may be a later bill than the one the payer chose."""
    meta = session["metadata"]
    if meta["item_type"] == "bill":
        bill = conn.execute(
            "SELECT bill_id FROM bill_transactions WHERE kind = 'payment' AND payment_ref = %s ORDER BY id LIMIT 1",
            (session["id"],),
        ).fetchone()
        if bill:
            return "bill", bill["bill_id"]
    row = conn.execute(
        "SELECT item_type, item_id FROM stripe_processed_sessions WHERE session_id = %s", (session["id"],)
    ).fetchone()
    return (row["item_type"], row["item_id"]) if row else (meta["item_type"], int(meta["item_id"]))


def _refund_settles_held_payment(conn: Conn, session_id: str, refund: dict) -> bool:
    """Note a refund on a payment that was never credited. Staff were asked to refund it, so it is no news to them."""
    held = conn.execute(
        "SELECT id, status, resolution FROM unapplied_payments WHERE session_id = %s FOR UPDATE", (session_id,)
    ).fetchone()
    if not held or held["resolution"] == "apply_to_bill":
        return False
    note = f"; {format_cents(int(refund['amount']))} refunded in Stripe ({refund['id']})"
    conn.execute(
        "UPDATE unapplied_payments SET reason = reason || %s WHERE id = %s AND status = 'open' AND position(%s IN reason) = 0",
        (note, held["id"], note),
    )
    return True


def _flag(conn: Conn, kind: str, session: dict, stripe_id: str, amount_cents: int, currency: str, reason: str) -> None:
    """List a reversal for staff, once however often Stripe reports it.

    A refund listed earlier that has since failed is listed again as failed.
    """
    item_type, item_id = _credited_item(conn, session)
    payable = payable_kind(item_type)
    item = payable.describe(conn, item_id) if payable else None
    bill = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (item_id,)).fetchone() if item_type == "bill" else None
    added = conn.execute(
        "INSERT INTO payment_reversals "
        "(stripe_id, kind, session_id, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (stripe_id) DO UPDATE "
        "SET kind = EXCLUDED.kind, reason = EXCLUDED.reason, status = 'open', created_at = now() "
        "WHERE EXCLUDED.kind = 'refund_failed' AND payment_reversals.kind <> 'refund_failed' RETURNING id",
        (
            stripe_id, kind, session["id"], item_type, item_id, bill["bill_type"] if bill else "",
            item.reference if item else "", amount_cents, currency, reason,
        ),
    ).fetchone()
    if added:
        what = {"dispute": "disputed with the card company", "refund": "refunded in Stripe", "refund_failed": "refund failed"}[kind]
        record_audit(
            STRIPE, f"payment.{kind}_reported", item_type, str(item_id),
            f"{format_cents(amount_cents)} {what} ({stripe_id})", conn=conn,
        )


# A canceled refund arrives as an update. Older Stripe API versions name it after the charge.
_REFUND_EVENTS = ("refund.failed", "refund.updated", "charge.refund.updated")


def record_reversals(event_type: str, obj: dict, secret_key: str) -> None:
    """Flag the payment that a verified dispute, refund or failed refund event is about, and ignore others.

    The event does not say what was paid for, so Stripe is asked. If it cannot answer, the error makes Stripe send the
    event again later.
    """
    payment_intent = str(obj.get("payment_intent") or "")
    failed = event_type in _REFUND_EVENTS and obj.get("status") in ("failed", "canceled")
    if not (failed or event_type in ("charge.dispute.created", "charge.refunded")) or not _PAYMENT_INTENT_RE.fullmatch(payment_intent):
        return
    session = _checkout_session(payment_intent, secret_key)
    if not session:
        logger.info("Ignored %s: %s was not paid through this site", event_type, payment_intent)
        return
    if event_type == "charge.dispute.created":
        with pool.connection() as conn, conn.transaction():
            _flag(
                conn, "dispute", session, str(obj["id"]), int(obj.get("amount") or 0), str(obj.get("currency") or ""),
                str(obj.get("reason") or "").replace("_", " "),
            )
        return
    if failed:
        # Refunds started here count too: DocketHall recorded those as given back.
        why = str(obj.get("failure_reason") or obj.get("status") or "").replace("_", " ")
        with pool.connection() as conn, conn.transaction():
            _flag(
                conn, "refund_failed", session, str(obj["id"]), int(obj.get("amount") or 0),
                str(obj.get("currency") or ""), why,
            )
        return
    refunds = _refunds_made_in_stripe(payment_intent, secret_key)
    with pool.connection() as conn, conn.transaction():
        for refund in refunds:
            if not _refund_settles_held_payment(conn, session["id"], refund):
                _flag(
                    conn, "refund", session, str(refund["id"]), int(refund.get("amount") or 0),
                    str(refund.get("currency") or ""), str(refund.get("reason") or "").replace("_", " "),
                )


@router.get("/reversals", response_model=list[PaymentReversalOut], response_model_exclude_unset=True)
def list_payment_reversals(user: dict = Depends(require_billing_staff)):
    """Disputes, refunds made in Stripe and failed refunds that staff have not dealt with yet."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, stripe_id, kind, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason, created_at "
            "FROM payment_reversals WHERE status = 'open' ORDER BY id"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "stripe_id": r["stripe_id"],
            "kind": r["kind"],
            "item_type": r["item_type"],
            "item_id": r["item_id"],
            "bill_type": r["bill_type"],
            "reference_number": r["reference_number"],
            "amount": format_cents(r['amount_cents']),
            "currency": r["currency"],
            "reason": r["reason"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
        if can_see_payment(user, r["item_type"], r["bill_type"])
    ]


class ResolveReversalIn(BaseModel):
    note: RequiredText = Field(..., max_length=500)


@router.post("/reversals/{reversal_id}/resolve", response_model=OkOut, response_model_exclude_unset=True)
def resolve_payment_reversal(reversal_id: int, body: ResolveReversalIn, user: dict = Depends(require_billing_staff)):
    """Take a reversal off the list, with a note of what was done. The bill or permit itself is not changed."""
    note = body.note
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT status, item_type, bill_type, stripe_id, amount_cents FROM payment_reversals WHERE id = %s FOR UPDATE", (reversal_id,)
        ).fetchone()
        if not row or not can_see_payment(user, row["item_type"], row["bill_type"]):
            raise HTTPException(status_code=404, detail="Payment not found")
        if row["status"] != "open":
            raise HTTPException(status_code=409, detail="This payment has already been handled")
        ask_first(
            "settle_reversal",
            f"Take the reversed payment of {format_cents(row['amount_cents'])} ({row['stripe_id']}) off this list?",
            because=["The bill or permit is not changed.", "This cannot be undone."],
            button="Take it off the list",
            danger=True,
        )
        conn.execute(
            "UPDATE payment_reversals SET status = 'resolved', resolution_note = %s, resolved_by = %s, resolved_at = now() "
            "WHERE id = %s",
            (note, user["username"], reversal_id),
        )
        record_audit(
            user["username"], "payment.reversal_resolved", "payment_reversals", str(reversal_id),
            f"{row['stripe_id']}: {note}", conn=conn,
        )
    return {"ok": True}
