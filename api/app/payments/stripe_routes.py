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
from datetime import datetime
from typing import NamedTuple, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..env import constant_time_equal
from ..rows import Conn
from ..audit import record_audit
from ..civic_time import city_today
from ..auth.sessions import current_user, require_admin, require_admin_recent_reauth
from ..auth.config import require_not_demo_mode
from ..crypto import decrypt_secret, encrypt_secret
from ..db import pool
from ..integration_queries import save_provider
from ..writes import NOW
from ..mail import get_app_base_url
from ..tenancy import get_current_tenant_slug, is_multi_tenant, resolve_active_tenant_by_slug, tenant_context


from .. import stripe_api
from ..stripe_api import get_external_payment_url, load_stripe_row
from ..payable import Charge, PayableItem
from .. import mail, webhooks
from .bills import bill_ledger_route
from .models import CheckoutOut, PaymentConfigOut, StripeSettingsOut, VerifySessionOut, WebhookOut
from .bill_checkout import payable_kind
from .reversals import is_for_this_city, record_reversals
from ..dates import in_words


logger = logging.getLogger(__name__)
CARD_UNAVAILABLE = "Card payment is not available right now. Please pay another way, or contact City Hall."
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
    item_type: str = Field(max_length=64)
    item_id: int
    reference_number: str = Field(default="", max_length=64)
    verify: str = Field(default="", max_length=64)  # the second detail from a bill


class VerifySessionIn(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=256)


@router.get("/admin/stripe", response_model=StripeSettingsOut, response_model_exclude_unset=True)
def get_stripe_config(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        return load_stripe_row(conn)


class _StripeSettings(NamedTuple):
    enabled: bool
    secret_key: str
    publishable_key: str
    config: dict
    validated_at: datetime | None
    status: str


def _saved_stripe_settings(conn: Conn) -> _StripeSettings:
    existing = conn.execute(
        "SELECT enabled, api_key, project_id, config, validated_at, last_status "
        "FROM core_integrations WHERE provider = 'stripe'"
    ).fetchone()
    return _StripeSettings(
        enabled=bool(existing["enabled"]) if existing else False,
        secret_key=decrypt_secret((existing["api_key"] or "") if existing else ""),
        publishable_key=(existing["project_id"] or "") if existing else "",
        config=dict(existing["config"]) if existing and isinstance(existing["config"], dict) else {},
        validated_at=existing["validated_at"] if existing else None,
        status=(existing["last_status"] or "") if existing else "",
    )


def _require_secrets_to_enable(body: StripeConfigIn, cur: _StripeSettings, secret_key: str, webhook_secret: str) -> None:
    if not secret_key:
        raise HTTPException(status_code=400, detail="Stripe Secret Key is required to enable online payments")
    # An unrelated edit may still be saved on a site that was enabled before this rule.
    if not webhook_secret and (body.enabled or body.webhook_secret is not None or not cur.enabled):
        raise HTTPException(
            status_code=400,
            detail=(
                "Webhook Signing Secret is required to enable online payments. Without it, a payment is not recorded "
                "when the payer closes the page. Create a webhook for this site in the Stripe Dashboard and paste its "
                "signing secret (whsec_...)."
            ),
        )


def _account_status(secret_key: str) -> str:
    """Ask Stripe whose key this is, which also proves that it works."""
    acct = stripe_api.stripe_request("GET", "/v1/account", secret_key)
    mode = "Live" if secret_key.startswith("sk_live_") else "Test"
    acct_name = (acct.get("settings") or {}).get("dashboard", {}).get("display_name") or acct.get("id") or "Stripe"
    return f"Validated ({mode} mode: {acct_name})"


def _clean_external_url(raw: str) -> str:
    if any(ord(c) < 32 or c == "\x7f" for c in raw) or "\\" in raw or "%5c" in raw.lower():
        raise HTTPException(status_code=400, detail="External payment URL contains invalid characters")
    url = raw.strip()
    if url:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            raise HTTPException(status_code=400, detail="External payment URL must start with http:// or https://")
    return url


@router.put("/admin/stripe", response_model=StripeSettingsOut, response_model_exclude_unset=True)
def update_stripe_config(body: StripeConfigIn, admin: dict = Depends(require_admin_recent_reauth)):
    require_not_demo_mode("Modifying Stripe configuration")
    with pool.connection() as conn:
        cur = _saved_stripe_settings(conn)

    new_sk = cur.secret_key if body.secret_key is None else body.secret_key.strip()
    new_pk = cur.publishable_key if body.publishable_key is None else body.publishable_key.strip()
    new_wh = decrypt_secret(cur.config.get("webhook_secret", "")) if body.webhook_secret is None else body.webhook_secret.strip()
    new_cur = (cur.config.get("currency") or "usd") if body.currency is None else (body.currency.strip().lower() or "usd")
    new_enabled = cur.enabled if body.enabled is None else bool(body.enabled)
    if new_enabled:
        _require_secrets_to_enable(body, cur, new_sk, new_wh)

    validated_at, new_status = cur.validated_at, cur.status
    validated_now = False
    if body.secret_key is None and new_enabled and "validate_key" in body.model_fields_set and body.validate_key:
        # "Save & Validate" with the key field left blank checks the key already saved.
        try:
            new_status = _account_status(new_sk)
            validated_now = True
        except stripe_api.StripeKeyRejected:
            validated_at, new_status = None, stripe_api.KEY_REJECTED
        except HTTPException:  # Stripe could not be asked, so what was known before still holds.
            pass
    elif body.secret_key is not None:
        if not new_sk:
            new_enabled = False
            validated_at = None
            new_status = ""
        elif body.validate_key:
            new_status = _account_status(new_sk)
            validated_now = True
        else:
            validated_at = None
            new_status = "Saved without validation"

    if body.external_payment_url is None:
        new_ext_url = cur.config.get("external_payment_url") or ""
    else:
        new_ext_url = _clean_external_url(body.external_payment_url)
    new_cfg = {"webhook_secret": encrypt_secret(new_wh), "currency": new_cur, "external_payment_url": new_ext_url}
    enc_sk = encrypt_secret(new_sk)
    with pool.connection() as conn:
        save_provider(conn, "stripe", {
            "enabled": new_enabled,
            "api_key": enc_sk,
            "project_id": new_pk,
            "config": Jsonb(new_cfg),
            "validated_at": NOW if validated_now else validated_at,
            "last_status": new_status,
            "updated_by": admin["username"],
        })
        record_audit(admin["username"], "integrations.stripe_update", "integration", "stripe", f"Updated Stripe configuration (enabled={new_enabled})", conn=conn)
        return load_stripe_row(conn)


@router.get("/config", response_model=PaymentConfigOut, response_model_exclude_unset=True)
def get_public_payment_config():
    secrets = stripe_api.get_active_stripe_secrets()
    with pool.connection() as conn:
        ext_url = get_external_payment_url(conn)
    with pool.connection() as conn:
        rejected = stripe_api.key_rejected(conn)
    if not secrets or rejected:
        return {"enabled": False, "currency": "usd", "external_payment_url": ext_url}
    return {"enabled": True, "currency": secrets[2], "external_payment_url": ext_url}


def _claim_stripe_session(conn: Conn, session_id: str, item_type: str, item_id: int) -> None:
    """Atomically claim a Stripe checkout session_id to prevent replay against re-opened fees."""
    claimed = conn.execute(
        "INSERT INTO stripe_processed_sessions (session_id, item_type, item_id) "
        "VALUES (%s, %s, %s) ON CONFLICT (session_id) DO NOTHING RETURNING session_id",
        (session_id, item_type, item_id),
    ).fetchone()
    if not claimed:
        raise HTTPException(status_code=409, detail="Checkout session has already been redeemed")


def _mark_item_paid(
    conn: Conn, item_type: str, item_id: int, session_id: str, *, paid_amount_cents: int | None = None
) -> int | None:
    """Credit a captured payment to its item. Returns the ID credited, or None if the item can no longer take it.

    Call inside a transaction of its own: a session that was recorded before raises 409, which must undo the credit.
    """
    kind = payable_kind(item_type)
    credited_id = kind.record_payment(conn, item_id, session_id, paid_amount_cents) if kind else None
    if credited_id is not None:
        _claim_stripe_session(conn, session_id, item_type, credited_id)
    return credited_id


def _hold_unapplied_payment(
    conn: Conn, item_type: str, item_id: int, session_id: str, amount_cents: int, currency: str, reason: str
) -> tuple[str, str, str]:
    """Keep a captured payment that could not be credited. Returns (reference, reason, bill type)."""
    kind = payable_kind(item_type)
    item = (kind.describe(conn, item_id) if kind else None) or PayableItem("", "no longer on file")
    reference = item.reference
    reason = reason or item.problem or f"{item_type.replace('_', ' ')} is {item.status}"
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


def _settle_captured_payment(
    item_type: str,
    item_id: int,
    session_id: str,
    amount_cents: int,
    currency: str | None,
    expected_currency: str,
    *,
    source: str,
    payer_email: str = "",
) -> str:
    """Record money Stripe has captured, exactly once per session.

    Returns "applied", "duplicate" (this session was recorded before) or "unapplied" (kept for staff).
    The payer has already been charged, so a payment that cannot be credited is never just rejected.
    """
    currency = (currency or "").strip().lower()
    expected_currency = (expected_currency or "").strip().lower()
    held: tuple[str, str, str] | None = None
    applied_id: int | None = None
    try:
        with pool.connection() as conn, conn.transaction():
            reason = ""
            if currency and expected_currency and currency != expected_currency:
                reason = f"paid in {currency.upper()}, but this site uses {expected_currency.upper()}"
            else:
                try:
                    with conn.transaction():
                        applied_id = _mark_item_paid(
                            conn, item_type, item_id, session_id, paid_amount_cents=amount_cents
                        )
                except HTTPException as exc:
                    if exc.status_code == 409:
                        raise
                    reason = str(exc.detail).lower()
            if applied_id is None:
                held = _hold_unapplied_payment(conn, item_type, item_id, session_id, amount_cents, currency, reason)
                reference, reason, bill_type = held
                mail.send_notification_email(
                    "payment_unapplied",
                    f"[DocketHall] Online payment needs attention: {reference or item_type}",
                    f"A payment of ${amount_cents / 100:.2f} was received but could not be credited ({reason}).\n"
                    f"Payment session: {session_id}\nApply it to a bill or refund it in Stripe.",
                    link_path=f"/app/{bill_ledger_route(bill_type)}",
                    conn=conn,
                )
            else:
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
    _email_receipt(item_type, cast(int, applied_id), amount_cents, currency or expected_currency, payer_email)
    detail = f"{item_type} #{applied_id} {source}"
    if applied_id != item_id:
        detail += f" (paid on rolled-over bill #{item_id})"
    record_audit("stripe", f"payment.{item_type}_paid", item_type, str(applied_id), detail)
    return "applied"


def _email_receipt(item_type: str, item_id: int, cents: int, currency: str, payer_email: str) -> None:
    """Send the payer a receipt, to the address on what was paid for, else the one given to Stripe.

    Best effort: the payment is already recorded, and nothing here may undo it.
    """
    kind = payable_kind(item_type)
    if not kind or kind.sends_own_receipt:
        return
    try:
        with pool.connection() as conn, conn.transaction():
            item = kind.describe(conn, item_id)
            if not item:  # harmless: what was just paid for is there, and the error without it is only logged
                return
            what = f"{item_type.replace('_', ' ')} {item.reference}"
            mail.send_direct_email(
                [item.email.strip() or payer_email.strip()],
                f"[DocketHall] Payment receipt: {what}",
                f"We received your card payment of ${cents / 100:,.2f} {currency.upper()} for {what} "
                f"on {in_words(city_today(conn))}.\n\nKeep this email as your receipt.",
                conn=conn,
            )
    except Exception:
        logger.warning("Could not queue the receipt for %s #%s", item_type, item_id, exc_info=True)


def _payer_email(session: dict) -> str:
    details = session.get("customer_details")
    return str(details.get("email") or "") if isinstance(details, dict) else ""


def _is_held_for_staff(session_id: str) -> bool:
    """Whether this payment was kept aside and has not been put on a bill since."""
    with pool.connection() as conn:
        return conn.execute(
            "SELECT 1 FROM unapplied_payments WHERE session_id = %s AND resolution <> 'apply_to_bill'", (session_id,)
        ).fetchone() is not None


@router.post("/checkout", response_model=CheckoutOut, response_model_exclude_unset=True)
def create_checkout_session(
    body: CheckoutIn,
    request: Request,
):
    require_not_demo_mode("Online payments")
    kind = payable_kind(body.item_type)
    if not kind:
        raise HTTPException(status_code=422, detail="Unknown kind of payment")
    user = current_user(request)
    secrets = stripe_api.get_active_stripe_secrets()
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
        if kind.check_payer:
            kind.check_payer(conn, body.item_id, body.reference_number, body.verify, user, request)
        charge = kind.charge(conn, body.item_id, body.reference_number, user, base)

    try:
        session = _new_checkout_session(secret_key, currency, body, charge, t_slug)
    except stripe_api.StripeKeyRejected as exc:
        stripe_api.mark_key_rejected()
        raise HTTPException(status_code=400, detail=CARD_UNAVAILABLE) from exc
    return {"checkout_url": session.get("url"), "session_id": session.get("id")}


def _new_checkout_session(secret_key: str, currency: str, body: CheckoutIn, charge: Charge, t_slug: str) -> dict:
    return stripe_api.stripe_request(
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


@router.post("/verify-session", response_model=VerifySessionOut, response_model_exclude_unset=True)
def verify_checkout_session(body: VerifySessionIn):
    require_not_demo_mode("Verifying online payments")
    secrets = stripe_api.get_active_stripe_secrets()
    if not secrets:
        raise HTTPException(status_code=400, detail="Online payments are not enabled")
    secret_key, _, expected_currency = secrets
    sid = body.session_id.strip()
    if not sid or not re.fullmatch(r"cs_(test|live)_[A-Za-z0-9_]+", sid):
        raise HTTPException(status_code=400, detail="Invalid Stripe session_id")
    session = stripe_api.stripe_request("GET", f"/v1/checkout/sessions/{urllib.parse.quote(sid, safe='')}", secret_key)
    paid = session.get("payment_status") == "paid"
    meta = session.get("metadata") or {}
    if not is_for_this_city(meta):
        raise HTTPException(status_code=403, detail="Checkout session does not belong to this tenant")
    item_type = str(meta.get("item_type") or "")
    item_id = int(meta["item_id"]) if str(meta.get("item_id") or "").isdigit() else 0
    is_ours = payable_kind(item_type) is not None and item_id > 0
    credited = False
    if paid and is_ours:
        raw_total = session.get("amount_total")
        if raw_total is None or int(raw_total) <= 0:
            raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
        outcome = _settle_captured_payment(
            item_type, item_id, sid, int(raw_total), session.get("currency"), expected_currency, source=f"via {sid}",
            payer_email=_payer_email(session),
        )
        # "duplicate" says only that the webhook got here first, not what it could do with the money.
        credited = outcome == "applied" or (outcome == "duplicate" and not _is_held_for_staff(sid))
    return {
        "paid": paid and is_ours, "credited": credited, "item_type": item_type, "item_id": item_id,
        "reference": _reference_of(item_type, item_id) if paid and is_ours else "",
    }


def _reference_of(item_type: str, item_id: int) -> str:
    kind = payable_kind(item_type)
    with pool.connection() as conn:
        item = kind.describe(conn, item_id) if kind else None
    return item.reference if item else ""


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
    return any(constant_time_equal(expected, v1) for v1 in v1_sigs)


MAX_STRIPE_WEBHOOK_BYTES = 1024 * 1024


def _webhook_city(meta: dict) -> tuple[str, str]:
    """The city the event's checkout was started in, as its slug and schema."""
    raw_slug = str(meta.get("tenant_slug") or get_current_tenant_slug() or "default").strip()
    if not is_multi_tenant() or raw_slug.lower() == "default":
        return "default", "public"
    resolved = resolve_active_tenant_by_slug(raw_slug)
    if not resolved:
        raise HTTPException(status_code=400, detail="Invalid Stripe webhook request")
    return resolved


def _verified_webhook_secrets(raw: bytes, signature: str) -> tuple[str, str]:
    """This city's secret key and currency, once the event is proved to come from its Stripe account."""
    secrets = stripe_api.get_active_stripe_secrets()
    if not secrets:
        raise HTTPException(status_code=400, detail="Invalid Stripe webhook request")
    secret_key, wh_secret, expected_currency = secrets
    if not wh_secret or not _verify_stripe_sig(raw, signature, wh_secret):
        raise HTTPException(status_code=400, detail="Invalid Stripe webhook request")
    return secret_key, expected_currency


def _is_settled_checkout(event_type: str | None, obj: dict) -> bool:
    return (
        (event_type == "checkout.session.completed" and obj.get("payment_status") == "paid")
        or event_type == "checkout.session.async_payment_succeeded"
    )


def _settle_checkout_event(obj: dict, meta: dict, expected_currency: str) -> None:
    item_type = str(meta.get("item_type") or "")
    item_id = int(meta["item_id"]) if str(meta.get("item_id") or "").isdigit() else 0
    if payable_kind(item_type) is None or item_id <= 0:
        return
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
        payer_email=_payer_email(obj),
    )


def _process_stripe_webhook(raw: bytes, signature: str) -> dict:
    try:
        event = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    def inside(parent: dict, key: str) -> dict:
        value = parent.get(key)
        return value if isinstance(value, dict) else {}

    # Nothing here is trusted yet: it only says which city's secret to check the signature with.
    obj = inside(inside(event if isinstance(event, dict) else {}, "data"), "object")
    meta = inside(obj, "metadata")
    t_slug, schema = _webhook_city(meta)

    with tenant_context(t_slug, schema):
        secret_key, expected_currency = _verified_webhook_secrets(raw, signature)
        event_type = event.get("type")
        if _is_settled_checkout(event_type, obj):
            _settle_checkout_event(obj, meta, expected_currency)
        else:
            record_reversals(event_type, obj, secret_key)
    return {"received": True}


@router.post("/webhook", response_model=WebhookOut, response_model_exclude_unset=True)
async def stripe_webhook(request: Request):
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > MAX_STRIPE_WEBHOOK_BYTES:
            raise HTTPException(status_code=413, detail="Webhook payload too large")
    signature = request.headers.get("stripe-signature", "")
    return await run_in_threadpool(_process_stripe_webhook, bytes(buf), signature)
