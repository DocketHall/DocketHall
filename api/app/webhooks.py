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

"""Outbound Webhooks & Integration Hub endpoints and event dispatcher."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from typing import Annotated
from pydantic import BaseModel, Field

from .crypto import decrypt_secret, encrypt_secret

from .audit import record_audit
from .auth import is_demo_mode, is_managed_hosting, require_admin, require_infra_admin, require_not_demo_mode, require_recent_reauth
from .db import pool
from .tenancy import get_current_tenant_schema, get_current_tenant_slug, tenant_context

logger = logging.getLogger(__name__)
router = APIRouter()

WEBHOOK_SCHEMA = """
CREATE TABLE IF NOT EXISTS outbound_webhooks (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    target_url  TEXT NOT NULL,
    secret      TEXT NOT NULL DEFAULT '',
    events      JSONB NOT NULL DEFAULT '[]'::jsonb,
    enabled     BOOLEAN NOT NULL DEFAULT TRUE,
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS outbound_webhook_deliveries (
    id              SERIAL PRIMARY KEY,
    webhook_id      INTEGER NOT NULL REFERENCES outbound_webhooks(id) ON DELETE CASCADE,
    event_type      TEXT NOT NULL,
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    status_code     INTEGER,
    response_body   TEXT NOT NULL DEFAULT '',
    success         BOOLEAN NOT NULL DEFAULT FALSE,
    error_message   TEXT NOT NULL DEFAULT '',
    delivered_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_webhook_deliveries_hook
    ON outbound_webhook_deliveries(webhook_id, delivered_at DESC);
"""

WEBHOOK_EVENTS: list[dict[str, str]] = [
    {"key": "permit.created", "label": "Permit Application Submitted"},
    {"key": "permit.status_changed", "label": "Permit Status Updated / Issued"},
    {"key": "complaint.created", "label": "311 / Code Complaint Filed"},
    {"key": "work_order.created", "label": "Public Works Order Created"},
    {"key": "work_order.completed", "label": "Public Works Order Completed"},
    {"key": "agenda.finalized", "label": "Agenda Finalized / Published"},
    {"key": "program.registered", "label": "Parks & Rec Program Registration"},
    {"key": "payment.succeeded", "label": "Online Payment Received"},
]
_VALID_WEBHOOK_EVENTS: frozenset[str] = frozenset({"*"} | {e["key"] for e in WEBHOOK_EVENTS})
_WEBHOOK_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="webhook-dispatch")
_MAX_PENDING_WEBHOOK_TASKS = 64
_WEBHOOK_QUEUE_SEM = threading.BoundedSemaphore(_MAX_PENDING_WEBHOOK_TASKS)
_MAX_WEBHOOKS_PER_TENANT = 25
_MAX_DELIVERIES_PER_WEBHOOK = 100
_MAX_DELIVERY_RESP_CHARS = 512
_SAFE_DELIVERY_DATA_KEYS = frozenset({
    "id",
    "permit_number",
    "work_order_number",
    "reference_number",
    "bill_type",
    "status",
    "category",
    "agenda_id",
    "program_id",
})


def _minimize_delivery_payload(envelope: dict) -> dict:
    raw_data = envelope.get("data") if isinstance(envelope.get("data"), dict) else {}
    safe_data = {k: raw_data[k] for k in sorted(_SAFE_DELIVERY_DATA_KEYS) if k in raw_data}
    return {
        "event": envelope.get("event", ""),
        "timestamp": envelope.get("timestamp", ""),
        "tenant": envelope.get("tenant", ""),
        "data": safe_data,
        "data_keys": sorted(str(k) for k in raw_data.keys())[:25],
    }


def _is_allowed_webhook_scheme(url: str) -> bool:
    allow_http = os.environ.get("ALLOW_INSECURE_HTTP_WEBHOOKS", "").strip().lower() in ("1", "true", "yes")
    scheme = (urlparse(url).scheme or "").lower()
    return scheme == "https" or (allow_http and scheme == "http")


def _validate_webhook_events(raw_events: list[str] | None, *, default_wildcard: bool = False) -> list[str]:
    cleaned = list(dict.fromkeys(str(e).strip() for e in (raw_events or []) if str(e).strip()))
    if not cleaned:
        if default_wildcard:
            return ["*"]
        raise HTTPException(status_code=400, detail="At least one valid webhook event is required")
    if len(cleaned) > 20:
        raise HTTPException(status_code=400, detail="Too many webhook events (max 20)")
    invalid = [e for e in cleaned if e not in _VALID_WEBHOOK_EVENTS]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid webhook event(s): {', '.join(invalid[:5])}")
    return cleaned


def _validate_target_url(raw: str) -> str:
    from .external_search import validate_public_url

    url = (raw or "").strip()
    parsed = urlparse(url)
    allow_http = os.environ.get("ALLOW_INSECURE_HTTP_WEBHOOKS", "").strip().lower() in ("1", "true", "yes")
    allowed_schemes = ("http", "https") if allow_http else ("https",)
    if parsed.scheme not in allowed_schemes or not parsed.netloc:
        detail = "Webhook URL must start with http:// or https://" if allow_http else "Webhook URL must use https://"
        raise HTTPException(status_code=400, detail=detail)
    try:
        return validate_public_url(url, resolve_dns=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _mask_secret(secret: str) -> str:
    s = (secret or "").strip()
    if not s:
        return ""
    if len(s) <= 10:
        return "••••"
    return f"{s[:6]}••••{s[-4:]}"


def _row_to_webhook(r) -> dict:
    plain_secret = decrypt_secret(r[3])
    return {
        "id": r[0],
        "name": r[1],
        "target_url": r[2],
        "has_secret": bool(plain_secret.strip()),
        "secret_preview": _mask_secret(plain_secret),
        "events": r[4] if isinstance(r[4], list) else [],
        "enabled": bool(r[5]),
        "created_by": r[6],
        "created_at": r[7].isoformat() if r[7] else None,
        "updated_at": r[8].isoformat() if r[8] else None,
    }


def _row_to_delivery(r) -> dict:
    return {
        "id": r[0],
        "webhook_id": r[1],
        "event_type": r[2],
        "payload": r[3] if isinstance(r[3], dict) else {},
        "status_code": r[4],
        "response_body": r[5],
        "success": bool(r[6]),
        "error_message": r[7],
        "delivered_at": r[8].isoformat() if r[8] else None,
        "webhook_name": r[9] if len(r) > 9 else "",
    }


def _send_single_delivery(
    webhook_id: int,
    target_url: str,
    secret: str,
    event_type: str,
    envelope: dict,
) -> dict:
    raw_body = json.dumps(envelope, default=str).encode("utf-8")
    ts = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "DocketHall-Webhook/1.0",
        "X-DocketHall-Event": event_type,
        "X-DocketHall-Timestamp": ts,
    }
    if secret:
        # Receivers should verify V2, which signs the time as well, and refuse old timestamps so a captured
        # delivery cannot be sent again. The first header covers only the body; it stays for existing receivers.
        sig = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        headers["X-DocketHall-Signature"] = f"sha256={sig}"
        ts_sig = hmac.new(
            secret.encode("utf-8"), f"{ts}.".encode("utf-8") + raw_body, hashlib.sha256
        ).hexdigest()
        headers["X-DocketHall-Signature-V2"] = f"t={ts},v1={ts_sig}"

    status_code: int | None = None
    resp_text = ""
    success = False
    err_msg = ""
    if not _is_allowed_webhook_scheme(target_url):
        err_msg = "Blocked insecure http:// webhook URL (ALLOW_INSECURE_HTTP_WEBHOOKS is disabled)"
    else:
        req = urllib.request.Request(target_url, data=raw_body, headers=headers, method="POST")
        try:
            from .external_search import ssrf_safe_urlopen

            with ssrf_safe_urlopen(req, timeout=5, max_redirects=0) as resp:
                status_code = int(getattr(resp, "status", 200) or 200)
                resp_text = resp.read(_MAX_DELIVERY_RESP_CHARS).decode("utf-8", errors="replace")
                success = 200 <= status_code < 300
        except urllib.error.HTTPError as exc:
            status_code = int(exc.code)
            try:
                resp_text = exc.read(_MAX_DELIVERY_RESP_CHARS).decode("utf-8", errors="replace")
            except Exception:
                resp_text = ""
            err_msg = f"HTTP {exc.code}"
        except Exception:
            logger.warning("Outbound webhook delivery error for hook #%s", webhook_id, exc_info=True)
            err_msg = "Delivery failed (network or connection error)"

    stored_payload = _minimize_delivery_payload(envelope)
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO outbound_webhook_deliveries "
            "(webhook_id, event_type, payload, status_code, response_body, success, error_message) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, webhook_id, event_type, payload, status_code, response_body, success, error_message, delivered_at",
            (webhook_id, event_type, Jsonb(stored_payload), status_code, resp_text, success, err_msg),
        ).fetchone()
        conn.execute(
            "DELETE FROM outbound_webhook_deliveries "
            "WHERE webhook_id = %s AND id NOT IN ("
            "  SELECT id FROM outbound_webhook_deliveries WHERE webhook_id = %s ORDER BY id DESC LIMIT %s"
            ")",
            (webhook_id, webhook_id, _MAX_DELIVERIES_PER_WEBHOOK),
        )
    return _row_to_delivery(row)


def dispatch_webhook_event(event_type: str, data: dict) -> None:
    """Best-effort asynchronous dispatch of an event to matching enabled outbound webhooks."""
    if is_demo_mode():
        return
    slug = get_current_tenant_slug() or "default"
    schema = get_current_tenant_schema() or "public"
    try:
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT id, target_url, secret, events FROM outbound_webhooks WHERE enabled = TRUE"
            ).fetchall()
    except Exception:
        logger.debug("Skipping webhook lookup for %s", event_type, exc_info=True)
        return

    matching = []
    for wid, url, secret, evs in rows:
        ev_list = evs if isinstance(evs, list) else []
        if "*" in ev_list or event_type in ev_list:
            matching.append((wid, url, decrypt_secret(secret)))
    if not matching:
        return

    envelope = {
        "event": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tenant": slug,
        "data": data,
    }

    if not _WEBHOOK_QUEUE_SEM.acquire(blocking=False):
        logger.warning("Webhook dispatch queue full (%d pending); dropping event %s", _MAX_PENDING_WEBHOOK_TASKS, event_type)
        return

    def _worker() -> None:
        try:
            with tenant_context(slug, schema):
                for wid, url, secret in matching:
                    try:
                        _send_single_delivery(wid, url, secret, event_type, envelope)
                    except Exception:
                        logger.warning("Webhook delivery failed for hook #%s", wid, exc_info=True)
        finally:
            _WEBHOOK_QUEUE_SEM.release()

    try:
        _WEBHOOK_EXECUTOR.submit(_worker)
    except Exception:
        _WEBHOOK_QUEUE_SEM.release()
        raise


class WebhookIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    target_url: str = Field(..., min_length=8, max_length=500)
    secret: str = Field("", max_length=200)
    events: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: ["*"], max_length=20)
    enabled: bool = True


class WebhookPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=160)
    target_url: str | None = Field(None, min_length=8, max_length=500)
    secret: str | None = Field(None, max_length=200)
    clear_secret: bool = False
    events: list[Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=20)
    enabled: bool | None = None


@router.get("/webhooks")
def list_webhooks(user: dict = Depends(require_admin)):
    if is_managed_hosting() and not user.get("is_platform_support"):
        with pool.connection() as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM outbound_webhooks").fetchone()[0]
        return {
            "managed": True,
            "webhook_count": int(cnt or 0),
            "events": WEBHOOK_EVENTS,
            "webhooks": [],
            "recent_deliveries": [],
        }
    with pool.connection() as conn:
        hooks = conn.execute(
            "SELECT id, name, target_url, secret, events, enabled, created_by, created_at, updated_at "
            "FROM outbound_webhooks ORDER BY id DESC"
        ).fetchall()
        deliveries = conn.execute(
            "SELECT d.id, d.webhook_id, d.event_type, d.payload, d.status_code, d.response_body, "
            "d.success, d.error_message, d.delivered_at, w.name "
            "FROM outbound_webhook_deliveries d "
            "JOIN outbound_webhooks w ON w.id = d.webhook_id "
            "ORDER BY d.id DESC LIMIT 30"
        ).fetchall()
    return {
        "events": WEBHOOK_EVENTS,
        "webhooks": [_row_to_webhook(r) for r in hooks],
        "recent_deliveries": [_row_to_delivery(r) for r in deliveries],
    }


@router.post("/webhooks", status_code=201)
def create_webhook(
    body: WebhookIn,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Creating webhooks")
    url = _validate_target_url(body.target_url)
    secret = body.secret.strip() or f"whsec_{secrets.token_hex(16)}"
    events = _validate_webhook_events(body.events, default_wildcard=True)
    with pool.connection() as conn, conn.transaction():
        cnt = conn.execute("SELECT COUNT(*) FROM outbound_webhooks").fetchone()[0]
        if cnt >= _MAX_WEBHOOKS_PER_TENANT:
            raise HTTPException(
                status_code=429,
                detail=f"Maximum of {_MAX_WEBHOOKS_PER_TENANT} outbound webhooks per organization reached",
            )
        row = conn.execute(
            "INSERT INTO outbound_webhooks (name, target_url, secret, events, enabled, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "RETURNING id, name, target_url, secret, events, enabled, created_by, created_at, updated_at",
            (body.name.strip(), url, encrypt_secret(secret), Jsonb(events), body.enabled, admin["username"]),
        ).fetchone()
    record_audit(admin["username"], "integrations.webhook_create", "outbound_webhook", str(row[0]), f"Created webhook {body.name.strip()}")
    out = _row_to_webhook(row)
    out["signing_secret"] = secret
    return out


@router.patch("/webhooks/{webhook_id}")
def update_webhook(
    webhook_id: int,
    body: WebhookPatch,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Updating webhooks")
    url = _validate_target_url(body.target_url) if body.target_url is not None else None
    events_json = Jsonb(_validate_webhook_events(body.events, default_wildcard=False)) if body.events is not None else None
    with pool.connection() as conn:
        secret_sql = "secret = '', " if body.clear_secret else "secret = COALESCE(NULLIF(%s, ''), secret), "
        params: list = [
            body.name.strip() if body.name is not None else None,
            url,
        ]
        if not body.clear_secret:
            params.append(
                encrypt_secret(body.secret.strip()) if (body.secret is not None and body.secret.strip()) else ("" if body.secret is not None else None)
            )
        params.extend([events_json, body.enabled, webhook_id])
        row = conn.execute(
            "UPDATE outbound_webhooks SET "
            "name = COALESCE(%s, name), "
            "target_url = COALESCE(%s, target_url), "
            f"{secret_sql}"
            "events = COALESCE(%s, events), "
            "enabled = COALESCE(%s, enabled), "
            "updated_at = now() "
            "WHERE id = %s "
            "RETURNING id, name, target_url, secret, events, enabled, created_by, created_at, updated_at",
            tuple(params),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Webhook not found")
    record_audit(admin["username"], "integrations.webhook_update", "outbound_webhook", str(webhook_id), f"Updated webhook #{webhook_id}")
    return _row_to_webhook(row)


@router.delete("/webhooks/{webhook_id}")
def delete_webhook(
    webhook_id: int,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Deleting webhooks")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM outbound_webhooks WHERE id = %s RETURNING id, name",
            (webhook_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Webhook not found")
    record_audit(admin["username"], "integrations.webhook_delete", "outbound_webhook", str(webhook_id), f"Deleted webhook {row[1]}")
    return {"deleted": True, "id": webhook_id}


@router.post("/webhooks/{webhook_id}/test")
def test_webhook(
    webhook_id: int,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Testing webhooks")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT id, name, target_url, secret FROM outbound_webhooks WHERE id = %s",
            (webhook_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Webhook not found")
    envelope = {
        "event": "webhook.test",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tenant": get_current_tenant_slug() or "default",
        "data": {"webhook_id": row[0], "webhook_name": row[1], "message": "Test delivery from DocketHall"},
    }
    delivery = _send_single_delivery(row[0], row[2], decrypt_secret(row[3]), "webhook.test", envelope)
    record_audit(admin["username"], "integrations.webhook_test", "outbound_webhook", str(webhook_id), f"Tested webhook #{webhook_id} (success={delivery['success']})")
    return delivery
