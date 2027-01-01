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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Payments and bills at the edges: other cities, cancelled items, second attempts and exact amounts."""

import uuid

import pytest
from app.payments import stripe_api
from app.payments import reversals

from tests.support.payments import event, held, make_account, make_bill, make_reservation, meanwhile, ok, sql
from tests.support.questions import agree


@pytest.fixture(autouse=True)
def card_payments(monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))


def _confirm(client, monkeypatch, item_type, item_id, cents, tenant="default"):
    paid = event(item_type, item_id, cents, tenant=tenant)["data"]["object"]
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *a, **k: paid)
    return client.post("/api/payments/verify-session", json={"session_id": f"cs_test_{uuid.uuid4().hex}"})


def test_a_payment_that_names_no_city_counts_only_for_the_first_city(admin_client, anon_client, monkeypatch):
    bill = make_bill(admin_client)
    monkeypatch.setattr(reversals, "get_current_tenant_slug", lambda: "oakridge")
    assert _confirm(anon_client, monkeypatch, "bill", bill["id"], 10000, tenant="").status_code == 403
    assert _confirm(anon_client, monkeypatch, "bill", bill["id"], 10000, tenant="elmwood").status_code == 403
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill["id"]) == ("unpaid",)
    monkeypatch.setattr(reversals, "get_current_tenant_slug", lambda: "default")
    ok(_confirm(anon_client, monkeypatch, "bill", bill["id"], 10000, tenant=""))
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill["id"]) == ("paid",)


@pytest.mark.parametrize("cents", [0, None])
def test_a_payment_of_nothing_is_not_a_payment(admin_client, anon_client, monkeypatch, cents):
    bill = make_bill(admin_client)
    assert _confirm(anon_client, monkeypatch, "bill", bill["id"], cents).status_code == 400
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill["id"]) == ("unpaid",)


@pytest.mark.parametrize("kind", ["reservation", "program_registration", "spot_order", "permit", "bill"])
def test_paying_for_something_that_does_not_exist_is_refused(anon_client, monkeypatch, kind):
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *a, **k: pytest.fail("nobody may be sent to pay"))
    res = anon_client.post("/api/payments/checkout", json={"item_type": kind, "item_id": 999999, "reference_number": "NONE-1"})
    assert res.status_code in (401, 404), res.text


def test_a_held_payment_can_be_handled_once(admin_client, anon_client, monkeypatch):
    waived = make_bill(admin_client)
    ok(agree(admin_client, "PATCH", f"/api/payments/bills/{waived['id']}", json={"payment_status": "waived"}))
    paid = event("bill", waived["id"], 10000)["data"]["object"]
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *a, **k: paid)
    ok(anon_client.post("/api/payments/verify-session", json={"session_id": paid["id"]}))
    payment, = held(admin_client, paid["id"])
    target = make_bill(admin_client, amount_due="$300.00")
    url, wish = f"/api/payments/unapplied/{payment['id']}/resolve", {"action": "apply_to_bill", "reference_number": target["reference_number"]}
    ok(agree(admin_client, "POST", url, json=wish))
    assert admin_client.post(url, json=wish).status_code == 409
    assert sql("SELECT amount_paid_cents FROM municipal_bills WHERE id = %s", target["id"]) == (10000,)


def test_a_held_payment_stays_open_when_its_bill_is_deleted_at_the_same_moment(admin_client, anon_client, monkeypatch):
    waived, target = make_bill(admin_client), make_bill(admin_client)
    ok(agree(admin_client, "PATCH", f"/api/payments/bills/{waived['id']}", json={"payment_status": "waived"}))
    paid = event("bill", waived["id"], 10000)["data"]["object"]
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *a, **k: paid)
    ok(anon_client.post("/api/payments/verify-session", json={"session_id": paid["id"]}))
    payment, = held(admin_client, paid["id"])
    res = meanwhile("DELETE FROM municipal_bills WHERE id = %s", (target["id"],), lambda: agree(
        admin_client, "POST", f"/api/payments/unapplied/{payment['id']}/resolve",
        json={"action": "apply_to_bill", "reference_number": target["reference_number"]}))
    assert res.status_code == 404
    assert len(held(admin_client, paid["id"])) == 1


@pytest.mark.parametrize("change", ["payment_status = 'waived'", "payment_status = 'partial'", "amount_paid_cents = 100", "payment_status = 'refunded'"])
def test_a_bill_with_any_history_cannot_be_deleted(admin_client, change):
    bill = make_bill(admin_client)
    sql(f"UPDATE municipal_bills SET {change} WHERE id = %s", bill["id"])
    assert agree(admin_client, "DELETE", f"/api/payments/bills/{bill['id']}").status_code == 409
    assert sql("SELECT count(*) FROM municipal_bills WHERE id = %s", bill["id"]) == (1,)


def test_a_bill_for_nothing_is_refused(admin_client):
    for amount in ("$0.00", "0", "-5"):
        res = admin_client.post("/api/payments/bills", json={"bill_type": "citation", "payer_name": "Pat", "amount_due": amount})
        assert res.status_code == 400, amount


def test_a_paid_up_reservation_is_not_charged_again(anon_client, admin_client, monkeypatch):
    hall = make_reservation(payment_status="paid")
    ok(_confirm(anon_client, monkeypatch, "reservation", hall["id"], 8000))
    assert sql("SELECT count(*) FROM unapplied_payments WHERE item_type = 'reservation'") == (1,)


def test_late_notices_go_only_to_real_addresses(admin_client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, *a, **k: sent.append(to))
    made = [make_bill(admin_client, bill_type="utility", due_date="2020-01-01") for _ in range(3)]
    for bill, email in zip(made, ("pat@example.com", "", "unknown"), strict=True):
        sql("UPDATE municipal_bills SET payer_email = %s WHERE id = %s", email, bill["id"])
    ok(agree(admin_client, "POST", "/api/utilities/apply-late-fees?send_emails=true"))
    assert sql("SELECT count(*) FROM municipal_bills WHERE late_fee_applied") == (3,)
    assert sent == [["pat@example.com"]]


def test_a_transferred_account_needs_a_number_of_its_own(admin_client):
    first, second = make_account(admin_client), make_account(admin_client)
    url = f"/api/utilities/accounts/{first['id']}/transfer"
    taken = agree(admin_client, "POST", url, json={"new_customer_name": "Sam", "new_account_number": second["account_number"].lower()})
    assert taken.status_code == 409
    assert sql("SELECT status, customer_name FROM utility_accounts WHERE id = %s", first["id"]) == ("active", "Water Customer")
    ok(agree(admin_client, "POST", url, json={"new_customer_name": "Sam", "new_account_number": "NEW-1"}), 201)
    assert sql("SELECT customer_name FROM utility_accounts WHERE account_number = 'NEW-1'") == ("Sam",)


def test_a_batch_that_does_not_exist_has_no_statements(admin_client):
    assert admin_client.get("/api/utilities/batches/nothing/statements.pdf").status_code == 404


def test_an_oversized_mail_notice_is_refused(anon_client, monkeypatch):
    from app.modules.utilities import mailing as utility_mailing

    monkeypatch.setattr(utility_mailing, "MAX_MAIL_WEBHOOK_BYTES", 100)
    assert anon_client.post("/api/utilities/mail-webhook", content=b"x" * 101).status_code == 413
    # Sent in pieces, without saying how long it is.
    assert anon_client.post("/api/utilities/mail-webhook", content=iter([b"x" * 60, b"x" * 60])).status_code == 413
    assert anon_client.post("/api/utilities/mail-webhook", content=b"x" * 100).status_code != 413


@pytest.mark.parametrize(("item_type", "item_id"), [("tshirt", 1), ("bill", 0)])
def test_a_payment_for_something_the_city_does_not_sell_is_not_listed_for_staff(admin_client, anon_client, monkeypatch, item_type, item_id):
    assert ok(_confirm(anon_client, monkeypatch, item_type, item_id, 10000))["paid"] is False
    assert ok(admin_client.get("/api/payments/unapplied")) == []


def test_a_late_fee_of_nothing_is_refused(admin_client):
    make_bill(admin_client, bill_type="citation", due_date="2020-01-01")
    res = admin_client.post("/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "flat_fee": "0"})
    assert res.status_code == 400, res.text
    assert res.json()["detail"][0]["msg"] == "Enter a late fee above zero"
    ok(agree(admin_client, "POST", "/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "flat_fee": "0", "percent_fee": 5}))
