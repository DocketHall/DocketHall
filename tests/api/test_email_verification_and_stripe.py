# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""PostgreSQL API integration tests for H1 (Stripe mid-checkout & ACH) and H3 (email verification)."""

import hashlib
import hmac
import json
import time
import urllib.parse
import uuid

from app.db import pool


def _sign_stripe_payload(payload_bytes: bytes, secret: str) -> str:
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode("utf-8"), f"{ts}.".encode("utf-8") + payload_bytes, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def test_h3_email_verification_flow_and_swap_protection(admin_client, anon_client, monkeypatch):
    from app import integrations

    sent_messages: list[tuple[list[str], str, str]] = []
    monkeypatch.setenv("APP_BASE_URL", "http://localhost:8080")
    monkeypatch.setattr(
        integrations,
        "send_direct_email",
        lambda to_emails, subject, body, **kw: sent_messages.append((list(to_emails), subject, body)) or True,
    )

    suffix = uuid.uuid4().hex[:8]
    email = f"resident-{suffix}@example.com"
    uname = f"res_{suffix}"

    # Create a municipal bill tied to this email before verification
    bill_res = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "payer_name": "Resident Test",
            "payer_email": email,
            "description": "Parking Citation",
            "amount_due": "$45.00",
        },
    )
    assert bill_res.status_code == 201, bill_res.text

    # Self-register with email -> registration automatically sends verification link
    reg = anon_client.post(
        "/api/register",
        json={"username": uname, "password": "SafePassword!234", "email": email},
    )
    assert reg.status_code == 201, reg.text
    assert len(sent_messages) == 1
    first_body = sent_messages[-1][2]
    first_token = urllib.parse.parse_qs(urllib.parse.urlparse(
        [line.strip() for line in first_body.splitlines() if "verify_email=" in line][0]
    ).query)["verify_email"][0]

    # Before verification: My Account returns the user's own email (not blank!) with email_verified=False,
    # while hiding email-matched bills until verified.
    summary_before = anon_client.get("/api/my-account/summary")
    assert summary_before.status_code == 200, summary_before.text
    sb = summary_before.json()
    assert sb["user"]["email"] == email
    assert sb["user"]["email_verified"] is False
    assert sb["bills"] == []

    # Swap protection: if user changes email to another address, old token for `email` MUST fail!
    other_email = f"other-{suffix}@example.com"
    upd = anon_client.put("/api/my-account/profile", json={"email": other_email})
    assert upd.status_code == 200, upd.text
    assert upd.json()["email"] == other_email
    assert upd.json()["email_verified"] is False

    stale_confirm = anon_client.post("/api/email-verification/confirm", json={"token": first_token})
    assert stale_confirm.status_code == 400

    # Switch back to `email`, request fresh verification link from My Account, and confirm
    upd_back = anon_client.put("/api/my-account/profile", json={"email": email})
    assert upd_back.status_code == 200, upd_back.text

    req_verify = anon_client.post("/api/my-account/verify-email/request")
    assert req_verify.status_code == 200, req_verify.text
    latest_body = sent_messages[-1][2]
    fresh_token = urllib.parse.parse_qs(urllib.parse.urlparse(
        [line.strip() for line in latest_body.splitlines() if "verify_email=" in line][0]
    ).query)["verify_email"][0]

    confirm_ok = anon_client.post("/api/email-verification/confirm", json={"token": fresh_token})
    assert confirm_ok.status_code == 200, confirm_ok.text
    assert confirm_ok.json()["email_verified"] is True

    # Single-use replay rejection
    replay = anon_client.post("/api/email-verification/confirm", json={"token": fresh_token})
    assert replay.status_code == 400

    # After verification: email-matched bill now appears in My Account summary!
    summary_after = anon_client.get("/api/my-account/summary")
    assert summary_after.status_code == 200
    sa = summary_after.json()
    assert sa["user"]["email"] == email
    assert sa["user"]["email_verified"] is True
    assert any(b["id"] == bill_res.json()["id"] for b in sa["bills"])


def test_h1_stripe_mid_checkout_balance_increase_and_async_ach_webhook(admin_client, anon_client, monkeypatch):
    from app.payments import stripe_routes

    wh_secret = "whsec_test_structural_h1"
    monkeypatch.setattr(stripe_routes, "_get_active_stripe_secrets", lambda: ("sk_test_123", wh_secret, "usd"))

    bill_res = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "payer_name": "ACH Payer",
            "description": "Code Citation",
            "amount_due": "$100.00",
        },
    )
    assert bill_res.status_code == 201, bill_res.text
    bill_id = bill_res.json()["id"]

    # Simulate late fee increasing bill from $100.00 to $115.00 after checkout opened for $100.00
    patch_res = admin_client.patch(f"/api/payments/bills/{bill_id}", json={"amount_due": "$115.00"})
    assert patch_res.status_code == 200, patch_res.text

    session_id = f"cs_test_{uuid.uuid4().hex}"
    event_payload = {
        "type": "checkout.session.async_payment_succeeded",
        "data": {
            "object": {
                "id": session_id,
                "currency": "usd",
                "amount_total": 10000,
                "payment_status": "paid",
                "metadata": {
                    "item_type": "bill",
                    "item_id": str(bill_id),
                    "tenant_slug": "default",
                },
            }
        },
    }
    raw = json.dumps(event_payload).encode("utf-8")
    sig = _sign_stripe_payload(raw, wh_secret)

    wh1 = anon_client.post("/api/payments/webhook", content=raw, headers={"stripe-signature": sig})
    assert wh1.status_code == 200, wh1.text

    # Duplicate webhook delivery must be idempotent (200 OK, not 400/409, no double credit)
    wh2 = anon_client.post("/api/payments/webhook", content=raw, headers={"stripe-signature": sig})
    assert wh2.status_code == 200, wh2.text

    with pool.connection() as conn:
        brow = conn.execute(
            "SELECT payment_status, amount_paid FROM municipal_bills WHERE id = %s",
            (bill_id,),
        ).fetchone()
        tx_rows = conn.execute(
            "SELECT amount_cents, payment_ref FROM bill_transactions WHERE bill_id = %s AND kind = 'payment'",
            (bill_id,),
        ).fetchall()
    assert brow == ("partial", "$100.00")
    assert tx_rows == [(10000, session_id)]
