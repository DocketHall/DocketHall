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

"""A card refund that is only recorded, and a statement that comes to nothing."""

import pytest

from app.payments import stripe_api
from tests.support.payments import WEBHOOK_SECRET, account, clerk, deliver, event, make_account, make_bill, ok, sql
from tests.support.questions import agree, question


def stripe_paid(admin, **over):
    bill = make_bill(admin, **over)
    sql("INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, recorded_by) "
        "VALUES (%s, 'payment', 10000, 'stripe', 'stripe')", bill["id"])
    sql("UPDATE municipal_bills SET payment_status = 'paid', amount_paid_cents = 10000, payment_method = 'stripe' "
        "WHERE id = %s", bill["id"])
    return bill


def refund(admin, bill, method="card"):
    ok(agree(admin, "POST", f"/api/payments/bills/{bill['id']}/refund", json={"refund_amount": "40.00", "refund_method": method}))


def not_refunded(client):
    return [i for i in ok(client.get("/api/notifications/pending"))["items"] if i["badge"] == "Card Not Refunded"]


def test_staff_are_told_the_card_was_not_refunded(admin_client):
    bill = stripe_paid(admin_client)
    refund(admin_client, bill)
    [item] = not_refunded(admin_client)
    assert item["title"] == f"$40.00 · {bill['reference_number']}"
    assert item["detail"] == "The refund is only recorded here. Refund the card in Stripe."
    assert item["route"].startswith("#citations-manage")
    ok(admin_client.post("/api/notifications/resolve", json={"item_key": item["key"]}))
    assert not_refunded(admin_client) == []


@pytest.mark.parametrize("method", ["check", "cash"])
def test_money_given_back_another_way_is_not_flagged(admin_client, method):
    refund(admin_client, stripe_paid(admin_client), method)
    assert not_refunded(admin_client) == []


def test_a_card_refund_of_a_payment_taken_at_the_counter_is_not_flagged(admin_client):
    bill = make_bill(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment",
                         json={"payment_amount": "100.00", "payment_method": "card"}))
    refund(admin_client, bill)
    assert not_refunded(admin_client) == []


def test_a_card_payment_beside_an_online_one_is_not_a_refund(admin_client):
    bill = make_bill(admin_client)
    sql("INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, recorded_by) "
        "VALUES (%s, 'payment', 4000, 'stripe', 'stripe')", bill["id"])
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment",
                         json={"payment_amount": "60.00", "payment_method": "card"}))
    assert not_refunded(admin_client) == []


def test_the_item_goes_once_stripe_reports_a_refund(admin_client):
    bill, other = stripe_paid(admin_client), stripe_paid(admin_client)
    refund(admin_client, bill)
    report = ("INSERT INTO payment_reversals (stripe_id, kind, session_id, item_type, item_id, amount_cents, currency) "
              "VALUES (%s, %s, 'cs_test_1', 'bill', %s, 4000, 'usd')")
    sql(report, "re_other", "refund", other["id"])
    sql(report, "dp_same", "dispute", bill["id"])
    assert len(not_refunded(admin_client)) == 1
    sql(report, "re_same", "refund", bill["id"])
    assert not_refunded(admin_client) == []


def test_only_those_who_handle_that_kind_of_bill_are_told(admin_client):
    refund(admin_client, stripe_paid(admin_client))
    assert len(not_refunded(clerk("billing.manage"))) == 1
    assert len(not_refunded(clerk("citations.manage"))) == 1
    assert not_refunded(clerk("utilities.manage")) == []


def status(bill_id):
    return sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill_id)[0]


def test_a_statement_for_nothing_is_not_unpaid(admin_client):
    def statement(amount):
        account = make_account(admin_client)
        return ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
            "account_id": account["id"], "line_items_override": [{"label": "Water", "amount": amount}]}), 201)

    assert status(statement("0.00")["id"]) == "paid"
    assert status(statement("5.00")["id"]) == "unpaid"


# A statement that credit covers, or that comes to nothing, is saved as paid by the app itself.
BILLS = "/api/payments/bills"


def balance(made):
    return account(made["id"])["previous_balance"]


@pytest.fixture()
def covered(admin_client):
    """An account with $100 of credit, and its statement of $80, which asks for nothing."""
    made = make_account(admin_client, previous_balance=-100)
    bill = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "line_items_override": [{"label": "Water", "amount": "80"}]}), 201)
    assert (bill["amount_due"], bill["payment_status"], balance(made)) == ("$0.00", "paid", -20)
    return made, bill


@pytest.mark.parametrize("way", ["record", "edit", "edit and mark paid"])
def test_a_payment_on_a_statement_that_credit_covered_is_credit(admin_client, covered, way):
    made, bill = covered
    url = f"{BILLS}/{bill['id']}"
    method, url, body = {
        "record": ("POST", f"{url}/record-payment", {"payment_amount": "15"}),
        "edit": ("PATCH", url, {"amount_paid": "15"}),
        "edit and mark paid": ("PATCH", url, {"amount_paid": "15", "payment_status": "paid"}),
    }[way]
    assert f"$15.00 of it becomes credit on utility account {made['account_number']}." in question(admin_client.request(method, url, json=body))["because"][0]
    assert balance(made) == -20
    saved = ok(agree(admin_client, method, url, json=body))
    assert (saved["payment_status"], saved["amount_paid"], balance(made)) == ("paid", "$15.00", -35)
    assert sql("SELECT kind, amount_cents FROM bill_transactions WHERE bill_id = %s", bill["id"]) == ("payment", 1500)
    # One payment settles it, as it does any other bill.
    again = admin_client.request(method, url, json=body)
    assert again.status_code == 409 and "because this bill is paid" in again.json()["detail"]


def test_only_a_payment_changes_a_statement_that_credit_covered(admin_client, covered):
    made, bill = covered
    url = f"{BILLS}/{bill['id']}"
    ok(admin_client.patch(url, json={"payment_status": "paid"}))  # it is already
    for body in ({"amount_due": "5"}, {"payment_status": "waived"}, {"payment_status": "unpaid"}, {"amount_paid": "5", "payment_status": "unpaid"}):
        assert admin_client.patch(url, json=body).status_code == 409, body
    assert (status(bill["id"]), balance(made)) == ("paid", -20)


@pytest.mark.parametrize("open_again", [False, True])
def test_an_online_payment_for_a_closed_statement_reaches_the_one_for_nothing(admin_client, anon_client, monkeypatch, open_again):
    """Money that a payer sent before the next statement was made. An open statement comes before one for nothing."""
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))
    made = make_account(admin_client)

    def statement(amount):
        return ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
            "account_id": made["id"], "line_items_override": [{"label": "Water", "amount": amount}]}), 201)

    first = statement("50")
    second = statement("10")
    sql("UPDATE utility_accounts SET previous_balance_cents = -10000 WHERE id = %s", made["id"])
    if open_again:
        sql("UPDATE municipal_bills SET utility_account_id = NULL WHERE id = %s", second["id"])
    last = statement("40")
    assert (last["amount_due"], last["payment_status"]) == ("$0.00", "paid")
    if open_again:
        sql("UPDATE municipal_bills SET utility_account_id = %s WHERE id = %s", made["id"], second["id"])
    before = balance(made)
    ok(deliver(anon_client, event("bill", first["id"], 1500)))
    paid = second if open_again else last
    assert sql("SELECT bill_id, amount_cents FROM bill_transactions") == (paid["id"], 1500)
    assert balance(made) == before - 15
