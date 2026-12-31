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

"""Stripe."""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
import threading
import time
import unittest
import uuid
from unittest.mock import MagicMock, patch

import pytest
from app.payments import stripe_api
from app.db import pool
from app.payments import stripe_routes
from pydantic import ValidationError

from tests.support.paths import REPO
from tests.support.questions import agree
from tests.support.rows import row
from tests.support.payments import post_bill


def _sign_stripe_payload(payload_bytes: bytes, secret: str) -> str:
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode("utf-8"), f"{ts}.".encode() + payload_bytes, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"

WEBHOOK_SECRET = "whsec_test_billing"

def _create_bill(client, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    return post_bill(client, body)

@pytest.fixture()
def stripe_on(monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))

def _send_webhook(client, item_type: str, item_id: int, cents: int, session_id: str = "", currency: str = "usd"):
    session_id = session_id or f"cs_test_{uuid.uuid4().hex}"
    raw = json.dumps({
        "type": "checkout.session.completed",
        "data": {"object": {
            "id": session_id, "currency": currency, "amount_total": cents, "payment_status": "paid",
            "metadata": {"item_type": item_type, "item_id": str(item_id), "tenant_slug": "default"},
        }},
    }).encode()
    ts = str(int(time.time()))
    sig = hmac.new(WEBHOOK_SECRET.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    res = client.post("/api/payments/webhook", content=raw, headers={"stripe-signature": f"t={ts},v1={sig}"})
    return session_id, res

def _held(client, session_id: str) -> list[dict]:
    return [p for p in client.get("/api/payments/unapplied").json() if p["session_id"] == session_id]

def _get_bill(client, bill_id: int) -> dict:
    with pool.connection() as conn:
        ref = conn.execute("SELECT reference_number FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()[0]
    return next(b for b in client.get("/api/payments/bills", params={"q": ref}).json() if b["id"] == bill_id)

def _transactions(client, bill_id: int) -> list[tuple[str, int]]:
    rows = client.get(f"/api/payments/bills/{bill_id}/transactions").json()
    return [(t["kind"], t["amount_cents"]) for t in reversed(rows)]

def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

def _create_account(client, number: str, **over) -> dict:
    res = client.post(
        "/api/utilities/accounts",
        json={"account_number": number, "customer_name": "Water Customer", "service_address": f"{number} Main St", **over},
    )
    assert res.status_code == 201, res.text
    return res.json()

def _balance(number: str) -> float:
    with pool.connection() as conn:
        return conn.execute("SELECT previous_balance_cents FROM utility_accounts WHERE account_number = %s", (number,)).fetchone()[0] / 100

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"

class _FakeConnBase:
    """Minimal context-manager connection stub supporting conn.transaction()."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def transaction(self):
        return self


def test_h1_stripe_mid_checkout_balance_increase_and_async_ach_webhook(admin_client, anon_client, monkeypatch):

    wh_secret = "whsec_test_structural_h1"
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_123", wh_secret, "usd"))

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
            "SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s",
            (bill_id,),
        ).fetchone()
        tx_rows = conn.execute(
            "SELECT amount_cents, payment_ref FROM bill_transactions WHERE bill_id = %s AND kind = 'payment'",
            (bill_id,),
        ).fetchall()
    assert brow == ("partial", 10000)
    assert tx_rows == [(10000, session_id)]


@pytest.mark.parametrize("status", ["waived", "paid", "certified_to_tax"])
def test_payment_on_a_settled_bill_is_held_for_staff_exactly_once(admin_client, anon_client, stripe_on, status):
    bill = _create_bill(admin_client)
    with pool.connection() as conn:
        conn.execute("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", (status, bill["id"]))

    session_id, res = _send_webhook(anon_client, "bill", bill["id"], 10000)
    assert res.status_code == 200, res.text
    assert _send_webhook(anon_client, "bill", bill["id"], 10000, session_id)[1].status_code == 200

    held = _held(admin_client, session_id)
    assert [(p["amount_cents"], p["reference_number"]) for p in held] == [(10000, bill["reference_number"])]
    assert status in held[0]["reason"]


def test_payment_for_a_deleted_bill_or_in_another_currency_is_held(admin_client, anon_client, stripe_on):
    gone = _create_bill(admin_client)
    assert agree(admin_client, "DELETE", f"/api/payments/bills/{gone['id']}").status_code == 200
    session_id, res = _send_webhook(anon_client, "bill", gone["id"], 10000)
    assert res.status_code == 200, res.text
    assert len(_held(admin_client, session_id)) == 1

    bill = _create_bill(admin_client)
    session_id, res = _send_webhook(anon_client, "bill", bill["id"], 10000, currency="cad")
    assert res.status_code == 200, res.text
    held = _held(admin_client, session_id)[0]
    assert _get_bill(admin_client, bill["id"])["payment_status"] == "unpaid"
    refused = admin_client.post(
        f"/api/payments/unapplied/{held['id']}/resolve",
        json={"action": "apply_to_bill", "reference_number": bill["reference_number"]},
    )
    assert refused.status_code == 409


def test_payer_confirmation_records_a_payment_that_cannot_be_credited(admin_client, anon_client, stripe_on, monkeypatch):
    bill = _create_bill(admin_client)
    agree(admin_client, "PATCH", f"/api/payments/bills/{bill['id']}", json={"payment_status": "waived"})
    session_id = f"cs_test_{uuid.uuid4().hex}"
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *_a, **_k: {
        "payment_status": "paid", "currency": "usd", "amount_total": 10000,
        "metadata": {"tenant_slug": "default", "item_type": "bill", "item_id": str(bill["id"])},
    })
    for _ in range(2):  # a reload must not fail or record it twice
        res = anon_client.post("/api/payments/verify-session", json={"session_id": session_id})
        assert res.status_code == 200, res.text
        assert (res.json()["paid"], res.json()["credited"]) == (True, False)
        assert res.json()["reference"] == bill["reference_number"]
    assert len(_held(admin_client, session_id)) == 1


def test_the_payer_is_told_when_the_webhook_could_not_credit_their_payment(admin_client, anon_client, stripe_on, monkeypatch):
    bill, owed = _create_bill(admin_client), _create_bill(admin_client)
    agree(admin_client, "PATCH", f"/api/payments/bills/{bill['id']}", json={"payment_status": "waived"})
    session_id, _ = _send_webhook(anon_client, "bill", bill["id"], 10000)
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *_a, **_k: {
        "payment_status": "paid", "currency": "usd", "amount_total": 10000,
        "metadata": {"tenant_slug": "default", "item_type": "bill", "item_id": str(bill["id"])},
    })

    def confirmed():
        res = anon_client.post("/api/payments/verify-session", json={"session_id": session_id})
        assert res.status_code == 200, res.text
        return res.json()["paid"], res.json()["credited"]

    assert confirmed() == (True, False)
    [held] = _held(admin_client, session_id)
    res = agree(admin_client, "POST", f"/api/payments/unapplied/{held['id']}/resolve",
                json={"action": "apply_to_bill", "reference_number": owed["reference_number"]})
    assert res.status_code == 200, res.text
    assert confirmed() == (True, True)


def test_confirmation_after_the_webhook_recorded_a_partial_payment(admin_client, anon_client, stripe_on, monkeypatch):
    bill = _create_bill(admin_client)
    session_id, _ = _send_webhook(anon_client, "bill", bill["id"], 4000)
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *_a, **_k: {
        "payment_status": "paid", "currency": "usd", "amount_total": 4000,
        "metadata": {"tenant_slug": "default", "item_type": "bill", "item_id": str(bill["id"])},
    })
    res = anon_client.post("/api/payments/verify-session", json={"session_id": session_id})
    assert (res.status_code, res.json()["paid"], res.json()["credited"]) == (200, True, True)
    assert _transactions(admin_client, bill["id"]) == [("payment", 4000)]


def test_simultaneous_deliveries_of_one_payment_credit_it_once(admin_client, stripe_on):
    bill = _create_bill(admin_client)
    session_id = f"cs_test_{uuid.uuid4().hex}"
    outcomes: list[str] = []
    start = threading.Barrier(4)

    def deliver():
        start.wait()
        outcomes.append(
            stripe_routes._settle_captured_payment("bill", bill["id"], session_id, 10000, "usd", "usd", source="test")
        )

    threads = [threading.Thread(target=deliver) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["applied", "duplicate", "duplicate", "duplicate"]
    assert _transactions(admin_client, bill["id"]) == [("payment", 10000)]
    assert _held(admin_client, session_id) == []


def test_payment_on_a_rolled_over_statement_credits_the_current_one(admin_client, anon_client, stripe_on):
    number = f"ROLL-{_uid()}"
    acct = _create_account(admin_client, number)
    line = {"account_id": acct["id"], "line_items_override": [{"label": "Water", "amount": "50.00"}]}
    old = agree(admin_client, "POST", "/api/utilities/generate-bill", json=line).json()
    new = agree(admin_client, "POST", "/api/utilities/generate-bill", json=line).json()
    assert new["amount_due"] == "$100.00"

    session_id, res = _send_webhook(anon_client, "bill", old["id"], 5000)
    assert res.status_code == 200, res.text
    current = _get_bill(admin_client, new["id"])
    assert (current["payment_status"], current["amount_paid"]) == ("partial", "$50.00")
    assert _held(admin_client, session_id) == []
    assert _balance(number) == 50.0


def test_underpaid_reservation_payment_is_held(admin_client, anon_client, stripe_on):
    with pool.connection() as conn:
        facility = conn.execute(
            "INSERT INTO reservable_facilities (name) VALUES (%s) RETURNING id", (f"Hall {_uid()}",)
        ).fetchone()
        row = conn.execute(
            "INSERT INTO facility_reservations (facility_id, reservation_number, facility_name, event_date, requester_name, requester_email, "
            "fee_amount_cents, payment_status, status) VALUES (%s, %s, 'Hall', CURRENT_DATE, 'Pat', 'pat@example.com', 8000, 'unpaid', 'approved') "
            "RETURNING id",
            (facility[0], f"RES-{_uid()}"),
        ).fetchone()
    session_id, res = _send_webhook(anon_client, "reservation", row[0], 5000)
    assert res.status_code == 200, res.text
    assert [p["amount_cents"] for p in _held(admin_client, session_id)] == [5000]


def test_staff_can_apply_a_held_payment_once(admin_client, anon_client, applicant_client, stripe_on):
    waived = _create_bill(admin_client)
    agree(admin_client, "PATCH", f"/api/payments/bills/{waived['id']}", json={"payment_status": "waived"})
    session_id, _ = _send_webhook(anon_client, "bill", waived["id"], 10000)
    held = _held(admin_client, session_id)[0]
    url = f"/api/payments/unapplied/{held['id']}/resolve"
    target = _create_bill(admin_client)
    body = {"action": "apply_to_bill", "reference_number": target["reference_number"].lower()}

    assert applicant_client.get("/api/payments/unapplied").status_code == 403
    assert applicant_client.post(url, json=body).status_code == 403
    assert admin_client.post(url, json={"action": "other"}).status_code == 400
    assert agree(admin_client, "POST", url, json=body).status_code == 200
    assert admin_client.post(url, json=body).status_code == 409
    assert _get_bill(admin_client, target["id"])["payment_status"] == "paid"
    assert _held(admin_client, session_id) == []


def test_stripe_cannot_be_enabled_without_a_webhook_secret(admin_client, monkeypatch):
    with pool.connection() as conn:
        before = conn.execute("SELECT * FROM core_integrations WHERE provider = 'stripe'").fetchone()
        conn.execute("DELETE FROM core_integrations WHERE provider = 'stripe'")
    try:
        keys = {"secret_key": "sk_test_abc", "validate_key": False, "enabled": True}
        res = admin_client.put("/api/payments/admin/stripe", json=keys)
        assert res.status_code == 400
        assert "Webhook Signing Secret" in res.json()["detail"]
        ok = admin_client.put("/api/payments/admin/stripe", json={**keys, "webhook_secret": "whsec_abc"})
        assert ok.status_code == 200, ok.text
        assert ok.json()["enabled"] is True
        cleared = admin_client.put("/api/payments/admin/stripe", json={"webhook_secret": ""})
        assert cleared.status_code == 400
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM core_integrations WHERE provider = 'stripe'")
        assert before is None


def test_the_public_needs_the_second_detail_to_pay_a_license_bill(admin_client, anon_client, monkeypatch):

    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_123", "pk_test_123", "usd"))
    ref = f"LIC-SEC-{uuid.uuid4().hex[:6].upper()}"
    created = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "license",
            "reference_number": ref,
            "account_number": "LIC-1",
            "amount_due": "$50.00",
            "due_date": "2099-12-31",
        },
    )
    assert created.status_code == 201, created.text
    bill_id = created.json()["id"]

    res = anon_client.post(
        "/api/payments/checkout",
        json={"item_type": "bill", "item_id": bill_id, "reference_number": ref},
    )
    assert res.status_code == 404
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *a, **k: {"id": "cs_test_1", "url": "https://checkout.stripe.com/c/1"})
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    res = anon_client.post(
        "/api/payments/checkout",
        json={"item_type": "bill", "item_id": bill_id, "reference_number": ref, "verify": "LIC-1"},
    )
    assert res.status_code == 200, res.text
    # With no bill service on the home page there is no Pay Bills page, so nothing is paid from it.
    with pool.connection() as conn:
        conn.execute("UPDATE site_settings SET home_hidden_cards = to_jsonb(ARRAY['utilities', 'citations']) WHERE id = 1")
    res = anon_client.post(
        "/api/payments/checkout",
        json={"item_type": "bill", "item_id": bill_id, "reference_number": ref, "verify": "LIC-1"},
    )
    assert res.status_code == 404


def test_stripe_checkout_rejects_spoofed_host_when_app_base_url_unset(anon_client, monkeypatch):

    monkeypatch.delenv("APP_BASE_URL", raising=False)
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_123", "whsec_123", "usd"))

    res = anon_client.post(
        "/api/payments/checkout",
        json={"item_type": "bill", "item_id": 1, "reference_number": "REF-1"},
        headers={"Host": "evil.attacker.example", "Origin": "https://evil.attacker.example"},
    )
    assert res.status_code == 400, res.text
    assert "APP_BASE_URL" in res.text


def test_stripe_webhook_rejects_unknown_tenant_slug_with_404(anon_client, monkeypatch):
    monkeypatch.setenv("MULTI_TENANT", "true")
    res = anon_client.post(
        "/api/payments/webhook",
        json={
            "type": "checkout.session.completed",
            "data": {"object": {"metadata": {"tenant_slug": "nonexistent_city_xyz"}}},
        },
    )
    assert res.status_code == 404, res.text


def test_stripe_request_redacts_internal_exception(monkeypatch):
    import urllib.request

    import pytest
    from app.payments import stripe_api
    from fastapi import HTTPException

    def boom(*_args, **_kwargs):
        raise RuntimeError("internal-socket-detail-secret")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(HTTPException) as exc_info:
        stripe_api.stripe_request("GET", "/v1/balance", "sk_test_dummy")
    assert exc_info.value.status_code == 502
    assert "internal-socket-detail-secret" not in str(exc_info.value.detail)


class StripeTests(unittest.TestCase):
    def test_stripe_sig_checks_all_v1_signatures(self):
        import hashlib
        import hmac
        import time

        from app.payments.stripe_routes import _verify_stripe_sig

        ts = str(int(time.time()))
        payload = b'{"id":"evt_1"}'
        secret = "whsec_test_123"
        good_sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
        header = f"t={ts},v1=0000deadbeef,v1={good_sig}"
        self.assertTrue(_verify_stripe_sig(payload, header, secret))
        self.assertFalse(_verify_stripe_sig(payload, f"t={ts},v1=0000deadbeef", secret))

    def test_bill_and_stripe_and_tenant_models_bounds_and_email_validation(self):
        from app.payments.bills import BillIn, BillPatchIn, RecordPaymentIn
        from app.payments.late_fees import LateFeeIn
        from app.payments.refunds import RefundIn
        from app.payments.stripe_routes import CheckoutIn, StripeConfigIn, VerifySessionIn
        from app.tenancy import TenantCreateIn, TenantUpdateIn

        # Valid optional emails
        self.assertEqual(BillIn(payer_email="resident@example.org").payer_email, "resident@example.org")
        self.assertEqual(BillIn(payer_email="").payer_email, "")
        self.assertIsNone(BillPatchIn().payer_email)

        # Invalid emails rejected
        for bad in ("not-an-email", "a@b.com, c@d.com", "a@b.com\r\nBcc: x@y.com"):
            with self.assertRaises(ValidationError):
                BillIn(payer_email=bad)
            with self.assertRaises(ValidationError):
                BillPatchIn(payer_email=bad)

        # LateFeeIn bounds
        self.assertEqual(LateFeeIn(bill_type="citation", percent_fee=50.0).percent_fee, 50.0)
        with self.assertRaises(ValidationError):
            LateFeeIn(bill_type="citation", percent_fee=50.1)
        with self.assertRaises(ValidationError):
            LateFeeIn(bill_type="citation", percent_fee=-1.0)
        with self.assertRaises(ValidationError):
            LateFeeIn(bill_type="citation", flat_fee="1" * 33)

        # BillIn / BillPatchIn / RecordPaymentIn / RefundIn bounds
        with self.assertRaises(ValidationError):
            BillIn(notes="x" * 2001)
        with self.assertRaises(ValidationError):
            BillIn(line_items=[{"label": "x"}] * 101)
        with self.assertRaises(ValidationError):
            BillPatchIn(dispute_notes="x" * 5001)
        with self.assertRaises(ValidationError):
            RecordPaymentIn(payment_amount="1" * 33)
        with self.assertRaises(ValidationError):
            RefundIn(refund_amount="10.00", reason="A test run" * 501)

        # Stripe models bounds
        with self.assertRaises(ValidationError):
            StripeConfigIn(external_payment_url="https://example.com/" + "a" * 500)
        with self.assertRaises(ValidationError):
            CheckoutIn(item_type="bill", item_id=1, reference_number="R" * 65)
        with self.assertRaises(ValidationError):
            VerifySessionIn(session_id="s" * 257)

        # Tenancy models bounds
        with self.assertRaises(ValidationError):
            TenantCreateIn(slug="okslug", display_name="d" * 161)
        with self.assertRaises(ValidationError):
            TenantUpdateIn(custom_domain="a" * 254)

    def test_is_verified_owner_requires_verified_matching_email(self):
        from app.registry.payable import is_verified_owner

        self.assertFalse(is_verified_owner(None, "alice@example.com"))
        self.assertFalse(is_verified_owner({"email": "alice@example.com", "email_verified": False}, "alice@example.com"))
        self.assertFalse(is_verified_owner({"email": "alice@example.com", "email_verified": True}, "bob@example.com"))
        self.assertFalse(is_verified_owner({"email": "", "email_verified": True}, ""))
        self.assertTrue(is_verified_owner({"email": "Alice@Example.com", "email_verified": True}, "alice@example.com"))

    def test_compute_balance_checkout_and_settlement_with_partial_payment_and_waiver(self):  # noqa: C901
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules import register_builtin_modules
        from app.payments import stripe_routes as sr
        from app.modules.permits.fees import online_payments as permit_payments

        register_builtin_modules()

        # Fee $200.00, partial payment $50.00, partial waiver $25.00 => remaining $125.00 (12500 cents)
        ledger_rows = [
            row(entry_type="fee", amount_cents=20000, status="unpaid"),
            row(entry_type="payment", amount_cents=5000, status="paid"),
            row(entry_type="waiver", amount_cents=2500, status="waived"),
        ]

        class _LedgerConn(_FakeConnBase):
            def __init__(self, entries):
                self.entries = entries
                self.inserted_payments: list[tuple] = []

            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "SELECT entry_type, amount_cents, status FROM permit_fee_entries" in s:
                    res.fetchall.return_value = self.entries
                elif "SELECT id, permit_number, permit_type_name" in s:
                    res.fetchone.return_value = row(
                        id=1, permit_number="PRM-2026-0001", permit_type_name="Building", permit_use_name="Deck",
                        fee_amount_cents=20000, payment_status="unpaid", applicant_user_id=7, status="approved",
                    )
                elif "SELECT fee_amount_cents FROM permits" in s and "FOR UPDATE" in s:
                    res.fetchone.return_value = row(fee_amount_cents=20000)
                elif "AS has_fee_entry" in s:
                    res.fetchone.return_value = row(has_fee_entry=any(e["entry_type"] == "fee" for e in self.entries))
                elif "UPDATE permits SET payment_status = 'paid'" in s:
                    res.fetchone.return_value = ("PRM-2026-0001",)
                elif "INSERT INTO permit_fee_entries" in s:
                    self.inserted_payments.append(params)
                return res

        conn = _LedgerConn(ledger_rows)
        self.assertEqual(permit_payments.permit_balance_cents(conn, 1, 20000), 12500)

        # The quoted fee counts when no fee entries exist
        empty_conn = _LedgerConn([])
        self.assertEqual(permit_payments.permit_balance_cents(empty_conn, 1, 15000), 15000)

        # create_checkout_session sends unit_amount = "12500"
        fake_pool = MagicMock()
        fake_pool.connection.return_value = conn
        stripe_mock = MagicMock(return_value={"url": "/mock-checkout", "id": "cs_test_123"})
        user = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}

        with (
            patch.object(sr, "require_not_demo_mode"),
            patch.object(sr, "current_user", return_value=user),
            patch.object(stripe_api, "get_active_stripe_secrets", return_value=("sk_test_123", "whsec_1", "usd")),
            patch.object(sr, "get_app_base_url", return_value="http://localhost:8000"),
            patch.object(permit_payments, "is_module_enabled", return_value=True),
            patch.object(sr, "pool", fake_pool),
            patch.object(stripe_api, "stripe_request", stripe_mock),
        ):
            out = sr.create_checkout_session(sr.CheckoutIn(item_type="permit", item_id=1), MagicMock())
        self.assertEqual(out["session_id"], "cs_test_123")
        form_data = stripe_mock.call_args.kwargs["form_data"]
        self.assertEqual(form_data["line_items[0][price_data][unit_amount]"], "12500")

        # _mark_item_paid records the 12500-cent Stripe payment entry in permit_fee_entries
        with patch("app.modules.permits.status.changes.maybe_auto_issue_permit"):
            changed = sr._mark_item_paid(conn, "permit", 1, "cs_test_123")
        self.assertTrue(changed)
        self.assertEqual(len(conn.inserted_payments), 1)
        self.assertEqual(conn.inserted_payments[0], (1, 12500, "cs_test_123", "stripe"))

    def test_mark_item_paid_rejects_underpayment_for_reservation_and_program_registration(self):
        from app.modules import register_builtin_modules
        from app.payments import stripe_routes
        from fastapi import HTTPException

        register_builtin_modules()

        for item_type in ("reservation", "program_registration"):
            conn = MagicMock()
            conn.execute.return_value.fetchone.return_value = row(fee_amount_cents=5000, deposit_amount_cents=0)
            with self.assertRaises(HTTPException) as ctx:
                stripe_routes._mark_item_paid(
                    conn,
                    item_type,
                    123,
                    "pi_test_123",
                    paid_amount_cents=2500,
                )
            self.assertEqual(ctx.exception.status_code, 400)


def test_nothing_is_named_for_a_payment_that_was_not_made(admin_client, anon_client, stripe_on, monkeypatch):
    bill = _create_bill(admin_client)
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *_a, **_k: {
        "payment_status": "unpaid", "currency": "usd", "amount_total": 10000,
        "metadata": {"tenant_slug": "default", "item_type": "bill", "item_id": str(bill["id"])},
    })
    res = anon_client.post("/api/payments/verify-session", json={"session_id": f"cs_test_{uuid.uuid4().hex}"})
    assert (res.json()["paid"], res.json()["reference"]) == (False, "")
