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
import logging
import ssl

import stripe

from ..credentials.crypto import decrypt_secret
from ..db import pool
from ..integrations.queries import save_provider
from ..integrations import mask_key
from ..refusals import OutsideFailure, Refusal
from ..registry import get_all_registered_modules
from ..db.rows import Conn

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 12
# How old a webhook may be, against somebody who sends a copy of an earlier one.
_WEBHOOK_SECONDS = 300
# Nothing about this server is sent along.
stripe.enable_telemetry = False
# As every other request of the app does; without it, the certificates that come with the library are trusted.
stripe.ca_bundle_path = ssl.get_default_verify_paths().cafile or stripe.ca_bundle_path

# Kept by Stripe with a refund the app starts, so that its webhook is not taken for one made in Stripe.
APP_REFUND_METADATA = ("started_in", "dockethall")


# Kept as the saved status once Stripe says the key is not one of its own, until a key it accepts is saved.
KEY_REJECTED = "Stripe rejected the secret key"


class StripeKeyRejected(Refusal):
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
    """What Stripe answers. Its library sends the request again when the connection fails, with a key against doing it twice."""
    client = stripe.StripeClient(
        secret_key, max_network_retries=1, http_client=stripe.RequestsClient(timeout=_TIMEOUT_SECONDS),
    )
    options = {"idempotency_key": idempotency_key} if idempotency_key else {}
    try:
        answer = client.raw_request(method.lower(), path, **(form_data or {}), **options)
    except stripe.StripeError as exc:
        logger.warning("Stripe API %s (HTTP %s): %s", type(exc).__name__, exc.http_status, str(exc.user_message)[:240])
        if exc.http_status is None or exc.http_status >= 500:
            raise OutsideFailure("Could not reach Stripe") from exc
        refusal = StripeKeyRejected if exc.http_status == 401 else Refusal
        raise refusal("Payment provider rejected the request") from exc
    except Exception as exc:
        logger.warning("Stripe API request failed", exc_info=True)
        raise OutsideFailure("Could not reach Stripe") from exc
    return answer.data


def is_from_stripe(payload: bytes, signature: str, webhook_secret: str) -> bool:
    try:
        return stripe.WebhookSignature.verify_header(payload, signature, webhook_secret, tolerance=_WEBHOOK_SECONDS)
    except (stripe.SignatureVerificationError, UnicodeDecodeError, TypeError):  # TypeError: letters no signature has
        return False
