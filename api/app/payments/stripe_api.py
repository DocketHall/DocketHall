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

"""The city's Stripe settings, and requests to Stripe. What is paid for is in ``payments/``."""
import base64
import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from fastapi import HTTPException

from ..other_sites import http_client
from ..credentials.crypto import decrypt_secret
from ..db import pool
from ..integrations.queries import save_provider
from ..integrations import mask_key
from ..registry import get_all_registered_modules
from ..db.rows import Conn

logger = logging.getLogger(__name__)
_MAX_STRIPE_RESP_BYTES = 2 * 1024 * 1024
_MAX_STRIPE_ERR_BYTES = 65536

# Kept by Stripe with a refund the app starts, so that its webhook is not taken for one made in Stripe.
APP_REFUND_METADATA = ("started_in", "dockethall")


# Kept as the saved status once Stripe says the key is not one of its own, until a key it accepts is saved.
KEY_REJECTED = "Stripe rejected the secret key"


class StripeKeyRejected(HTTPException):
    """Stripe does not know the secret key."""


def mark_key_rejected() -> None:
    with pool.connection() as conn:
        save_provider(conn, "stripe", {"last_status": KEY_REJECTED, "validated_at": None})


def key_rejected(conn: Conn) -> bool:
    """Whether Stripe has rejected the saved key, so residents must not be offered card payment."""
    row = conn.execute("SELECT last_status FROM core_integrations WHERE provider = 'stripe'").fetchone()
    return bool(row and row["last_status"] == KEY_REJECTED)


def get_external_payment_url(conn: Conn) -> str:
    row = conn.execute(
        "SELECT config FROM core_integrations WHERE provider = 'stripe'"
    ).fetchone()
    if row and isinstance(row[0], dict):
        ext = str(row[0].get("external_payment_url") or "").strip()
        if ext:
            return ext
    pages = (page_of(conn) for mod in get_all_registered_modules() if (page_of := mod.billing.payment_page))
    return next((page for page in pages if page), "")


def load_stripe_row(conn: Conn) -> dict:
    ext_url = get_external_payment_url(conn)
    row = conn.execute(
        "SELECT enabled, api_key, project_id, config, validated_at, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'stripe'"
    ).fetchone()
    if not row:
        return {
            "provider": "stripe",
            "enabled": False,
            "has_secret_key": False,
            "secret_key_masked": "",
            "publishable_key": "",
            "has_webhook_secret": False,
            "webhook_secret_masked": "",
            "currency": "usd",
            "external_payment_url": ext_url,
            "validated_at": None,
            "last_status": "",
            "updated_by": "",
            "updated_at": None,
        }
    cfg = dict(row["config"]) if isinstance(row["config"], dict) else {}
    sk = decrypt_secret((row["api_key"] or "").strip())
    wh = decrypt_secret((cfg.get("webhook_secret") or "").strip())
    return {
        "provider": "stripe",
        "enabled": bool(row["enabled"]),
        "has_secret_key": bool(sk),
        "secret_key_masked": mask_key(sk),
        "publishable_key": (row["project_id"] or "").strip(),
        "has_webhook_secret": bool(wh),
        "webhook_secret_masked": mask_key(wh),
        "currency": (cfg.get("currency") or "usd").lower(),
        "external_payment_url": ext_url,
        "validated_at": row["validated_at"].isoformat() if row["validated_at"] else None,
        "last_status": row["last_status"] or "",
        "updated_by": row["updated_by"] or "",
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def get_active_stripe_secrets() -> tuple[str, str, str] | None:
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'stripe'"
        ).fetchone()
    if not row or not row["enabled"]:
        return None
    sk = decrypt_secret((row["api_key"] or "").strip())
    if not sk:
        return None
    cfg = dict(row["config"]) if isinstance(row["config"], dict) else {}
    return sk, decrypt_secret((cfg.get("webhook_secret") or "").strip()), (cfg.get("currency") or "usd").lower()


def stripe_request(
    method: str, path: str, secret_key: str, form_data: dict | None = None, idempotency_key: str = ""
) -> dict:
    url = f"https://api.stripe.com{path}"
    auth_b64 = base64.b64encode(f"{secret_key}:".encode()).decode("ascii")
    headers = {
        "Authorization": f"Basic {auth_b64}",
        "User-Agent": "DocketHall-Payments",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    data = None
    if form_data is not None:
        data = urllib.parse.urlencode(form_data).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with http_client.vendor_urlopen(http_client.STRIPE, req) as resp:
            body_bytes = resp.read(_MAX_STRIPE_RESP_BYTES + 1)
            if len(body_bytes) > _MAX_STRIPE_RESP_BYTES:
                raise ValueError("Stripe API response exceeded size limit")
            return json.loads(body_bytes.decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read(_MAX_STRIPE_ERR_BYTES).decode("utf-8", errors="replace")
        try:
            err_msg = (json.loads(raw).get("error") or {}).get("message") or raw
        except (ValueError, AttributeError):
            err_msg = raw
        logger.warning("Stripe API HTTP %s: %s", e.code, str(err_msg)[:240])
        refusal = StripeKeyRejected if e.code == 401 else HTTPException
        raise refusal(status_code=400, detail="Payment provider rejected the request") from e
    except Exception as exc:
        logger.warning("Stripe API request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="Could not reach Stripe") from exc
