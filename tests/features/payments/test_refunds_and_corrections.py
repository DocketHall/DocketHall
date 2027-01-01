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

"""Refunds and corrections."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import date, timedelta

import pytest
from app.payments import stripe_api
from app.db import pool
from tests.support.questions import agree, question as asked
from tests.support.payments import post_bill, sql


def _create_bill(client, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    return post_bill(client, body)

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

WEBHOOK_SECRET = "whsec_test_billing"

def _get_bill(client, bill_id: int) -> dict:
    with pool.connection() as conn:
        ref = conn.execute("SELECT reference_number FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()[0]
    return next(b for b in client.get("/api/payments/bills", params={"q": ref}).json() if b["id"] == bill_id)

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


def test_partial_payments_refunds_transactions_and_auto_late_fees(admin_client):
    """Test partial payment status, transaction ledger, refunds, and automated late-fee runner."""
    from app.payments import late_fees

    past_due = (date.today() - timedelta(days=10)).isoformat()
    bill = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "utility",
            "payer_name": "Pat Payer",
            "payer_email": "pat@example.com",
            "description": "Water Bill",
            "amount_due": "$100.00",
            "send_email": True,
        },
    )
    assert bill.status_code == 201, bill.text
    bid = bill.json()["id"]
    sql("UPDATE municipal_bills SET due_date = %s WHERE id = %s", past_due, bid)

    # 1. Partial payment sets status to 'partial'
    p1 = admin_client.post(
        f"/api/payments/bills/{bid}/record-payment",
        json={"payment_amount": "40.00", "payment_method": "check", "payment_ref": "CHK-101"},
    )
    assert p1.status_code == 200
    assert p1.json()["payment_status"] == "partial"
    assert p1.json()["amount_paid"] == "$40.00"

    # 2. Automated late fees apply to overdue partial/unpaid bills
    cfg = agree(admin_client, "PUT",
        "/api/payments/automation-settings",
        json={
            "auto_late_fees_enabled": True,
            "grace_days": 5,
            "flat_fee": "$15.00",
            "percent_fee": 0.0,
            "delinquency_notice_days": 7,
            "send_emails": False,
        },
    )
    assert cfg.status_code == 200
    run_res = late_fees.run_daily_late_fees_and_delinquency()
    assert run_res["enabled"] is True
    assert run_res["late_fees_applied"] >= 1

    # 3. Over-refund is rejected (400); valid partial refund updates status and ledger
    bad_ref = agree(admin_client, "POST",
        f"/api/payments/bills/{bid}/refund",
        json={"refund_amount": "90.00", "refund_method": "check"},
    )
    assert bad_ref.status_code == 400

    ok_ref = agree(admin_client, "POST",
        f"/api/payments/bills/{bid}/refund",
        json={"refund_amount": "40.00", "refund_method": "check", "refund_ref": "CHK-202", "reason": "Returned check"},
    )
    assert ok_ref.status_code == 200
    assert ok_ref.json()["payment_status"] == "unpaid"  # a returned check leaves the debt owed
    assert ok_ref.json()["amount_paid"] == "$0.00"

    txns = admin_client.get(f"/api/payments/bills/{bid}/transactions")
    assert txns.status_code == 200
    kinds = [t["kind"] for t in txns.json()]
    assert "payment" in kinds and "refund" in kinds


def test_overpayment_needs_confirmation(admin_client):
    bill = _create_bill(admin_client)
    url = f"/api/payments/bills/{bill['id']}/record-payment"
    assert admin_client.post(url, json={"payment_amount": "40"}).json()["payment_status"] == "partial"
    refused = admin_client.post(url, json={"payment_amount": "100"})
    assert refused.status_code == 409
    assert "$60.00" in refused.json()["detail"]
    ok = agree(admin_client, "POST", url, json={"payment_amount": "100"})
    assert (ok.json()["payment_status"], ok.json()["amount_paid"]) == ("paid", "$140.00")


def test_mark_paid_is_a_real_payment_that_can_be_refunded(admin_client):
    bill = _create_bill(admin_client)
    admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "40"})
    paid = agree(admin_client, "PATCH", f"/api/payments/bills/{bill['id']}", json={"payment_status": "paid"}).json()
    assert paid["amount_paid"] == "$100.00"
    assert _transactions(admin_client, bill["id"]) == [("payment", 4000), ("payment", 6000)]
    assert agree(admin_client, "POST", f"/api/payments/bills/{bill['id']}/refund", json={"refund_amount": "60"}).status_code == 200


def test_reopen_undoes_mark_paid_and_waive(admin_client):
    number = f"OPEN-{_uid()}"
    _create_account(admin_client, number)
    bill = _create_bill(admin_client, bill_type="utility", account_number=number)
    url = f"/api/payments/bills/{bill['id']}"
    assert agree(admin_client, "POST", f"{url}/reopen", reason="Paid by mistake").status_code == 409  # not settled

    agree(admin_client, "PATCH", url, json={"payment_status": "paid"})
    assert _balance(number) == 0.0
    question = asked(admin_client.post(f"{url}/reopen"))
    assert question["reason"] and question["because"] == [
        "The payment of $100.00 recorded by staff will be voided.", "$100.00 will be owed again."]
    reopened = agree(admin_client, "POST", f"{url}/reopen", reason="Wrong bill")
    assert reopened.status_code == 200, reopened.text
    assert (reopened.json()["payment_status"], reopened.json()["paid_at"]) == ("unpaid", None)
    assert _transactions(admin_client, bill["id"]) == [("payment", 10000), ("void", 10000)]
    assert _balance(number) == 100.0

    agree(admin_client, "PATCH", url, json={"payment_status": "waived"})
    assert agree(admin_client, "POST", f"{url}/reopen", reason="Waived in error").json()["payment_status"] == "unpaid"


def test_reopen_works_on_bills_marked_paid_without_a_ledger_entry_but_not_on_online_payments(
    admin_client, anon_client, stripe_on
):
    legacy = _create_bill(admin_client)
    with pool.connection() as conn:
        conn.execute("UPDATE municipal_bills SET payment_status = 'paid', paid_at = now() WHERE id = %s", (legacy["id"],))
    res = agree(admin_client, "POST", f"/api/payments/bills/{legacy['id']}/reopen", reason="Paid by mistake")
    assert res.json()["payment_status"] == "unpaid"

    online = _create_bill(admin_client)
    _send_webhook(anon_client, "bill", online["id"], 10000)
    assert agree(admin_client, "POST", f"/api/payments/bills/{online['id']}/reopen", reason="Paid by mistake").status_code == 409
    assert _get_bill(admin_client, online["id"])["payment_status"] == "paid"


def test_full_refund_reopens_the_debt_unless_staff_cancel_it(admin_client):
    number = f"RFND-{_uid()}"
    _create_account(admin_client, number)
    bill = _create_bill(admin_client, bill_type="utility", account_number=number)
    url = f"/api/payments/bills/{bill['id']}"
    admin_client.post(f"{url}/record-payment", json={"payment_amount": "100"})
    bounced = agree(admin_client, "POST", f"{url}/refund", json={"refund_amount": "100", "reason": "Returned check"})
    assert bounced.json()["payment_status"] == "unpaid"
    assert _balance(number) == 100.0

    admin_client.post(f"{url}/record-payment", json={"payment_amount": "100"})
    partial = agree(admin_client, "POST", f"{url}/refund", json={"refund_amount": "10", "cancel_debt": True})
    assert partial.status_code == 400
    cancelled = agree(admin_client, "POST", f"{url}/refund", json={"refund_amount": "100", "cancel_debt": True})
    assert cancelled.json()["payment_status"] == "refunded"
    assert _balance(number) == 0.0


def test_returning_an_overpayment_leaves_the_bill_paid(admin_client):
    url = f"/api/payments/bills/{_create_bill(admin_client)['id']}"
    agree(admin_client, "POST", f"{url}/record-payment", json={"payment_amount": "120"})
    returned = agree(admin_client, "POST", f"{url}/refund", json={"refund_amount": "20"}).json()
    assert (returned["payment_status"], returned["amount_paid"]) == ("paid", "$100.00")


def test_reopening_a_waived_bill_keeps_what_was_paid_before(admin_client):
    bill = _create_bill(admin_client)
    url = f"/api/payments/bills/{bill['id']}"
    admin_client.post(f"{url}/record-payment", json={"payment_amount": "40"})
    assert agree(admin_client, "PATCH", url, json={"payment_status": "waived"}).status_code == 200
    reopened = agree(admin_client, "POST", f"{url}/reopen", reason="Waived in error").json()
    assert (reopened["payment_status"], reopened["amount_paid"]) == ("partial", "$40.00")
    assert _transactions(admin_client, bill["id"]) == [("payment", 4000)]


def test_reopening_acts_on_the_bill_named(admin_client):
    _create_bill(admin_client)  # an older bill that is not settled
    url = f"/api/payments/bills/{_create_bill(admin_client)['id']}"
    assert admin_client.post(f"{url}/record-payment", json={"payment_amount": "100"}).status_code == 200
    reopened = agree(admin_client, "POST", f"{url}/reopen", reason="Wrong bill")
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["payment_status"] == "unpaid"


def test_a_refund_leaves_every_other_bill_alone(admin_client):
    other, bill = _create_bill(admin_client), _create_bill(admin_client)
    for one in (other, bill):
        admin_client.post(f"/api/payments/bills/{one['id']}/record-payment", json={"payment_amount": "100"})
    res = agree(admin_client, "POST", f"/api/payments/bills/{bill['id']}/refund", json={"refund_amount": "100"})
    assert res.status_code == 200, res.text
    kept = _get_bill(admin_client, other["id"])
    assert (kept["payment_status"], kept["amount_paid"]) == ("paid", "$100.00")


def test_a_refund_of_a_bill_that_does_not_exist_is_refused(admin_client):
    res = agree(admin_client, "POST", "/api/payments/bills/999999/refund", json={"refund_amount": "10"})
    assert res.status_code == 404, res.text


def test_reopening_voids_the_last_payment_and_not_a_later_refund(admin_client):
    bill = _create_bill(admin_client)
    url = f"/api/payments/bills/{bill['id']}"
    agree(admin_client, "POST", f"{url}/record-payment", json={"payment_amount": "120"})
    agree(admin_client, "POST", f"{url}/refund", json={"refund_amount": "20"})
    reopened = agree(admin_client, "POST", f"{url}/reopen", reason="Wrong bill")
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["payment_status"] == "unpaid"
    assert _transactions(admin_client, bill["id"]) == [("payment", 12000), ("refund", 2000), ("void", 10000)]


def test_a_change_that_moves_no_money_leaves_the_account_as_it_was(admin_client):
    number = f"NOTE-{_uid()}"
    _create_account(admin_client, number)
    bill = _create_bill(admin_client, bill_type="utility", account_number=number)

    def touched():
        with pool.connection() as conn:
            return conn.execute("SELECT updated_at FROM utility_accounts WHERE account_number = %s", (number,)).fetchone()[0]

    before = touched()
    res = admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"notes": "Called the customer"})
    assert res.status_code == 200, res.text
    assert touched() == before


def _pay(client, bill, amount):
    res = agree(client, "POST", f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": amount})
    assert res.status_code == 200, res.text


def _reopen(client, bill):
    return agree(client, "POST", f"/api/payments/bills/{bill['id']}/reopen", reason="Wrong bill")


def test_a_bill_is_refunded_by_what_was_paid_on_it_and_not_on_an_older_one(admin_client):
    _create_bill(admin_client)  # older, nothing paid
    bill = _create_bill(admin_client)
    _pay(admin_client, bill, "100")
    res = agree(admin_client, "POST", f"/api/payments/bills/{bill['id']}/refund", json={"refund_amount": "100"})
    assert res.status_code == 200, res.text


def test_a_refund_of_a_bill_with_nothing_paid_says_so(admin_client):
    res = agree(admin_client, "POST", f"/api/payments/bills/{_create_bill(admin_client)['id']}/refund", json={"refund_amount": "10"})
    assert res.status_code == 400 and res.json()["detail"] == "No recorded payments to refund", res.text


def test_reopening_a_bill_that_does_not_exist_is_refused(admin_client):
    assert _reopen(admin_client, {"id": 999999}).status_code == 404


def test_reopening_voids_this_bills_payment_and_leaves_other_bills(admin_client, anon_client, stripe_on):
    bill, online = _create_bill(admin_client), _create_bill(admin_client)
    _pay(admin_client, bill, "100")
    _send_webhook(anon_client, "bill", online["id"], 10000)  # the latest payment of all
    res = _reopen(admin_client, bill)
    assert res.status_code == 200, res.text
    assert (res.json()["payment_status"], res.json()["amount_paid"]) == ("unpaid", "$0.00")
    assert _transactions(admin_client, bill["id"]) == [("payment", 10000), ("void", 10000)]
    assert _get_bill(admin_client, online["id"])["payment_status"] == "paid"


def test_reopening_a_bill_paid_with_no_amount_on_record_writes_no_transaction(admin_client):
    bill = _create_bill(admin_client)
    with pool.connection() as conn:
        conn.execute("UPDATE municipal_bills SET payment_status = 'paid' WHERE id = %s", (bill["id"],))
    assert _reopen(admin_client, bill).status_code == 200
    assert _transactions(admin_client, bill["id"]) == []
    with pool.connection() as conn:
        assert conn.execute("SELECT amount_paid_cents FROM municipal_bills WHERE id = %s", (bill["id"],)).fetchone()[0] is None


def test_a_bill_that_earlier_payments_still_cover_is_not_reopened(admin_client):
    bill = _create_bill(admin_client)
    _pay(admin_client, bill, "60")
    _pay(admin_client, bill, "10")
    # Once a bill could be lowered below what was paid on it.
    sql("UPDATE municipal_bills SET amount_due_cents = 5000, payment_status = 'paid' WHERE id = %s", bill["id"])
    refused = _reopen(admin_client, bill)
    assert refused.status_code == 409 and "Earlier payments" in refused.json()["detail"], refused.text


def _hold_payment(admin, anon) -> None:
    """A payment Stripe took for a bill that had been waived."""
    bill = _create_bill(admin)
    assert agree(admin, "PATCH", f"/api/payments/bills/{bill['id']}", json={"payment_status": "waived"}).status_code == 200
    _send_webhook(anon, "bill", bill["id"], 10000)


def test_settling_one_held_payment_leaves_the_others_waiting(admin_client, anon_client, stripe_on):
    for _ in range(2):
        _hold_payment(admin_client, anon_client)
    first, second = admin_client.get("/api/payments/unapplied").json()
    url = f"/api/payments/unapplied/{first['id']}/resolve"
    missing = admin_client.post(url, json={"action": "apply_to_bill", "reference_number": "NONE-1"})
    assert missing.status_code == 404, missing.text
    assert agree(admin_client, "POST", url, json={"action": "refunded"}).status_code == 200
    assert [p["id"] for p in admin_client.get("/api/payments/unapplied").json()] == [second["id"]]
    bell = admin_client.get("/api/notifications/pending").json()["items"]
    assert [i["key"] for i in bell if i["key"].startswith("payment-unapplied")] == [f"payment-unapplied-{second['id']}"]


def test_reopening_a_bill_locks_and_checks_only_that_bill(admin_client):
    unpaid = _create_bill(admin_client)
    paid = _create_bill(admin_client)
    assert unpaid["id"] < paid["id"]
    _pay(admin_client, paid, "100")

    reopened = _reopen(admin_client, paid)
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["id"] == paid["id"]
    assert reopened.json()["payment_status"] == "unpaid"
