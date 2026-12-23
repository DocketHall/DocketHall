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
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..rows import Conn
from ..audit import record_audit
from ..auth.sessions import current_user, require_admin, require_admin_recent_reauth
from ..auth.config import require_not_demo_mode
from ..crypto import decrypt_secret, encrypt_secret
from ..db import pool
from ..registry import find_payable_kind
from ..mail import get_app_base_url
from ..tenancy import get_current_tenant_slug, is_multi_tenant, resolve_active_tenant_by_slug, tenant_context


from .. import stripe_api
from ..stripe_api import get_external_payment_url, load_stripe_row
from ..payable import PayableItem, PayableKind
from .. import mail, webhooks
from .bills import bill_ledger_route
from .models import CheckoutOut, PaymentConfigOut, StripeSettingsOut, VerifySessionOut, WebhookOut
from .bill_checkout import BILL_PAYMENTS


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
            acct = stripe_api.stripe_request("GET", "/v1/account", new_sk)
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
    secrets = stripe_api.get_active_stripe_secrets()
    with pool.connection() as conn:
        ext_url = get_external_payment_url(conn)
    if not secrets:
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


def _payable_kind(item_type: str | None) -> PayableKind | None:
    return BILL_PAYMENTS if item_type == "bill" else find_payable_kind(item_type or "")


def _mark_item_paid(
    conn: Conn, item_type: str, item_id: int, session_id: str, *, paid_amount_cents: int | None = None
) -> int | None:
    """Credit a captured payment to its item. Returns the ID credited, or None if the item can no longer take it.

    Call inside a transaction of its own: a session that was recorded before raises 409, which must undo the credit.
    """
    kind = _payable_kind(item_type)
    credited_id = kind.record_payment(conn, item_id, session_id, paid_amount_cents) if kind else None
    if credited_id is not None:
        _claim_stripe_session(conn, session_id, item_type, credited_id)
    return credited_id


def _hold_unapplied_payment(
    conn: Conn, item_type: str, item_id: int, session_id: str, amount_cents: int, currency: str, reason: str
) -> tuple[str, str, str]:
    """Keep a captured payment that could not be credited. Returns (reference, reason, bill type)."""
    kind = _payable_kind(item_type)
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
    detail = f"{item_type} #{applied_id} {source}"
    if applied_id != item_id:
        detail += f" (paid on rolled-over bill #{item_id})"
    record_audit("stripe", f"payment.{item_type}_paid", item_type, str(applied_id), detail)
    return "applied"


@router.post("/checkout", response_model=CheckoutOut, response_model_exclude_unset=True)
def create_checkout_session(
    body: CheckoutIn,
    request: Request,
):
    require_not_demo_mode("Online payments")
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
        kind = _payable_kind(body.item_type)
        if not kind:
            raise HTTPException(status_code=404, detail="Online payment is not available for this item")
        charge = kind.charge(conn, body.item_id, body.reference_number, user, base)

    session = stripe_api.stripe_request(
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
            secrets = stripe_api.get_active_stripe_secrets()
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
