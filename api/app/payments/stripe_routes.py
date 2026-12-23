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

"""Configurable Native Online Payments via Stripe Checkout REST API."""
import hashlib
import hmac
import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Literal, NamedTuple

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..rows import Conn, Row
from ..audit import record_audit
from ..auth.sessions import current_user, require_admin, require_admin_recent_reauth
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..crypto import decrypt_secret, encrypt_secret
from ..db import pool
from ..reserve_links import registration_page, reservation_page, spot_order_page
from ..registry import is_module_enabled, is_public_card_enabled, is_feature_enabled
from ..mail import get_app_base_url
from ..tenancy import get_current_tenant_slug, is_multi_tenant, resolve_active_tenant_by_slug, tenant_context


from ..money import parse_fee_cents
from . import schema as payments_schema
from .schema import get_external_payment_url, load_stripe_row
from ..city_calendar.spots import confirm_order, send_confirmation
from ..utility_balances import lock_utility_accounts, sync_utility_account_balance
from .. import mail, webhooks
from .bills import bill_ledger_route
from .models import CheckoutOut, PaymentConfigOut, StripeSettingsOut, VerifySessionOut, WebhookOut
from ..permits.fees import compute_permit_ledger_cents


logger = logging.getLogger(__name__)
router = APIRouter()

class StripeConfigIn(BaseModel):
    secret_key: str | None = Field(default=None, max_length=256)
    publishable_key: str | None = Field(default=None, max_length=256)
    webhook_secret: str | None = Field(default=None, max_length=256)
    currency: str | None = Field(default=None, max_length=16)
    external_payment_url: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None
    validate_key: bool = True


class CheckoutIn(BaseModel):
    item_type: Literal["permit", "reservation", "bill", "program_registration", "spot_order"]
    item_id: int
    reference_number: str = Field(default="", max_length=64)


class VerifySessionIn(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=256)


@router.get("/admin/stripe", response_model=StripeSettingsOut, response_model_exclude_unset=True)
def get_stripe_config(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        return load_stripe_row(conn)


@router.put("/admin/stripe", response_model=StripeSettingsOut, response_model_exclude_unset=True)
def update_stripe_config(body: StripeConfigIn, admin: dict = Depends(require_admin_recent_reauth)):  # noqa: C901, PLR0912, PLR0915
    require_not_demo_mode("Modifying Stripe configuration")
    with pool.connection() as conn:
        existing = conn.execute(
            "SELECT enabled, api_key, project_id, config, validated_at, last_status "
            "FROM core_integrations WHERE provider = 'stripe'"
        ).fetchone()
    cur_enabled = bool(existing["enabled"]) if existing else False
    cur_sk = decrypt_secret((existing["api_key"] or "") if existing else "")
    cur_pk = (existing["project_id"] or "") if existing else ""
    cur_cfg = dict(existing["config"]) if existing and isinstance(existing["config"], dict) else {}
    cur_val_at = existing["validated_at"] if existing else None
    cur_status = (existing["last_status"] or "") if existing else ""

    new_sk = cur_sk if body.secret_key is None else body.secret_key.strip()
    new_pk = cur_pk if body.publishable_key is None else body.publishable_key.strip()
    new_wh = decrypt_secret(cur_cfg.get("webhook_secret", "")) if body.webhook_secret is None else body.webhook_secret.strip()
    new_cur = (cur_cfg.get("currency") or "usd") if body.currency is None else (body.currency.strip().lower() or "usd")
    new_enabled = cur_enabled if body.enabled is None else bool(body.enabled)

    if new_enabled and not new_sk:
        raise HTTPException(status_code=400, detail="Stripe Secret Key is required to enable online payments")
    # An unrelated edit may still be saved on a site that was enabled before this rule.
    if new_enabled and not new_wh and (body.enabled or body.webhook_secret is not None or not cur_enabled):
        raise HTTPException(
            status_code=400,
            detail=(
                "Webhook Signing Secret is required to enable online payments. Without it, a payment is not recorded "
                "when the payer closes the page. Create a webhook for this site in the Stripe Dashboard and paste its "
                "signing secret (whsec_...)."
            ),
        )

    validated_now = False
    new_status = cur_status
    if body.secret_key is not None:
        if not new_sk:
            new_enabled = False
            cur_val_at = None
            new_status = ""
        elif body.validate_key:
            acct = payments_schema.stripe_request("GET", "/v1/account", new_sk)
            validated_now = True
            mode = "Live" if new_sk.startswith("sk_live_") else "Test"
            acct_name = (acct.get("settings") or {}).get("dashboard", {}).get("display_name") or acct.get("id") or "Stripe"
            new_status = f"Validated ({mode} mode: {acct_name})"
        else:
            cur_val_at = None
            new_status = "Saved without validation"

    if body.external_payment_url is None:
        new_ext_url = cur_cfg.get("external_payment_url") or ""
    else:
        raw_ext = body.external_payment_url
        if any(ord(c) < 32 or c == "\x7f" for c in raw_ext) or "\\" in raw_ext or "%5c" in raw_ext.lower():
            raise HTTPException(status_code=400, detail="External payment URL contains invalid characters")
        new_ext_url = raw_ext.strip()
        if new_ext_url:
            parsed_ext = urllib.parse.urlsplit(new_ext_url)
            if parsed_ext.scheme.lower() not in ("http", "https") or not parsed_ext.netloc:
                raise HTTPException(status_code=400, detail="External payment URL must start with http:// or https://")
    new_cfg = {"webhook_secret": encrypt_secret(new_wh), "currency": new_cur, "external_payment_url": new_ext_url}
    enc_sk = encrypt_secret(new_sk)
    with pool.connection() as conn:
        if validated_now:
            conn.execute(
                "INSERT INTO core_integrations (provider, enabled, api_key, project_id, config, validated_at, last_status, updated_by, updated_at) "
                "VALUES ('stripe', %s, %s, %s, %s, now(), %s, %s, now()) "
                "ON CONFLICT (provider) DO UPDATE SET "
                "enabled = EXCLUDED.enabled, api_key = EXCLUDED.api_key, project_id = EXCLUDED.project_id, "
                "config = EXCLUDED.config, validated_at = now(), last_status = EXCLUDED.last_status, "
                "updated_by = EXCLUDED.updated_by, updated_at = now()",
                (new_enabled, enc_sk, new_pk, Jsonb(new_cfg), new_status, admin["username"]),
            )
        else:
            conn.execute(
                "INSERT INTO core_integrations (provider, enabled, api_key, project_id, config, validated_at, last_status, updated_by, updated_at) "
                "VALUES ('stripe', %s, %s, %s, %s, %s, %s, %s, now()) "
                "ON CONFLICT (provider) DO UPDATE SET "
                "enabled = EXCLUDED.enabled, api_key = EXCLUDED.api_key, project_id = EXCLUDED.project_id, "
                "config = EXCLUDED.config, validated_at = EXCLUDED.validated_at, last_status = EXCLUDED.last_status, "
                "updated_by = EXCLUDED.updated_by, updated_at = now()",
                (new_enabled, enc_sk, new_pk, Jsonb(new_cfg), cur_val_at, new_status, admin["username"]),
            )
        record_audit(admin["username"], "integrations.stripe_update", "integration", "stripe", f"Updated Stripe configuration (enabled={new_enabled})", conn=conn)
        return load_stripe_row(conn)


@router.get("/config", response_model=PaymentConfigOut, response_model_exclude_unset=True)
def get_public_payment_config():
    secrets = payments_schema.get_active_stripe_secrets()
    with pool.connection() as conn:
        ext_url = get_external_payment_url(conn)
    if not secrets:
        return {"enabled": False, "currency": "usd", "external_payment_url": ext_url}
    return {"enabled": True, "currency": secrets[2], "external_payment_url": ext_url}


def _compute_permit_balance_cents(conn: Conn, permit_id: int, fallback_fee_amount: str) -> int:
    """Compute remaining payable balance in cents from permit_fee_entries (or fallback fee_amount)."""
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()

    summary = compute_permit_ledger_cents(rows)
    if summary["fees_assessed_cents"] > 0:
        return summary["balance_due_cents"]
    return parse_fee_cents(fallback_fee_amount)


def _load_payable_item(conn: Conn, item_type: str, item_id: int) -> tuple[str, str, str, str, int]:
    """Load (label, status, description, redirect_hash, expected_cents) for a payable item."""
    if item_type == "permit":
        row = conn.execute(
            "SELECT permit_number, payment_status, fee_amount FROM permits WHERE id = %s",
            (item_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit not found")
        return row["permit_number"], row["payment_status"], f"Permit {row['permit_number']}", "#my-permits", _compute_permit_balance_cents(conn, item_id, row["fee_amount"])
    if item_type == "bill":
        row = conn.execute(
            "SELECT reference_number, payment_status, amount_due_cents, amount_paid_cents, description FROM municipal_bills WHERE id = %s",
            (item_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Bill not found")
        rem = max(0, (row["amount_due_cents"] or 0) - (row["amount_paid_cents"] or 0))
        return row["reference_number"], row["payment_status"], row["description"] or row["reference_number"], "#pay", rem
    if item_type == "program_registration":
        row = conn.execute(
            "SELECT r.registration_number, r.payment_status, r.fee_amount, p.title "
            "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
            "WHERE r.id = %s",
            (item_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Program registration not found")
        return row["registration_number"], row["payment_status"], row["title"] or row["registration_number"], "#calendar", parse_fee_cents(row["fee_amount"])
    if item_type == "spot_order":
        row = conn.execute(
            "SELECT order_number, payment_status, total_cents, status FROM spot_orders WHERE id = %s", (item_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Reservation not found")
        state = row["status"] if row["status"] == "cancelled" else row["payment_status"]
        return row["order_number"], state, f"Spot reservation {row['order_number']}", "#calendar", row["total_cents"]
    row = conn.execute(
        "SELECT reservation_number, payment_status, fee_amount, facility_name FROM facility_reservations WHERE id = %s",
        (item_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Reservation not found")
    return row["reservation_number"], row["payment_status"], row["facility_name"] or row["reservation_number"], "#calendar", parse_fee_cents(row["fee_amount"])


_TERMINAL_PERMIT_STATUSES = frozenset({"denied", "withdrawn", "expired", "cancelled", "revoked", "closed"})
_BILL_TYPE_MODULES = {"utility": "utilities", "citation": "citations", "license": "licensing"}


def _claim_stripe_session(conn: Conn, session_id: str, item_type: str, item_id: int) -> None:
    """Atomically claim a Stripe checkout session_id to prevent replay against re-opened fees."""
    claimed = conn.execute(
        "INSERT INTO stripe_processed_sessions (session_id, item_type, item_id) "
        "VALUES (%s, %s, %s) ON CONFLICT (session_id) DO NOTHING RETURNING session_id",
        (session_id, item_type, item_id),
    ).fetchone()
    if not claimed:
        raise HTTPException(status_code=409, detail="Checkout session has already been redeemed")


def _record_full_permit_payment(
    conn: Conn, item_id: int, session_id: str, bal_cents: int, recorded_cents: int, has_fee_entries: bool
) -> bool:
    """Mark the permit paid and add the ledger entries. False if it stopped being payable."""
    row = conn.execute(
        "UPDATE permits SET payment_status = 'paid', updated_at = now() "
        "WHERE id = %s AND payment_status = 'unpaid' "
        "AND status NOT IN ('draft', 'denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed') "
        "RETURNING permit_number",
        (item_id,),
    ).fetchone()
    if not row:
        return False
    if not has_fee_entries and bal_cents > 0:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, recorded_by, status, paid_at) "
            "VALUES (%s, 'fee', 'Assessed permit fee', %s, 'system', 'paid', now())",
            (item_id, bal_cents),
        )
    if recorded_cents > 0:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
            "VALUES (%s, 'payment', 'Online payment via Stripe', %s, 'stripe', %s, 'stripe', 'paid', now())",
            (item_id, recorded_cents, session_id),
        )
    conn.execute(
        "UPDATE permit_fee_entries SET status = 'paid', paid_at = COALESCE(paid_at, now()) "
        "WHERE permit_id = %s AND entry_type = 'fee' AND status = 'unpaid'",
        (item_id,),
    )
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Payment Received', 'stripe', %s)",
        (item_id, f"Paid online via Stripe ({session_id})"),
    )
    # Imported here: at the top it loops through a package __init__.
    from ..permits.status_changes import maybe_auto_issue_permit
    maybe_auto_issue_permit(conn, item_id, "stripe")
    return True


def _record_partial_permit_payment(
    conn: Conn, item_id: int, session_id: str, bal_cents: int, recorded_cents: int, has_fee_entries: bool
) -> bool:
    """Add a payment that leaves a balance owing. False if the permit stopped being payable."""
    row = conn.execute(
        "UPDATE permits SET updated_at = now() "
        "WHERE id = %s AND payment_status = 'unpaid' "
        "AND status NOT IN ('draft', 'denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed') "
        "RETURNING permit_number",
        (item_id,),
    ).fetchone()
    if not row:
        return False
    if not has_fee_entries and bal_cents > 0:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, recorded_by, status) "
            "VALUES (%s, 'fee', 'Assessed permit fee', %s, 'system', 'unpaid')",
            (item_id, bal_cents),
        )
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
        "VALUES (%s, 'payment', 'Online payment via Stripe', %s, 'stripe', %s, 'stripe', 'paid', now())",
        (item_id, recorded_cents, session_id),
    )
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Partial Payment Received', 'stripe', %s)",
        (item_id, f"Partial payment (${recorded_cents / 100:.2f}) received online via Stripe ({session_id})"),
    )
    return True


def _mark_permit_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> bool:
    """Credit a permit's fees, in full or in part."""
    prev = conn.execute(
        "SELECT fee_amount FROM permits "
        "WHERE id = %s AND payment_status = 'unpaid' "
        "AND status NOT IN ('draft', 'denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed') "
        "FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return False
    bal_cents = _compute_permit_balance_cents(conn, item_id, prev[0])
    if paid_amount_cents is not None and paid_amount_cents <= 0:
        raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
    recorded_cents = paid_amount_cents if paid_amount_cents is not None else bal_cents
    fully_paid = recorded_cents >= bal_cents
    _claim_stripe_session(conn, session_id, "permit", item_id)
    has_fee_entries = bool(
        conn.execute(
            "SELECT 1 FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'fee' LIMIT 1",
            (item_id,),
        ).fetchone()
    )
    record = _record_full_permit_payment if fully_paid else _record_partial_permit_payment
    return record(conn, item_id, session_id, bal_cents, recorded_cents, has_fee_entries)


def _mark_reservation_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> bool:
    """Credit a facility reservation fee, which must be paid in full."""
    prev = conn.execute(
        "SELECT fee_amount FROM facility_reservations "
        "WHERE id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined') "
        "FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return False
    bal_cents = parse_fee_cents(prev[0])
    if paid_amount_cents is not None and paid_amount_cents < bal_cents:
        raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
    _claim_stripe_session(conn, session_id, "reservation", item_id)
    row = conn.execute(
        "UPDATE facility_reservations SET payment_status = 'paid', updated_at = now() "
        "WHERE id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined') "
        "RETURNING reservation_number",
        (item_id,),
    ).fetchone()
    return bool(row)


def _mark_spot_order_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> bool:
    """Credit a spot order and confirm its spots."""
    prev = conn.execute(
        "SELECT total_cents FROM spot_orders WHERE id = %s AND payment_status = 'unpaid' "
        "AND status IN ('held', 'awaiting_payment', 'expired') FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return False
    if paid_amount_cents is not None and paid_amount_cents < prev[0]:
        raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
    _claim_stripe_session(conn, session_id, "spot_order", item_id)

    if confirm_order(conn, item_id, method="stripe", reference=session_id, actor="stripe"):
        return True
    # Raised so the session claim is rolled back and the money is held for staff.
    raise HTTPException(status_code=400, detail="The held spots were taken before payment arrived")


def _mark_program_registration_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> bool:
    """Credit a program registration fee, which must be paid in full."""
    prev = conn.execute(
        "SELECT fee_amount FROM program_registrations "
        "WHERE id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined') "
        "FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return False
    bal_cents = parse_fee_cents(prev[0])
    if paid_amount_cents is not None and paid_amount_cents < bal_cents:
        raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
    _claim_stripe_session(conn, session_id, "program_registration", item_id)
    row = conn.execute(
        "UPDATE program_registrations SET payment_status = 'paid', updated_at = now() "
        "WHERE id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined') "
        "RETURNING registration_number",
        (item_id,),
    ).fetchone()
    return bool(row)


def _mark_bill_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> bool:
    """Credit a bill, fully or partly, and bring a utility account up to date."""
    lock_utility_accounts(conn, bill_id=item_id)
    prev = conn.execute(
        "SELECT amount_due_cents, amount_paid_cents FROM municipal_bills "
        "WHERE id = %s AND payment_status NOT IN ('paid', 'waived', 'refunded', 'rolled_over', 'certified_to_tax') "
        "FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return False
    due_cents = prev["amount_due_cents"] or 0
    prev_paid_cents = prev["amount_paid_cents"] or 0
    pay_cents = max(0, due_cents - prev_paid_cents)
    if paid_amount_cents is not None and paid_amount_cents <= 0:
        raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
    recorded_cents = paid_amount_cents if paid_amount_cents is not None else pay_cents
    new_paid_cents = prev_paid_cents + recorded_cents
    next_status = "paid" if (due_cents <= 0 or new_paid_cents >= due_cents) else "partial"
    _claim_stripe_session(conn, session_id, "bill", item_id)
    row = conn.execute(
        "UPDATE municipal_bills SET payment_status = %s, amount_paid_cents = %s, "
        "paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) ELSE paid_at END, "
        "payment_method = 'stripe', payment_ref = %s, updated_at = now() "
        "WHERE id = %s AND payment_status NOT IN ('paid', 'waived', 'refunded', 'rolled_over', 'certified_to_tax') "
        "RETURNING reference_number, bill_type, account_number",
        (next_status, new_paid_cents, next_status, session_id, item_id),
    ).fetchone()
    if row:
        if recorded_cents > 0:
            conn.execute(
                "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, recorded_by) "
                "VALUES (%s, 'payment', %s, 'stripe', %s, 'stripe')",
                (item_id, recorded_cents, session_id),
            )
        if row["bill_type"] == "utility" and row["account_number"]:
            sync_utility_account_balance(conn, row["account_number"])
    return bool(row)


_PAYMENT_RECORDERS = {
    "permit": _mark_permit_paid,
    "reservation": _mark_reservation_paid,
    "spot_order": _mark_spot_order_paid,
    "program_registration": _mark_program_registration_paid,
    "bill": _mark_bill_paid,
}


def _mark_item_paid(conn: Conn, item_type: str, item_id: int, session_id: str, *, paid_amount_cents: int | None = None) -> bool:
    """Credit a captured payment to its item. False when the item can no longer take it."""
    record = _PAYMENT_RECORDERS.get(item_type)
    return record(conn, item_id, session_id, paid_amount_cents) if record else False


def _current_statement_for_rolled_over_bill(conn: Conn, bill_id: int) -> int | None:
    """The open statement that now carries the balance of a rolled-over utility bill."""
    row = conn.execute(
        "SELECT n.id FROM municipal_bills o JOIN municipal_bills n "
        "ON n.bill_type = 'utility' AND UPPER(n.account_number) = UPPER(o.account_number) AND n.id > o.id "
        "WHERE o.id = %s AND o.bill_type = 'utility' AND o.payment_status = 'rolled_over' AND o.account_number <> '' "
        "AND n.payment_status IN ('unpaid', 'partial') ORDER BY n.id DESC LIMIT 1",
        (bill_id,),
    ).fetchone()
    return row[0] if row else None


def _hold_unapplied_payment(
    conn: Conn, item_type: str, item_id: int, session_id: str, amount_cents: int, currency: str, reason: str
) -> tuple[str, str, str]:
    """Keep a captured payment that could not be credited. Returns (reference, reason, bill type)."""
    try:
        reference, status, _, _, _ = _load_payable_item(conn, item_type, item_id)
    except HTTPException:
        reference, status = "", "no longer on file"
    if not reason and item_type == "permit":
        draft = conn.execute("SELECT 1 FROM permits WHERE id = %s AND status = 'draft'", (item_id,)).fetchone()
        if draft:
            reason = "permit application has not been submitted"
    reason = reason or f"{item_type.replace('_', ' ')} is {status}"
    bill_type = ""
    if item_type == "bill":
        row = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (item_id,)).fetchone()
        bill_type = row[0] if row else ""
    _claim_stripe_session(conn, session_id, item_type, item_id)
    conn.execute(
        "INSERT INTO unapplied_payments "
        "(session_id, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (session_id, item_type, item_id, bill_type, reference, amount_cents, currency, reason),
    )
    record_audit(
        "stripe", "payment.unapplied", item_type, str(item_id),
        f"${amount_cents / 100:.2f} {currency} received via {session_id} but not credited: {reason}", conn=conn,
    )
    return reference, reason, bill_type


def _settle_captured_payment(  # noqa: C901, PLR0912
    item_type: str,
    item_id: int,
    session_id: str,
    amount_cents: int,
    currency: str | None,
    expected_currency: str,
    *,
    source: str,
) -> str:
    """Record money Stripe has captured, exactly once per session.

    Returns "applied", "duplicate" (this session was recorded before) or "unapplied" (kept for staff).
    The payer has already been charged, so a payment that cannot be credited is never just rejected.
    """
    currency = (currency or "").strip().lower()
    expected_currency = (expected_currency or "").strip().lower()
    held: tuple[str, str, str] | None = None
    applied_id = item_id
    try:
        with pool.connection() as conn, conn.transaction():
            changed = False
            reason = ""
            if currency and expected_currency and currency != expected_currency:
                reason = f"paid in {currency.upper()}, but this site uses {expected_currency.upper()}"
            else:
                try:
                    with conn.transaction():
                        changed = _mark_item_paid(conn, item_type, item_id, session_id, paid_amount_cents=amount_cents)
                        if not changed and item_type == "bill":
                            current_id = _current_statement_for_rolled_over_bill(conn, item_id)
                            if current_id and _mark_item_paid(
                                conn, "bill", current_id, session_id, paid_amount_cents=amount_cents
                            ):
                                changed = True
                                applied_id = current_id
                except HTTPException as exc:
                    if exc.status_code == 409:
                        raise
                    reason = (
                        str(exc.detail).lower() if item_type == "spot_order"
                        else "amount paid is less than the current fee"
                    )
            if not changed:
                held = _hold_unapplied_payment(conn, item_type, item_id, session_id, amount_cents, currency, reason)
            if held:
                reference, reason, bill_type = held
                mail.send_notification_email(
                    "payment_unapplied",
                    f"[DocketHall] Online payment needs attention: {reference or item_type}",
                    f"A payment of ${amount_cents / 100:.2f} was received but could not be credited ({reason}).\n"
                    f"Payment session: {session_id}\nApply it to a bill or refund it in Stripe.",
                    link_path=f"/app/{bill_ledger_route(bill_type)}",
                    conn=conn,
                )
            if changed:
                if item_type == "spot_order":
                    send_confirmation(applied_id, conn=conn)

                webhooks.dispatch_webhook_event(
                    "payment.succeeded",
                    {"id": applied_id, "bill_type": item_type, "reference_number": session_id, "status": "paid"},
                    conn=conn,
                )
    except HTTPException as exc:
        if exc.status_code == 409:
            return "duplicate"
        raise
    if held:
        reference, reason, bill_type = held
        logger.error("Stripe payment %s for %s #%s could not be credited: %s", session_id, item_type, item_id, reason)
        return "unapplied"
    detail = f"{item_type} #{applied_id} {source}"
    if applied_id != item_id:
        detail += f" (paid on rolled-over bill #{item_id})"
    record_audit("stripe", f"payment.{item_type}_paid", item_type, str(applied_id), detail)
    return "applied"


def _is_verified_owner(user: dict | None, record_email: str | None) -> bool:
    if not user or not user.get("email_verified"):
        return False
    u_email = (user.get("email") or "").strip().lower()
    r_email = (record_email or "").strip().lower()
    return bool(u_email and r_email and hmac.compare_digest(u_email, r_email))


class _Charge(NamedTuple):
    """What one checkout session asks Stripe to collect, and where it sends the payer afterwards."""

    cents: int
    desc: str
    success_url: str
    cancel_url: str
    extra_form: dict[str, str] | None = None


def _spot_order_charge(conn: Conn, body: CheckoutIn, _user: dict | None, base: str) -> _Charge:
    """A held spot order. Extends the hold past the life of the Stripe session."""
    if not is_feature_enabled("reservations", "spot_reservations"):
        raise HTTPException(status_code=404, detail="Spot reservations are disabled")
    # The order number is the credential, so it must match along with the id.
    row = conn.execute(
        "SELECT order_number, total_cents, details_completed_at FROM spot_orders "
        "WHERE id = %s AND status = 'held' AND payment_status = 'unpaid' AND hold_expires_at >= now() "
        # Starting checkout again extends the hold, so it cannot go on forever.
        "AND created_at > now() - interval '2 hours'",
        (body.item_id,),
    ).fetchone()
    provided_ref = body.reference_number.strip().upper()
    if not row or not provided_ref or not hmac.compare_digest(provided_ref, row["order_number"]):
        raise HTTPException(status_code=404, detail="This hold has ended. Please choose your spots again.")
    if row["details_completed_at"] is None:
        raise HTTPException(status_code=400, detail="Complete the application details before paying")
    cents = row["total_cents"]
    # Stripe sessions live at least 30 minutes. Hold the spots longer than the session,
    # so nobody pays for a spot that has gone back on sale.
    extra_form = {"expires_at": str(int(time.time()) + 31 * 60)}
    conn.execute(
        "UPDATE spot_orders SET hold_expires_at = GREATEST(hold_expires_at, now() + interval '33 minutes') "
        "WHERE id = %s",
        (body.item_id,),
    )
    desc = f"Spot reservation {row['order_number']}"
    page = f"{base}{spot_order_page(conn, body.item_id)}"
    success_url = f"{page}?payment=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{page}?payment=cancelled"
    return _Charge(cents, desc, success_url, cancel_url, extra_form)


def _refuse_unpayable_permit(payment_status: str, status: str | None) -> None:
    if payment_status == "paid":
        raise HTTPException(status_code=400, detail="This permit fee is already paid")
    if payment_status == "waived":
        raise HTTPException(status_code=400, detail="This permit fee has been waived")
    if payment_status != "unpaid":
        raise HTTPException(status_code=400, detail=f"Cannot pay a permit with payment status '{payment_status}'")
    if (status or "").strip().lower() == "draft":
        raise HTTPException(status_code=400, detail="Submit this permit application before paying its fee")
    if (status or "").strip().lower() in _TERMINAL_PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail=f"Cannot pay a {status} permit")


def _permit_charge(conn: Conn, body: CheckoutIn, user: dict | None, base: str) -> _Charge:
    """A permit's balance, for its applicant or permit staff."""
    if not is_module_enabled("permits"):
        raise HTTPException(status_code=404, detail="Permits module is disabled")
    if not user:
        raise HTTPException(status_code=401, detail="Sign in required to pay permit fee")
    row = conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, fee_amount, payment_status, applicant_user_id, status "
        "FROM permits WHERE id = %s",
        (body.item_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    if row["applicant_user_id"] != user["id"] and not has_permission(user, "permits.manage"):
        raise HTTPException(status_code=403, detail="Access denied")
    _refuse_unpayable_permit(row["payment_status"], row["status"])
    cents = _compute_permit_balance_cents(conn, body.item_id, row["fee_amount"])
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar fee amount is set on this permit")
    desc = f"Permit {row['permit_number']} — {row['permit_type_name']}: {row['permit_use_name']}"
    success_url = f"{base}/app?payment=success&session_id={{CHECKOUT_SESSION_ID}}#my-permits"
    cancel_url = f"{base}/app?payment=cancelled#my-permits"
    return _Charge(cents, desc, success_url, cancel_url)


def _require_bill_payer(user: dict | None, row: Row, reference_number: str) -> None:
    """Billing staff and the verified owner may pay; anyone else needs a public bill type and its number."""
    is_billing_staff = bool(
        user and any(has_permission(user, p) for p in ("utilities.manage", "citations.manage", "settings.manage"))
    )
    is_owner = _is_verified_owner(user, row["payer_email"])
    if not is_billing_staff and not is_owner:
        if (
            (row["bill_type"] == "utility" and not is_public_card_enabled("utilities"))
            or (row["bill_type"] == "citation" and not is_public_card_enabled("citations"))
            or row["bill_type"] not in ("utility", "citation")
        ):
            raise HTTPException(
                status_code=401 if (row["bill_type"] not in ("utility", "citation") and not user) else (403 if row["bill_type"] not in ("utility", "citation") else 404),
                detail="Authentication required to pay this bill"
                if row["bill_type"] not in ("utility", "citation")
                else "Public payment for this bill type is disabled",
            )
        provided_ref = reference_number.strip().upper()
        expected_ref = str(row["reference_number"] or "").strip().upper()
        if not provided_ref or not expected_ref or not hmac.compare_digest(provided_ref, expected_ref):
            raise HTTPException(status_code=404, detail="Bill or citation not found")


def _refuse_unpayable_bill(payment_status: str) -> None:
    if payment_status == "paid":
        raise HTTPException(status_code=400, detail="This bill is already paid")
    if payment_status == "waived":
        raise HTTPException(status_code=400, detail="This bill has been waived")
    if payment_status == "rolled_over":
        raise HTTPException(status_code=400, detail="This bill has been rolled over to a newer billing cycle")
    if payment_status == "certified_to_tax":
        raise HTTPException(status_code=400, detail="This bill has been certified to county property taxes")
    if payment_status == "refunded":
        raise HTTPException(status_code=400, detail="This bill was refunded and cancelled")


def _bill_charge(conn: Conn, body: CheckoutIn, user: dict | None, base: str) -> _Charge:
    """The unpaid part of a bill or citation."""
    row = conn.execute(
        "SELECT id, reference_number, bill_type, account_number, description, amount_due_cents, payment_status, amount_paid_cents, payer_email "
        "FROM municipal_bills WHERE id = %s",
        (body.item_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Bill or citation not found")
    bill_mod = _BILL_TYPE_MODULES.get(row["bill_type"])
    if bill_mod and not is_module_enabled(bill_mod):
        raise HTTPException(status_code=404, detail=f'Module "{bill_mod}" is disabled')
    _require_bill_payer(user, row, body.reference_number)
    _refuse_unpayable_bill(row["payment_status"])
    cents = max(0, (row["amount_due_cents"] or 0) - (row["amount_paid_cents"] or 0))
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar amount is set on this bill")
    desc = f"{row['bill_type'].title()} {row['reference_number']}" + (f" — {row['description']}" if row["description"] else "")
    success_url = f"{base}/?payment=success&session_id={{CHECKOUT_SESSION_ID}}#pay"
    cancel_url = f"{base}/?payment=cancelled#pay"
    return _Charge(cents, desc, success_url, cancel_url)


def _require_calendar_payer(
    user: dict | None, row: Row | None, reference_number: str, *, disabled: str, missing: str
) -> Row:
    """Calendar staff and the verified owner may pay; anyone else needs public payment on and the number."""
    is_cal_staff = bool(
        user and any(has_permission(user, p) for p in ("calendar.manage", "settings.manage"))
    )
    if not is_cal_staff and not (row and _is_verified_owner(user, row["payer_email"])):
        if not is_public_card_enabled("reservations"):
            raise HTTPException(status_code=404, detail=disabled)
        if not row:
            raise HTTPException(status_code=404, detail=missing)
        provided_ref = reference_number.strip().upper()
        expected_ref = str(row["reference_number"] or "").strip().upper()
        if not provided_ref or not expected_ref or not hmac.compare_digest(provided_ref, expected_ref):
            raise HTTPException(status_code=404, detail=missing)
    if not row:
        raise HTTPException(status_code=404, detail=missing)
    # Staff and the owner skip the checks above, so a missing record is still to be refused.
    if row is None:
        raise HTTPException(status_code=404, detail=missing)
    return row


def _program_registration_charge(conn: Conn, body: CheckoutIn, user: dict | None, base: str) -> _Charge:
    """A confirmed program registration's fee."""
    if not is_module_enabled("reservations"):
        raise HTTPException(status_code=404, detail="Reservations module is disabled")
    if not is_feature_enabled("reservations", "programs"):
        raise HTTPException(status_code=404, detail="Recreation programs are turned off")
    row = conn.execute(
        "SELECT r.id, r.registration_number AS reference_number, p.title, p.start_date, r.fee_amount, r.payment_status, "
        "r.contact_email AS payer_email, r.status "
        "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE r.id = %s",
        (body.item_id,),
    ).fetchone()
    row = _require_calendar_payer(
        user, row, body.reference_number,
        disabled="Public payment for program registrations is disabled",
        missing="Program registration not found",
    )
    if row["payment_status"] == "paid":
        raise HTTPException(status_code=400, detail="This program registration fee is already paid")
    if row["payment_status"] == "waived":
        raise HTTPException(status_code=400, detail="This program registration fee has been waived")
    if row["status"] in ("cancelled", "declined"):
        raise HTTPException(status_code=400, detail=f"Cannot pay a {row['status']} program registration")
    if row["status"] != "confirmed":
        raise HTTPException(status_code=400, detail="Waitlisted registrations cannot be paid until confirmed")
    cents = parse_fee_cents(row["fee_amount"])
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar fee amount is set on this registration")
    desc = f"Program Registration {row['reference_number']} — {row['title']}"
    page = f"{base}{registration_page(conn, body.item_id)}"
    success_url = f"{page}?payment=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{page}?payment=cancelled"
    return _Charge(cents, desc, success_url, cancel_url)


def _reservation_charge(conn: Conn, body: CheckoutIn, user: dict | None, base: str) -> _Charge:
    """An approved facility reservation's fee."""
    if not is_module_enabled("reservations"):
        raise HTTPException(status_code=404, detail="Reservations module is disabled")
    if not is_feature_enabled("reservations", "reservations"):
        raise HTTPException(status_code=404, detail="Facility reservations are turned off")
    row = conn.execute(
        "SELECT id, reservation_number AS reference_number, facility_name, event_date, fee_amount, payment_status, "
        "requester_email AS payer_email, status "
        "FROM facility_reservations WHERE id = %s",
        (body.item_id,),
    ).fetchone()
    row = _require_calendar_payer(
        user, row, body.reference_number,
        disabled="Public payment for facility reservations is disabled",
        missing="Reservation not found",
    )
    if row["payment_status"] == "paid":
        raise HTTPException(status_code=400, detail="This reservation fee is already paid")
    if row["payment_status"] == "waived":
        raise HTTPException(status_code=400, detail="This reservation fee has been waived")
    if row["status"] in ("cancelled", "declined"):
        raise HTTPException(status_code=400, detail=f"Cannot pay a {row['status']} reservation")
    if row["status"] not in ("approved", "confirmed"):
        raise HTTPException(status_code=400, detail="Reservation must be approved by staff before payment")
    cents = parse_fee_cents(row["fee_amount"])
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar fee amount is set on this reservation")
    desc = f"Facility Reservation {row['reference_number']} — {row['facility_name']} ({row['event_date']})"
    page = f"{base}{reservation_page(conn, body.item_id)}"
    success_url = f"{page}?payment=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{page}?payment=cancelled"
    return _Charge(cents, desc, success_url, cancel_url)


# Anything else is a facility reservation; CheckoutIn allows no other value.
_CHECKOUT_CHARGES = {
    "spot_order": _spot_order_charge,
    "permit": _permit_charge,
    "bill": _bill_charge,
    "program_registration": _program_registration_charge,
}


@router.post("/checkout", response_model=CheckoutOut, response_model_exclude_unset=True)
def create_checkout_session(
    body: CheckoutIn,
    request: Request,
):
    require_not_demo_mode("Online payments")
    user = current_user(request)
    secrets = payments_schema.get_active_stripe_secrets()
    if not secrets:
        raise HTTPException(status_code=400, detail="Online payments are not currently enabled")
    secret_key, _, currency = secrets
    base = get_app_base_url(request, require_configured=True)
    if not base:
        raise HTTPException(
            status_code=400,
            detail="APP_BASE_URL must be configured before creating online payment sessions",
        )
    t_slug = get_current_tenant_slug() or "default"

    with pool.connection() as conn:
        build = _CHECKOUT_CHARGES.get(body.item_type, _reservation_charge)
        charge = build(conn, body, user, base)

    session = payments_schema.stripe_request(
        "POST",
        "/v1/checkout/sessions",
        secret_key,
        form_data={
            "mode": "payment",
            "success_url": charge.success_url,
            "cancel_url": charge.cancel_url,
            "line_items[0][quantity]": "1",
            "line_items[0][price_data][currency]": currency,
            "line_items[0][price_data][unit_amount]": str(charge.cents),
            "line_items[0][price_data][product_data][name]": charge.desc[:120],
            "metadata[item_type]": body.item_type,
            "metadata[item_id]": str(body.item_id),
            "metadata[tenant_slug]": t_slug,
            **(charge.extra_form or {}),
        },
    )
    return {"checkout_url": session.get("url"), "session_id": session.get("id")}


@router.post("/verify-session", response_model=VerifySessionOut, response_model_exclude_unset=True)
def verify_checkout_session(body: VerifySessionIn):
    require_not_demo_mode("Verifying online payments")
    secrets = payments_schema.get_active_stripe_secrets()
    if not secrets:
        raise HTTPException(status_code=400, detail="Online payments are not enabled")
    secret_key, _, expected_currency = secrets
    sid = body.session_id.strip()
    if not sid or not re.fullmatch(r"cs_(test|live)_[A-Za-z0-9_]+", sid):
        raise HTTPException(status_code=400, detail="Invalid Stripe session_id")
    session = payments_schema.stripe_request("GET", f"/v1/checkout/sessions/{urllib.parse.quote(sid, safe='')}", secret_key)
    paid = session.get("payment_status") == "paid"
    meta = session.get("metadata") or {}
    current_tenant = get_current_tenant_slug() or "default"
    meta_tenant = (meta.get("tenant_slug") or "").strip()
    if (meta_tenant and meta_tenant != current_tenant) or (not meta_tenant and current_tenant != "default"):
        raise HTTPException(status_code=403, detail="Checkout session does not belong to this tenant")
    item_type = meta.get("item_type")
    item_id = int(meta["item_id"]) if str(meta.get("item_id") or "").isdigit() else 0
    is_ours = item_type in ("permit", "reservation", "bill", "program_registration", "spot_order") and item_id > 0
    if paid and is_ours:
        raw_total = session.get("amount_total")
        if raw_total is None or int(raw_total) <= 0:
            raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
        _settle_captured_payment(
            item_type, item_id, sid, int(raw_total), session.get("currency"), expected_currency, source=f"via {sid}"  # type: ignore[arg-type]  # is_ours
        )
    return {"paid": paid and is_ours, "item_type": item_type, "item_id": item_id}


def _verify_stripe_sig(payload: bytes, sig_header: str, secret: str) -> bool:
    ts = ""
    v1_sigs: list[str] = []
    for item in sig_header.split(","):
        if "=" not in item:
            continue
        k, v = item.split("=", 1)
        k = k.strip()
        v = v.strip()
        if k == "t":
            ts = v
        elif k == "v1" and v:
            v1_sigs.append(v)
    if not ts or not v1_sigs:
        return False
    try:
        if abs(time.time() - int(ts)) > 300:
            return False
    except ValueError:
        return False
    signed = f"{ts}.".encode() + payload
    expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, v1) for v1 in v1_sigs)


MAX_STRIPE_WEBHOOK_BYTES = 1024 * 1024


@router.post("/webhook", response_model=WebhookOut, response_model_exclude_unset=True)
async def stripe_webhook(request: Request):  # noqa: C901
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > MAX_STRIPE_WEBHOOK_BYTES:
            raise HTTPException(status_code=413, detail="Webhook payload too large")
    raw = bytes(buf)
    def _process_stripe_webhook() -> dict:
        try:
            event = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

        obj = ((event.get("data") or {}).get("object") or {}) if isinstance(event, dict) else {}
        meta = obj.get("metadata") or {}
        raw_slug = str(meta.get("tenant_slug") or get_current_tenant_slug() or "default").strip()
        if is_multi_tenant() and raw_slug.lower() != "default":
            resolved = resolve_active_tenant_by_slug(raw_slug)
            if not resolved:
                raise HTTPException(status_code=400, detail="Invalid Stripe webhook request")
            t_slug, schema = resolved
        else:
            t_slug = "default"
            schema = "public"

        with tenant_context(t_slug, schema):
            secrets = payments_schema.get_active_stripe_secrets()
            if not secrets:
                raise HTTPException(status_code=400, detail="Invalid Stripe webhook request")
            _, wh_secret, expected_currency = secrets
            if not wh_secret:
                raise HTTPException(status_code=400, detail="Invalid Stripe webhook request")
            sig = request.headers.get("stripe-signature", "")
            if not _verify_stripe_sig(raw, sig, wh_secret):
                raise HTTPException(status_code=400, detail="Invalid Stripe webhook request")

            event_type = event.get("type")
            is_settled_checkout = (
                (event_type == "checkout.session.completed" and obj.get("payment_status") == "paid")
                or event_type == "checkout.session.async_payment_succeeded"
            )
            if is_settled_checkout:
                item_type = meta.get("item_type")
                item_id = int(meta["item_id"]) if str(meta.get("item_id") or "").isdigit() else 0
                if item_type in ("permit", "reservation", "bill", "program_registration", "spot_order") and item_id > 0:
                    raw_total = obj.get("amount_total")
                    if raw_total is None or int(raw_total) <= 0:
                        raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
                    _settle_captured_payment(
                        item_type,
                        item_id,
                        str(obj.get("id") or "webhook"),
                        int(raw_total),
                        obj.get("currency"),
                        expected_currency,
                        source="via webhook",
                    )
        return {"received": True}

    return await run_in_threadpool(_process_stripe_webhook)
