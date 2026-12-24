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

import logging
import secrets
from datetime import datetime, UTC
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from typing import Annotated
from pydantic import BaseModel, Field

from .crypto import decrypt_secret, encrypt_secret

from .audit import record_audit
from .auth.config import is_demo_mode, require_not_demo_mode
from .env import is_managed_hosting, settings as env_settings
from .auth.sessions import require_admin, require_infra_admin, require_recent_reauth
from .db import pool
from . import external_search, outbox
from .webhook_delivery import send_delivery, row_to_delivery
from .tenancy import get_current_tenant_slug
from .registry import module_of_event, modules_shown
from .rows import Conn, returned_row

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

TABLES = """
CREATE TABLE outbound_webhooks (
    id         SERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    target_url TEXT NOT NULL,
    secret     TEXT NOT NULL DEFAULT '',
    events     JSONB NOT NULL DEFAULT '[]'::jsonb,
    enabled    BOOLEAN NOT NULL DEFAULT TRUE,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE outbound_webhook_deliveries (
    id            SERIAL PRIMARY KEY,
    webhook_id    INTEGER NOT NULL REFERENCES outbound_webhooks(id) ON DELETE CASCADE,
    event_type    TEXT NOT NULL,
    payload       JSONB NOT NULL DEFAULT '{}'::jsonb,
    status_code   INTEGER,
    response_body TEXT NOT NULL DEFAULT '',
    success       BOOLEAN NOT NULL DEFAULT FALSE,
    error_message TEXT NOT NULL DEFAULT '',
    delivered_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_webhook_deliveries_hook ON outbound_webhook_deliveries (webhook_id, delivered_at DESC);
"""


def _webhook_events() -> list[dict[str, str]]:
    of_modules = {key: label for m in modules_shown() for key, label in m.webhook_events.items()}
    return [{"key": key, "label": label} for key, label in (of_modules | {"payment.succeeded": "Online Payment Received"}).items()]


_MAX_WEBHOOKS_PER_TENANT = 25


def _validate_webhook_events(raw_events: list[str] | None, *, default_wildcard: bool = False) -> list[str]:
    cleaned = list(dict.fromkeys(str(e).strip() for e in (raw_events or []) if str(e).strip()))
    if not cleaned:
        if default_wildcard:
            return ["*"]
        raise HTTPException(status_code=400, detail="At least one valid webhook event is required")
    if len(cleaned) > 20:
        raise HTTPException(status_code=400, detail="Too many webhook events (max 20)")
    known = {"*", *(e["key"] for e in _webhook_events())}
    invalid = [e for e in cleaned if e not in known]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid webhook event(s): {', '.join(invalid[:5])}")
    return cleaned


def validate_target_url(raw: str) -> str:
    url = (raw or "").strip()
    parsed = urlparse(url)
    allow_http = env_settings.allow_insecure_http_webhooks
    allowed_schemes = ("http", "https") if allow_http else ("https",)
    if parsed.scheme not in allowed_schemes or not parsed.netloc:
        detail = "Webhook URL must start with http:// or https://" if allow_http else "Webhook URL must use https://"
        raise HTTPException(status_code=400, detail=detail)
    try:
        return external_search.validate_public_url(url, resolve_dns=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _mask_secret(secret: str) -> str:
    s = (secret or "").strip()
    if not s:
        return ""
    if len(s) <= 10:
        return "••••"
    return f"{s[:6]}••••{s[-4:]}"


def _row_to_webhook(r) -> dict:
    plain_secret = decrypt_secret(r["secret"])
    return {
        "id": r["id"],
        "name": r["name"],
        "target_url": r["target_url"],
        "has_secret": bool(plain_secret.strip()),
        "secret_preview": _mask_secret(plain_secret),
        "events": r["events"] if isinstance(r["events"], list) else [],
        "enabled": bool(r["enabled"]),
        "created_by": r["created_by"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


def dispatch_webhook_event(event_type: str, data: dict, *, conn: Conn | None = None) -> None:
    """Queue an event for each matching enabled outbound webhook.

    With ``conn`` the messages are saved in the caller's transaction and any error is raised.
    Without it, this is best effort.
    """
    if is_demo_mode():
        return
    if conn is not None:
        _queue_event(conn, event_type, data)
        return
    try:
        with pool.connection() as own:
            _queue_event(own, event_type, data)
    except Exception:
        logger.warning("Could not queue webhook event %s", event_type, exc_info=True)


def _queue_event(conn: Conn, event_type: str, data: dict) -> None:
    rows = conn.execute("SELECT id, name, events FROM outbound_webhooks WHERE enabled = TRUE").fetchall()
    envelope = {
        "event": event_type,
        "timestamp": datetime.now(UTC).isoformat(),
        "tenant": get_current_tenant_slug() or "default",
        "data": data,
    }
    for r in rows:
        webhook_id, name, events = r["id"], r["name"], r["events"]
        wanted = events if isinstance(events, list) else []
        if "*" in wanted or event_type in wanted:
            outbox.enqueue(
                conn,
                "webhook",
                {"webhook_id": webhook_id, "event": event_type, "envelope": envelope},
                label=event_type,
                recipient=name,
                subject=event_type,
                module_id=module_of_event(event_type),
            )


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
            cnt = returned_row(conn.execute("SELECT COUNT(*) FROM outbound_webhooks"))[0]
        return {
            "managed": True,
            "webhook_count": int(cnt or 0),
            "events": _webhook_events(),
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
            "d.success, d.error_message, d.delivered_at, w.name AS webhook_name "
            "FROM outbound_webhook_deliveries d "
            "JOIN outbound_webhooks w ON w.id = d.webhook_id "
            "ORDER BY d.id DESC LIMIT 30"
        ).fetchall()
    return {
        "events": _webhook_events(),
        "webhooks": [_row_to_webhook(r) for r in hooks],
        "recent_deliveries": [row_to_delivery(r) for r in deliveries],
    }


@router.post("/webhooks", status_code=201)
def create_webhook(
    body: WebhookIn,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Creating webhooks")
    url = validate_target_url(body.target_url)
    secret = body.secret.strip() or f"whsec_{secrets.token_hex(16)}"
    events = _validate_webhook_events(body.events, default_wildcard=True)
    with pool.connection() as conn, conn.transaction():
        cnt = returned_row(conn.execute("SELECT COUNT(*) FROM outbound_webhooks"))[0]
        if cnt >= _MAX_WEBHOOKS_PER_TENANT:
            raise HTTPException(
                status_code=429,
                detail=f"Maximum of {_MAX_WEBHOOKS_PER_TENANT} outbound webhooks per organization reached",
            )
        row = returned_row(conn.execute(
            "INSERT INTO outbound_webhooks (name, target_url, secret, events, enabled, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "RETURNING id, name, target_url, secret, events, enabled, created_by, created_at, updated_at",
            (body.name.strip(), url, encrypt_secret(secret), Jsonb(events), body.enabled, admin["username"]),
        ))
    record_audit(admin["username"], "integrations.webhook_create", "outbound_webhook", str(row["id"]), f"Created webhook {body.name.strip()}")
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
    url = validate_target_url(body.target_url) if body.target_url is not None else None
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
    record_audit(admin["username"], "integrations.webhook_delete", "outbound_webhook", str(webhook_id), f"Deleted webhook {row['name']}")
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
        "timestamp": datetime.now(UTC).isoformat(),
        "tenant": get_current_tenant_slug() or "default",
        "data": {"webhook_id": row["id"], "webhook_name": row["name"], "message": "Test delivery from DocketHall"},
    }
    delivery = send_delivery(row["id"], row["target_url"], decrypt_secret(row["secret"]), "webhook.test", envelope)
    record_audit(admin["username"], "integrations.webhook_test", "outbound_webhook", str(webhook_id), f"Tested webhook #{webhook_id} (success={delivery['success']})")
    return delivery
