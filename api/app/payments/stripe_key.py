"""Asking Stripe whether a secret key works."""

from fastapi import HTTPException

from . import stripe_api
from ..db import pool
from ..integrations.queries import save_provider
from ..saving.writes import NOW


def account_status(secret_key: str) -> str:
    """Ask Stripe whose key this is, which also proves that it works."""
    acct = stripe_api.stripe_request("GET", "/v1/account", secret_key)
    mode = "Live" if secret_key.startswith("sk_live_") else "Test"
    acct_name = (acct.get("settings") or {}).get("dashboard", {}).get("display_name") or acct.get("id") or "Stripe"
    return f"Validated ({mode} mode: {acct_name})"


def confirm_saved_key(secret_key: str) -> bool:
    """Ask Stripe about a key it has never confirmed, before a resident is offered it. False when Stripe rejects it.

    When Stripe cannot be asked, card payment stays offered, as before.
    """
    with pool.connection() as conn:
        unconfirmed = conn.execute(
            "SELECT 1 FROM core_integrations WHERE provider = 'stripe' AND validated_at IS NULL"
        ).fetchone()
    if not unconfirmed:
        return True
    try:
        status = account_status(secret_key)
    except stripe_api.StripeKeyRejected:
        stripe_api.mark_key_rejected()
        return False
    except HTTPException:
        return True
    with pool.connection() as conn:
        save_provider(conn, "stripe", {"validated_at": NOW, "last_status": status})
    return True
