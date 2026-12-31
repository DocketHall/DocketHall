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

"""Money arriving from Stripe: what is trusted, and what each payment settles."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.payments import stripe_api
from tests.support.payments import (
    deliver, event, held, make_bill, make_permit, make_registration, make_reservation, ok, sql,
)
from tests.support.waiting import blocked_sessions, wait_until
from tests.support.questions import agree


@pytest.fixture(autouse=True)
def stripe_on(monkeypatch):

    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))


def pay(client, *args, **kwargs):
    body = event(*args, **kwargs)
    ok(deliver(client, body))
    return body["data"]["object"]["id"]


def bill_state(bill):
    return sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"])


def test_untrusted_deliveries_get_one_answer_and_change_nothing(admin_client, anon_client, monkeypatch):
    from app.payments import stripe_routes

    bill = make_bill(admin_client)
    body = event("bill", bill["id"], 10000)
    answers = [
        deliver(anon_client, body, secret="whsec_wrong"),
        deliver(anon_client, body, age=301),
        anon_client.post("/api/payments/webhook", json=body),
    ]
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "", "usd"))
    answers.append(deliver(anon_client, body, secret=""))
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: None)
    answers.append(deliver(anon_client, body))
    monkeypatch.setattr(stripe_routes, "is_multi_tenant", lambda: True)
    monkeypatch.setattr(stripe_routes, "resolve_active_tenant_by_slug", lambda _slug: None)
    answers.append(deliver(anon_client, event("bill", bill["id"], 10000, tenant="no-such-city")))
    # The same words each time, so a stranger cannot learn which cities exist or take payments.
    assert {(r.status_code, r.json()["detail"]) for r in answers} == {(400, "Invalid Stripe webhook request")}
    assert bill_state(bill)[0] == "unpaid"


def test_oversized_delivery_is_refused(anon_client):
    assert deliver(anon_client, b"x" * (1024 * 1024 + 1)).status_code == 413
    # One byte less is read, and then refused for what it says.
    assert deliver(anon_client, b"x" * (1024 * 1024)).status_code == 400


@pytest.mark.parametrize("cents", [None, 0, -5])
def test_a_payment_without_an_amount_is_refused(admin_client, anon_client, cents):
    bill = make_bill(admin_client)
    assert deliver(anon_client, event("bill", bill["id"], cents)).status_code == 400
    assert bill_state(bill)[0] == "unpaid"


def test_only_a_settled_checkout_counts_as_payment(admin_client, anon_client):
    bill = make_bill(admin_client)
    pay(anon_client, "bill", bill["id"], 10000, payment_status="unpaid")  # a bank transfer still on its way
    pay(anon_client, "bill", bill["id"], 10000, kind="checkout.session.expired")
    assert bill_state(bill)[0] == "unpaid"
    pay(anon_client, "bill", bill["id"], 10000, kind="checkout.session.async_payment_succeeded")
    assert bill_state(bill)[0] == "paid"


def test_part_and_full_payments_are_added_up_in_the_ledger(admin_client, anon_client):
    bill = make_bill(admin_client)
    first = pay(anon_client, "bill", bill["id"], 4000)
    assert bill_state(bill) == ("partial", 4000)
    second = pay(anon_client, "bill", bill["id"], 6000)
    assert bill_state(bill) == ("paid", 10000)
    rows = ok(admin_client.get(f"/api/payments/bills/{bill['id']}/transactions"))
    assert sorted((r["kind"], r["amount_cents"], r["payment_method"], r["payment_ref"]) for r in rows) == sorted(
        [("payment", 4000, "stripe", first), ("payment", 6000, "stripe", second)]
    )


@pytest.mark.parametrize("due_now, status", [("115", "partial"), ("80", "paid")])
def test_a_bill_changed_during_checkout_is_credited_with_what_was_collected(admin_client, anon_client, due_now, status):
    bill = make_bill(admin_client)
    ok(admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"amount_due": due_now}))
    pay(anon_client, "bill", bill["id"], 10000)
    assert bill_state(bill) == (status, 10000)
    [row] = ok(admin_client.get(f"/api/payments/bills/{bill['id']}/transactions"))
    assert (row["kind"], row["amount_cents"]) == ("payment", 10000)


def test_two_payments_at_the_same_moment_both_count(admin_client, anon_client):
    from app.db import pool

    bill = make_bill(admin_client)
    with ThreadPoolExecutor(2) as threads:
        with pool.connection() as conn, conn.transaction():
            # Both deliveries start while the bill is locked, so neither can finish before the other has begun.
            conn.execute("SELECT 1 FROM municipal_bills WHERE id = %s FOR UPDATE", (bill["id"],))
            jobs = [threads.submit(deliver, anon_client, event("bill", bill["id"], c)) for c in (3000, 2000)]
            wait_until(lambda: blocked_sessions() == 2, "both deliveries should wait for the bill")
        assert [j.result().status_code for j in jobs] == [200, 200]
    assert bill_state(bill) == ("partial", 5000)


def test_a_replayed_session_cannot_pay_a_reopened_bill(admin_client, anon_client):
    bill = make_bill(admin_client)
    session = pay(anon_client, "bill", bill["id"], 10000)
    sql("UPDATE municipal_bills SET payment_status = 'unpaid', amount_paid_cents = NULL WHERE id = %s", bill["id"])
    pay(anon_client, "bill", bill["id"], 10000, session_id=session)
    assert bill_state(bill)[0] == "unpaid"


def test_a_utility_payment_lowers_the_account_balance(admin_client, anon_client):
    account = ok(admin_client.post("/api/utilities/accounts", json={
        "account_number": "WEB-1", "customer_name": "Water Customer", "service_address": "1 Main St"}), 201)
    bill = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": account["id"], "line_items_override": [{"label": "Water", "amount": "50.00"}]}), 201)
    pay(anon_client, "bill", bill["id"], 2000)
    assert sql("SELECT previous_balance_cents FROM utility_accounts WHERE id = %s", account["id"])[0] == 3000


@pytest.mark.parametrize("status", ["draft", "cancelled", "revoked"])
def test_money_for_a_permit_that_cannot_be_paid_is_held(admin_client, applicant_client, anon_client, status):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = %s WHERE id = %s", status, permit["id"])
    session = pay(anon_client, "permit", permit["id"], 10000)
    assert [p["amount_cents"] for p in held(admin_client, session)] == [10000]
    assert sql("SELECT payment_status FROM permits WHERE id = %s", permit["id"])[0] == "unpaid"


@pytest.mark.parametrize("status", ["denied", "withdrawn", "expired", "closed"])
def test_a_late_card_payment_is_credited_without_reopening_the_permit(admin_client, applicant_client, anon_client, status):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = %s WHERE id = %s", status, permit["id"])
    session = pay(anon_client, "permit", permit["id"], 10000)
    assert held(admin_client, session) == []
    assert tuple(sql("SELECT status, payment_status FROM permits WHERE id = %s", permit["id"])) == (status, "paid")


def test_part_payment_leaves_a_permit_owing_the_rest(admin_client, applicant_client, anon_client):
    permit = make_permit(admin_client, applicant_client)
    pay(anon_client, "permit", permit["id"], 4000)
    assert sql("SELECT payment_status FROM permits WHERE id = %s", permit["id"])[0] == "unpaid"
    pay(anon_client, "permit", permit["id"], 6000)
    assert sql("SELECT payment_status FROM permits WHERE id = %s", permit["id"])[0] == "paid"
    assert sql("SELECT SUM(amount_cents) FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'payment'", permit["id"])[0] == 10000


@pytest.mark.parametrize("kind", ["reservation", "program_registration"])
@pytest.mark.parametrize(("status", "payment_status", "paid_cents", "settles"), [
    ("ok", "unpaid", 5000, True), ("ok", "unpaid", 4999, False), ("ok", "waived", 5000, False),
    ("cancelled", "unpaid", 5000, False), ("declined", "unpaid", 5000, False),
])
def test_bookings_are_settled_only_in_full_while_open(
    admin_client, anon_client, kind, status, payment_status, paid_cents, settles
):
    if kind == "reservation":
        table = "facility_reservations"
        item = make_reservation("$50.00", "approved" if status == "ok" else status, payment_status)
    else:
        table = "program_registrations"
        item = make_registration(admin_client, anon_client, "$50.00", "confirmed" if status == "ok" else status, payment_status)
    session = pay(anon_client, kind, item["id"], paid_cents)
    after = sql(f"SELECT payment_status FROM {table} WHERE id = %s", item["id"])[0]
    assert after == ("paid" if settles else payment_status)
    assert len(held(admin_client, session)) == (0 if settles else 1)


def test_the_payers_own_confirmation_checks_currency_and_city(admin_client, anon_client, monkeypatch):

    bill = make_bill(admin_client)
    session = event("bill", bill["id"], 10000, currency="cad")["data"]["object"]
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *_a, **_k: session)
    ok(anon_client.post("/api/payments/verify-session", json={"session_id": session["id"]}))
    assert bill_state(bill)[0] == "unpaid"
    assert len(held(admin_client, session["id"])) == 1
    session = event("bill", bill["id"], 10000, tenant="other-city")["data"]["object"]
    assert anon_client.post("/api/payments/verify-session", json={"session_id": session["id"]}).status_code == 403
    assert bill_state(bill)[0] == "unpaid"


@pytest.mark.parametrize("body", [[], {"data": []}, {"data": {"object": "x"}}, {"data": {"object": {"metadata": [1]}}}])
def test_a_delivery_of_another_shape_is_refused_like_any_untrusted_one(anon_client, body):
    res = anon_client.post("/api/payments/webhook", json=body)
    assert (res.status_code, res.json()["detail"]) == (400, "Invalid Stripe webhook request")


def test_a_signature_with_other_letters_is_refused(anon_client):
    res = anon_client.post("/api/payments/webhook", json=event("bill", 1, 100), headers={"stripe-signature": f"t={int(time.time())},v1=é".encode()})
    assert res.status_code == 400
