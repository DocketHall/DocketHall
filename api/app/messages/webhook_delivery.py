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

"""Send one webhook delivery and record what happened.

Separate from ``webhooks`` so the outbox, which ``webhooks`` queues into, can send without importing it.
"""
import hashlib
import hmac
import json
import logging
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from psycopg.types.json import Jsonb

from ..db import pool
from ..env import settings as env_settings
from ..other_sites import http_client

logger = logging.getLogger(__name__)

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
    data = envelope.get("data")
    raw_data = data if isinstance(data, dict) else {}
    safe_data = {k: raw_data[k] for k in sorted(_SAFE_DELIVERY_DATA_KEYS) if k in raw_data}
    return {
        "event": envelope.get("event", ""),
        "timestamp": envelope.get("timestamp", ""),
        "tenant": envelope.get("tenant", ""),
        "data": safe_data,
        "data_keys": sorted(str(k) for k in raw_data)[:25],
    }


def is_allowed_scheme(url: str) -> bool:
    allow_http = env_settings.allow_insecure_http_webhooks
    scheme = (urlparse(url).scheme or "").lower()
    return scheme == "https" or (allow_http and scheme == "http")


def row_to_delivery(r) -> dict:
    return {
        "id": r["id"],
        "webhook_id": r["webhook_id"],
        "event_type": r["event_type"],
        "payload": r["payload"] if isinstance(r["payload"], dict) else {},
        "status_code": r["status_code"],
        "response_body": r["response_body"],
        "success": bool(r["success"]),
        "error_message": r["error_message"],
        "delivered_at": r["delivered_at"].isoformat() if r["delivered_at"] else None,
        "webhook_name": r["webhook_name"] if "webhook_name" in r.keys() else "",  # noqa: SIM118 - a Row is a tuple, so `in r` searches the values
    }


def send_delivery(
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
            secret.encode("utf-8"), f"{ts}.".encode() + raw_body, hashlib.sha256
        ).hexdigest()
        headers["X-DocketHall-Signature-V2"] = f"t={ts},v1={ts_sig}"

    status_code: int | None = None
    resp_text = ""
    success = False
    err_msg = ""
    if not is_allowed_scheme(target_url):
        err_msg = "Blocked insecure http:// webhook URL (ALLOW_INSECURE_HTTP_WEBHOOKS is disabled)"
    else:
        req = urllib.request.Request(target_url, data=raw_body, headers=headers, method="POST")
        try:
            with http_client.public_urlopen(http_client.WEBHOOK, req) as resp:
                status_code = int(getattr(resp, "status", 200) or 200)
                resp_text = resp.read(_MAX_DELIVERY_RESP_CHARS).decode("utf-8", errors="replace")
                success = 200 <= status_code < 300
        except urllib.error.HTTPError as exc:
            status_code = int(exc.code)
            try:
                resp_text = exc.read(_MAX_DELIVERY_RESP_CHARS).decode("utf-8", errors="replace")
            except Exception:
                logger.debug("Could not read the answer of a failed delivery", exc_info=True)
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
    return row_to_delivery(row)
