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

"""Billing: payments are never lost, late fees are charged once and only where due, and totals add up."""

import hashlib
import hmac
import json
import threading
import time
import uuid
from datetime import date, timedelta

import pytest

from app import payments, utilities
from app.db import pool
from app.payments import bills as bills_mod
from app.payments import schema as payments_schema
from app.payments import stripe_routes

WEBHOOK_SECRET = "whsec_test_billing"


def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()


def _days_ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def _create_bill(client, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    res = client.post("/api/payments/bills", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _get_bill(client, bill_id: int) -> dict:
    with pool.connection() as conn:
        ref = conn.execute("SELECT reference_number FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()[0]
    return next(b for b in client.get("/api/payments/bills", params={"q": ref}).json() if b["id"] == bill_id)


def _transactions(client, bill_id: int) -> list[tuple[str, int]]:
    rows = client.get(f"/api/payments/bills/{bill_id}/transactions").json()
    return [(t["kind"], t["amount_cents"]) for t in reversed(rows)]


def _create_account(client, number: str, **over) -> dict:
    res = client.post(
        "/api/utilities/accounts",
        json={"account_number": number, "customer_name": "Water Customer", "service_address": f"{number} Main St", **over},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _balance(number: str) -> float:
    with pool.connection() as conn:
        return float(
            conn.execute("SELECT previous_balance FROM utility_accounts WHERE account_number = %s", (number,)).fetchone()[0]
        )


@pytest.fixture()
def stripe_on(monkeypatch):
    monkeypatch.setattr(stripe_routes, "_get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))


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


# ---------------------------------------------------------------- captured online payments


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
    assert admin_client.delete(f"/api/payments/bills/{gone['id']}").status_code == 200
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
    admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"payment_status": "waived"})
    session_id = f"cs_test_{uuid.uuid4().hex}"
    monkeypatch.setattr(stripe_routes, "_stripe_request", lambda *_a, **_k: {
        "payment_status": "paid", "currency": "usd", "amount_total": 10000,
        "metadata": {"tenant_slug": "default", "item_type": "bill", "item_id": str(bill["id"])},
    })
    for _ in range(2):  # a reload must not fail or record it twice
        res = anon_client.post("/api/payments/verify-session", json={"session_id": session_id})
        assert res.status_code == 200, res.text
        assert res.json()["paid"] is True
    assert len(_held(admin_client, session_id)) == 1


def test_confirmation_after_the_webhook_recorded_a_partial_payment(admin_client, anon_client, stripe_on, monkeypatch):
    bill = _create_bill(admin_client)
    session_id, _ = _send_webhook(anon_client, "bill", bill["id"], 4000)
    monkeypatch.setattr(stripe_routes, "_stripe_request", lambda *_a, **_k: {
        "payment_status": "paid", "currency": "usd", "amount_total": 4000,
        "metadata": {"tenant_slug": "default", "item_type": "bill", "item_id": str(bill["id"])},
    })
    res = anon_client.post("/api/payments/verify-session", json={"session_id": session_id})
    assert (res.status_code, res.json()["paid"]) == (200, True)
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
    old = admin_client.post("/api/utilities/generate-bill", json=line).json()
    new = admin_client.post("/api/utilities/generate-bill", json=line).json()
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
            "fee_amount, payment_status, status) VALUES (%s, %s, 'Hall', CURRENT_DATE, 'Pat', 'pat@example.com', '$80.00', 'unpaid', 'approved') "
            "RETURNING id",
            (facility[0], f"RES-{_uid()}"),
        ).fetchone()
    session_id, res = _send_webhook(anon_client, "reservation", row[0], 5000)
    assert res.status_code == 200, res.text
    assert [p["amount_cents"] for p in _held(admin_client, session_id)] == [5000]


def test_staff_can_apply_a_held_payment_once(admin_client, anon_client, applicant_client, stripe_on):
    waived = _create_bill(admin_client)
    admin_client.patch(f"/api/payments/bills/{waived['id']}", json={"payment_status": "waived"})
    session_id, _ = _send_webhook(anon_client, "bill", waived["id"], 10000)
    held = _held(admin_client, session_id)[0]
    url = f"/api/payments/unapplied/{held['id']}/resolve"
    target = _create_bill(admin_client)
    body = {"action": "apply_to_bill", "reference_number": target["reference_number"].lower()}

    assert applicant_client.get("/api/payments/unapplied").status_code == 403
    assert applicant_client.post(url, json=body).status_code == 403
    assert admin_client.post(url, json={"action": "other"}).status_code == 400
    assert admin_client.post(url, json=body).status_code == 200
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


# ---------------------------------------------------------------- due dates and late fees


def test_us_style_due_dates_are_normalised_and_get_late_fees(admin_client):
    number = f"CSV-{_uid()}"
    overdue = date.today() - timedelta(days=40)
    csv_text = (
        "account_number,customer_name,due_date,previous_balance\n"
        f"{number}-A,Ann Able,{overdue:%m/%d/%Y},100.00\n"
        f"{number}-B,Bob Baker,{overdue.month}/{overdue.day}/{overdue:%y},100.00\n"
        f"{number}-C,Cy Cole,13/45/2026,100.00\n"
    )
    res = admin_client.post("/api/utilities/import-csv", files={"file": ("u.csv", csv_text, "text/csv")})
    assert res.status_code == 201, res.text
    data = res.json()
    assert [b["due_date"] for b in data["bills"]] == [overdue.isoformat()] * 2
    assert [(e["row"], e["account_number"]) for e in data["errors"]] == [(4, f"{number}-C")]

    assert admin_client.post("/api/utilities/apply-late-fees?send_emails=false").status_code == 200
    assert all(_get_bill(admin_client, b["id"])["late_fee_applied"] for b in data["bills"])


def test_generate_bill_rejects_an_unreadable_due_date(admin_client):
    acct = _create_account(admin_client, f"GEN-{_uid()}")
    body = {"account_id": acct["id"], "line_items_override": [{"label": "Water", "amount": "20.00"}]}
    assert admin_client.post("/api/utilities/generate-bill", json={**body, "due_date": "soon"}).status_code == 400
    res = admin_client.post("/api/utilities/generate-bill", json={**body, "due_date": "1/5/2027"})
    assert res.json()["due_date"] == "2027-01-05"


def test_csv_template_uses_dates_that_the_import_accepts(admin_client):
    template = admin_client.get("/api/utilities/csv-template").text
    assert "2027-01-05" in template
    assert "01/05/2027" not in template


def test_existing_bills_with_us_style_due_dates_are_repaired(admin_client):
    good, bad = _create_bill(admin_client), _create_bill(admin_client)
    with pool.connection() as conn:
        conn.execute("UPDATE municipal_bills SET due_date = '1/5/2027' WHERE id = %s", (good["id"],))
        conn.execute("UPDATE municipal_bills SET due_date = '13/45/2027' WHERE id = %s", (bad["id"],))
        payments_schema._backfill_due_dates(conn)
    assert _get_bill(admin_client, good["id"])["due_date"] == "2027-01-05"
    assert _get_bill(admin_client, bad["id"])["due_date"] == "13/45/2027"


def test_late_fees_charge_only_the_requested_bill_type_and_can_be_previewed(admin_client):
    due = _days_ago(5)
    citation = _create_bill(admin_client, due_date=due)
    others = [_create_bill(admin_client, bill_type=t, due_date=due) for t in ("utility", "license", "misc")]
    url = "/api/payments/bills/apply-late-fees"

    assert admin_client.post(url, json={"flat_fee": "10.00"}).status_code == 422

    preview = admin_client.post(url, json={"bill_type": "citation", "flat_fee": "10.00", "dry_run": True}).json()
    assert preview["applied"] >= 1
    assert preview["fee_total_cents"] == preview["applied"] * 1000
    assert _get_bill(admin_client, citation["id"])["amount_due"] == "$100.00"

    applied = admin_client.post(url, json={"bill_type": "citation", "flat_fee": "10.00"}).json()
    assert applied["applied"] == preview["applied"]
    assert _get_bill(admin_client, citation["id"])["amount_due"] == "$110.00"
    assert {_get_bill(admin_client, b["id"])["amount_due"] for b in others} == {"$100.00"}


def test_contested_citations_get_no_late_fee_or_overdue_notice(admin_client, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr("app.integrations.send_direct_email", lambda _to, subject, *_a, **_k: sent.append(subject))
    monkeypatch.setattr(bills_mod, "is_module_enabled", lambda _m: True)
    due = _days_ago(60)
    contested = _create_bill(admin_client, due_date=due, payer_email="a@example.com")
    plain = _create_bill(admin_client, due_date=due, payer_email="b@example.com")
    admin_client.patch(f"/api/payments/bills/{contested['id']}", json={"dispute_status": "contested"})
    cfg = {"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00", "delinquency_notice_days": 7, "send_emails": True}
    assert admin_client.put("/api/payments/automation-settings", json=cfg).status_code == 200
    try:
        payments.run_daily_late_fees_and_delinquency()
        assert not any(contested["reference_number"] in s for s in sent)
        assert _get_bill(admin_client, contested["id"])["amount_due"] == "$100.00"
        assert _get_bill(admin_client, plain["id"])["amount_due"] == "$115.00"

        def reminders():
            return sum("Delinquency" in s and plain["reference_number"] in s for s in sent)

        assert reminders() == 1
        with pool.connection() as conn:
            for days, expected in ((1, 1), (bills_mod.DELINQUENCY_NOTICE_REPEAT_DAYS, 2)):
                conn.execute(
                    "UPDATE municipal_bills SET statement_meta = statement_meta || jsonb_build_object('last_delinquency_notice_date', %s::text) WHERE id = %s",
                    (_days_ago(days + (days > 1)), plain["id"]),
                )
                conn.commit()
                payments.run_daily_late_fees_and_delinquency()
                assert reminders() == expected
    finally:
        admin_client.put("/api/payments/automation-settings", json={**cfg, "auto_late_fees_enabled": False})


def test_flat_plus_percentage_late_fee_is_kept_and_charged(admin_client):
    before = admin_client.get("/api/utilities/settings").json()
    try:
        saved = admin_client.put(
            "/api/utilities/settings",
            json={"late_fee_mode": "both", "late_fee_flat": 15, "late_penalty_pct": 5, "late_fee_grace_days": 0},
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["late_fee_mode"] == "both"
        assert saved.json()["water_rate_per_unit"] == before["water_rate_per_unit"]  # omitted fields are kept
        assert admin_client.put("/api/utilities/settings", json={"late_fee_mode": "weekly"}).status_code == 422

        acct = _create_account(admin_client, f"BOTH-{_uid()}")
        bill = admin_client.post(
            "/api/utilities/generate-bill",
            json={"account_id": acct["id"], "due_date": _days_ago(3), "line_items_override": [{"label": "Water", "amount": "100.00"}]},
        ).json()
        assert bill["statement_meta"]["after_due_date_amount"] == "$120.00"
        preview = admin_client.post("/api/utilities/apply-late-fees?dry_run=true").json()
        assert preview["applied"] >= 1
        assert _get_bill(admin_client, bill["id"])["amount_due"] == "$100.00"
        admin_client.post("/api/utilities/apply-late-fees?send_emails=false")
        assert _get_bill(admin_client, bill["id"])["amount_due"] == "$120.00"
    finally:
        admin_client.put("/api/utilities/settings", json=before)


# ---------------------------------------------------------------- recording, refunding and reopening


def test_overpayment_needs_confirmation(admin_client):
    bill = _create_bill(admin_client)
    url = f"/api/payments/bills/{bill['id']}/record-payment"
    assert admin_client.post(url, json={"payment_amount": "40"}).json()["payment_status"] == "partial"
    refused = admin_client.post(url, json={"payment_amount": "100"})
    assert refused.status_code == 409
    assert "$60.00" in refused.json()["detail"]
    ok = admin_client.post(url, json={"payment_amount": "100", "allow_overpayment": True})
    assert (ok.json()["payment_status"], ok.json()["amount_paid"]) == ("paid", "$140.00")


def test_mark_paid_is_a_real_payment_that_can_be_refunded(admin_client):
    bill = _create_bill(admin_client)
    admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "40"})
    paid = admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"payment_status": "paid"}).json()
    assert paid["amount_paid"] == "$100.00"
    assert _transactions(admin_client, bill["id"]) == [("payment", 4000), ("payment", 6000)]
    assert admin_client.post(f"/api/payments/bills/{bill['id']}/refund", json={"refund_amount": "60"}).status_code == 200


def test_reopen_undoes_mark_paid_and_waive(admin_client):
    number = f"OPEN-{_uid()}"
    _create_account(admin_client, number)
    bill = _create_bill(admin_client, bill_type="utility", account_number=number)
    url = f"/api/payments/bills/{bill['id']}"
    assert admin_client.post(f"{url}/reopen", json={"reason": "x"}).status_code == 409  # not settled

    admin_client.patch(url, json={"payment_status": "paid"})
    assert _balance(number) == 0.0
    assert admin_client.post(f"{url}/reopen", json={"reason": " "}).status_code == 422
    reopened = admin_client.post(f"{url}/reopen", json={"reason": "Wrong bill"})
    assert reopened.status_code == 200, reopened.text
    assert (reopened.json()["payment_status"], reopened.json()["paid_at"]) == ("unpaid", None)
    assert _transactions(admin_client, bill["id"]) == [("payment", 10000), ("void", 10000)]
    assert _balance(number) == 100.0

    admin_client.patch(url, json={"payment_status": "waived"})
    assert admin_client.post(f"{url}/reopen", json={"reason": "Waived in error"}).json()["payment_status"] == "unpaid"


def test_reopen_works_on_bills_marked_paid_without_a_ledger_entry_but_not_on_online_payments(
    admin_client, anon_client, stripe_on
):
    legacy = _create_bill(admin_client)
    with pool.connection() as conn:
        conn.execute("UPDATE municipal_bills SET payment_status = 'paid', paid_at = now() WHERE id = %s", (legacy["id"],))
    res = admin_client.post(f"/api/payments/bills/{legacy['id']}/reopen", json={"reason": "Mistake"})
    assert res.json()["payment_status"] == "unpaid"

    online = _create_bill(admin_client)
    _send_webhook(anon_client, "bill", online["id"], 10000)
    assert admin_client.post(f"/api/payments/bills/{online['id']}/reopen", json={"reason": "Mistake"}).status_code == 409
    assert _get_bill(admin_client, online["id"])["payment_status"] == "paid"


def test_full_refund_reopens_the_debt_unless_staff_cancel_it(admin_client):
    number = f"RFND-{_uid()}"
    _create_account(admin_client, number)
    bill = _create_bill(admin_client, bill_type="utility", account_number=number)
    url = f"/api/payments/bills/{bill['id']}"
    admin_client.post(f"{url}/record-payment", json={"payment_amount": "100"})
    bounced = admin_client.post(f"{url}/refund", json={"refund_amount": "100", "reason": "Returned check"})
    assert bounced.json()["payment_status"] == "unpaid"
    assert _balance(number) == 100.0

    admin_client.post(f"{url}/record-payment", json={"payment_amount": "100"})
    partial = admin_client.post(f"{url}/refund", json={"refund_amount": "10", "cancel_debt": True})
    assert partial.status_code == 400
    cancelled = admin_client.post(f"{url}/refund", json={"refund_amount": "100", "cancel_debt": True})
    assert cancelled.json()["payment_status"] == "refunded"
    assert _balance(number) == 0.0


# ---------------------------------------------------------------- utility balances


def test_manual_utility_charge_is_carried_into_the_next_statement(admin_client):
    number = f"MAN-{_uid()}"
    acct = _create_account(admin_client, number, previous_balance=75.0)
    _create_bill(admin_client, bill_type="utility", account_number=number.lower(), amount_due="$25.00")
    assert _balance(number) == 100.0  # the opening balance is kept
    nxt = admin_client.post(
        "/api/utilities/generate-bill",
        json={"account_id": acct["id"], "line_items_override": [{"label": "Water", "amount": "50.00"}]},
    )
    assert nxt.json()["amount_due"] == "$150.00"


def test_moving_a_bill_to_another_account_updates_both_balances(admin_client):
    first, second = f"MV1-{_uid()}", f"MV2-{_uid()}"
    _create_account(admin_client, first)
    _create_account(admin_client, second)
    bill = _create_bill(admin_client, bill_type="utility", account_number=first)
    admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"account_number": second})
    assert (_balance(first), _balance(second)) == (0.0, 100.0)


def test_concurrent_payments_on_one_account_leave_the_right_balance(admin_client):
    number = f"RACE-{_uid()}"
    _create_account(admin_client, number)
    ids = [_create_bill(admin_client, bill_type="utility", account_number=number)["id"] for _ in range(2)]
    second_done = threading.Event()

    def pay_second():
        with pool.connection() as conn, conn.transaction():
            bills_mod.apply_bill_payment(conn, ids[1], 10000, "check", "", "admin")
        second_done.set()

    with pool.connection() as conn, conn.transaction():
        bills_mod.apply_bill_payment(conn, ids[0], 10000, "check", "", "admin")
        worker = threading.Thread(target=pay_second)
        worker.start()
        assert not second_done.wait(0.5)  # waits for the account instead of summing stale bills
    worker.join(10)
    assert _balance(number) == 0.0


def test_certified_roll_can_still_be_exported(admin_client):
    number = f"TAX-{_uid()}"
    _create_account(admin_client, number, previous_balance=140.0, parcel_id="PAR-7")
    before = admin_client.get("/api/utilities/settings").json()
    admin_client.put("/api/utilities/settings", json={"tax_cert_min_balance": 0, "tax_cert_admin_fee": 25})
    year = 2031
    try:
        assert number in admin_client.get(f"/api/utilities/tax-certification.csv?year={year}").text
        assert admin_client.post(f"/api/utilities/tax-certification/certify?year={year}").status_code == 200
        # The certified amounts do not move when the fee setting changes later.
        admin_client.put("/api/utilities/settings", json={"tax_cert_admin_fee": 99})

        line = next(
            row for row in admin_client.get(f"/api/utilities/tax-certification.csv?year={year}").text.splitlines() if number in row
        )
        assert line.endswith("140.00,25.00,165.00")
        assert "PAR-7" in line
        assert number not in admin_client.get(f"/api/utilities/tax-certification.csv?year={year}&roll=pending").text
        assert admin_client.get(f"/api/utilities/tax-certification.pdf?year={year}").status_code == 200
        roll = admin_client.get(f"/api/utilities/tax-certification?year={year}").json()
        assert roll["certified_count"] >= 1
        assert number not in [i["account_number"] for i in roll["items"]]
        with_certified = admin_client.get(f"/api/utilities/tax-certification?year={year}&include_certified=true").json()
        assert number in [i["account_number"] for i in with_certified["items"]]
    finally:
        admin_client.put("/api/utilities/settings", json=before)


def test_approving_an_application_explains_the_prior_balance(admin_client):
    number, address = f"PRI-{_uid()}", f"{_uid()} Oak St"
    _create_account(admin_client, number, service_address=address, previous_balance=30.0)
    pending = _create_account(admin_client, f"APP-{_uid()}", service_address=address, status="pending")
    url = f"/api/utilities/accounts/{pending['id']}/approve"
    refused = admin_client.post(url)
    assert refused.status_code == 409
    assert number in refused.json()["detail"] and "unpaid balance of $30.00" in refused.json()["detail"]
    assert admin_client.post(f"{url}?force_close_with_balance=true").status_code == 200


# ---------------------------------------------------------------- citations from complaints


def _save_fine(complaint: str, amount: str) -> None:
    with pool.connection() as conn, conn.transaction():
        payments.upsert_citation_bill(
            conn, complaint_number=complaint, property_address="1 Elm St", ordinance_section="4-2", amount_due=amount
        )


def _citation(complaint: str) -> tuple[int, str, list]:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, amount_due, line_items FROM municipal_bills WHERE account_number = %s", (complaint,)
        ).fetchone()


def test_resaving_a_complaint_keeps_late_fees_and_hearing_adjustments(admin_client):
    complaint = f"CMP-{_uid()}"
    _save_fine(complaint, "50")
    bill_id, amount, _ = _citation(complaint)
    assert amount == "$50.00"
    admin_client.patch(f"/api/payments/bills/{bill_id}", json={"due_date": _days_ago(5), "service_address": "2 Elm St"})
    admin_client.post("/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "flat_fee": "10.00"})
    assert _citation(complaint)[1] == "$60.00"

    _save_fine(complaint, "$50.00")
    assert _citation(complaint)[1] == "$60.00"
    assert _get_bill(admin_client, bill_id)["service_address"] == "2 Elm St"

    _save_fine(complaint, "75")
    _, amount, items = _citation(complaint)
    assert amount == "$85.00"
    assert [i["amount"] for i in items] == ["$75.00", "$10.00"]

    admin_client.patch(f"/api/payments/bills/{bill_id}", json={"amount_due": "25.00"})
    _save_fine(complaint, "75")
    assert _citation(complaint)[1] == "$25.00"


def test_citation_receipt_is_not_a_utility_statement(monkeypatch):
    from app.payments import pdf_and_reconciliation as pdf

    monkeypatch.setattr(pdf, "_render_utility_statement_pdf", lambda _b: pytest.fail("rendered as a utility statement"))
    bill = {"reference_number": "CIT-1", "bill_type": "citation", "payment_status": "unpaid", "amount_due": "$5.00",
            "statement_meta": {"citation_fine_cents": 500}}
    assert pdf._render_bill_pdf(bill).startswith(b"%PDF")


# ---------------------------------------------------------------- lookups, lists and totals


@pytest.mark.parametrize(
    ("name", "address", "proof", "accepted"),
    [
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "412", True),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "55001", False),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "DOE", True),
        ("Doe, Jane", "412 Oak Ave", "doe", True),
        ("Jane Van Dyke Jr.", "412 Oak Ave", "van dyke", True),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "ave", False),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "oak", False),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "mn", False),
        ("Jane Doe", "412 Oak Ave", "jane", False),
        ("Doe, Jane", "412 Oak Ave", "jane", False),
        ("Jane Doe Jr.", "412 Oak Ave", "jr", False),
        ("Oakdale Properties LLC", "412 Oak Ave", "llc", False),
        ("Oakdale Properties LLC", "412 Oak Ave", "properties", False),
        ("Oakdale Properties LLC", "412 Oak Ave", "oakdale properties", True),
    ],
)
def test_account_lookup_proof(name, address, proof, accepted):
    row = (1, "UTIL-1", "utility", "ACCT-1", name, "", address, "", "$84.17")
    assert bills_mod._matches_bill_verify(row, proof) is accepted


def test_contested_filter_and_paging_reach_older_bills(admin_client):
    bill = _create_bill(admin_client)
    admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"dispute_status": "contested"})
    newer = _create_bill(admin_client)
    rows = admin_client.get("/api/payments/bills?bill_type=citation&dispute_status=contested").json()
    assert bill["id"] in [b["id"] for b in rows]
    assert {b["dispute_status"] for b in rows} == {"contested"}
    first = admin_client.get("/api/payments/bills?limit=1").json()
    second = admin_client.get("/api/payments/bills?limit=1&offset=1").json()
    assert (first[0]["id"], second[0]["id"]) == (newer["id"], bill["id"])


def test_bill_import_lists_rejected_rows(admin_client):
    ref = f"IMP-{_uid()}"
    csv_text = (
        "reference_number,bill_type,amount_due,due_date\n"
        f"{ref}-1,citation,35.00,12/01/2026\n{ref}-2,citation,lots,2026-12-01\n{ref}-3,citation,35.00,someday\n"
    )
    data = admin_client.post("/api/payments/bills/import-csv", files={"file": ("b.csv", csv_text, "text/csv")}).json()
    assert (data["created"], data["skipped"]) == (1, 2)
    assert [(e["row"], e["reference_number"]) for e in data["errors"]] == [(3, f"{ref}-2"), (4, f"{ref}-3")]


def _reconciliation_row(client, gl: str) -> dict:
    summary = client.get("/api/payments/reconciliation").json()["summary"]
    return next(r for r in summary if r["gl_account_code"] == gl)


def test_reconciliation_counts_every_bill(admin_client):
    gl = f"GL-{_uid()}"
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO municipal_bills (reference_number, bill_type, amount_due, gl_account_code) "
            "SELECT %s || '-' || g, 'misc', '$1.10', %s FROM generate_series(1, 2105) g",
            (gl, gl),
        )
    try:
        assert _reconciliation_row(admin_client, gl) == {
            "gl_account_code": gl, "count": 2105, "billed": "$2,315.50", "collected": "$0.00", "outstanding": "$2,315.50",
        }
        assert admin_client.get("/api/payments/reconciliation.csv").text.count(f"{gl}-") == 2105
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM municipal_bills WHERE gl_account_code = %s", (gl,))


def test_reconciliation_does_not_count_rolled_over_balances_twice(admin_client):
    gl = f"GL-{_uid()}"
    acct = _create_account(admin_client, f"REC-{_uid()}")
    body = {"account_id": acct["id"], "gl_account_code": gl, "line_items_override": [{"label": "Water", "amount": "50.00"}]}
    first = admin_client.post("/api/utilities/generate-bill", json=body).json()
    admin_client.post(f"/api/payments/bills/{first['id']}/record-payment", json={"payment_amount": "20"})
    second = admin_client.post("/api/utilities/generate-bill", json=body).json()
    assert second["amount_due"] == "$80.00"
    row = _reconciliation_row(admin_client, gl)
    assert (row["billed"], row["collected"], row["outstanding"]) == ("$100.00", "$20.00", "$80.00")


def test_my_account_shows_what_is_still_owed(anon_client, admin_client):
    email = f"owner_{_uid().lower()}@example.com"
    reg = anon_client.post("/api/register", json={"username": f"own_{_uid().lower()}", "email": email, "password": "TestPassword123!"})
    assert reg.status_code == 201, reg.text
    with pool.connection() as conn:
        conn.execute("UPDATE users SET email_verified = TRUE WHERE email = %s", (email,))
    partial = _create_bill(admin_client, bill_type="misc", payer_email=email)
    waived = _create_bill(admin_client, bill_type="misc", payer_email=email)
    admin_client.post(f"/api/payments/bills/{partial['id']}/record-payment", json={"payment_amount": "40"})
    admin_client.patch(f"/api/payments/bills/{waived['id']}", json={"payment_status": "waived"})
    summary = anon_client.get("/api/my-account/summary").json()
    assert {b["id"]: b["balance_due"] for b in summary["bills"]} == {partial["id"]: "$60.00", waived["id"]: ""}
    assert summary["counts"]["unpaid_items"] == 1


def test_late_fee_label_describes_the_city_rule():
    assert utilities._late_fee_label({"late_fee_mode": "both", "late_fee_flat": 15, "late_penalty_pct": 10}) == (
        "$15.00 + 10% late payment penalty"
    )
