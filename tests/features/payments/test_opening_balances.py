"""An account may owe money, or have a credit, that no bill shows. Whatever happens to its bills, that part stays."""

import pytest

from app.payments import stripe_api
from tests.support.days import day
from tests.support.questions import agree
from tests.support.payments import WEBHOOK_SECRET, account, deliver, event, make_account, make_bill, ok

BILLS = "/api/payments/bills"


@pytest.fixture(params=[75, -20])
def opening(request):
    return request.param


@pytest.fixture()
def made(admin_client, opening):
    return make_account(admin_client, previous_balance=opening)


@pytest.fixture()
def owed(made, opening):
    """What the account owes on top of its opening balance."""
    return lambda: account(made["id"])["previous_balance"] - opening


@pytest.fixture()
def bill(admin_client, made, owed):
    new = make_bill(admin_client, bill_type="utility", account_number=made["account_number"], due_date=day(-40))
    assert owed() == 100
    return f"{BILLS}/{new['id']}", new["id"]


def pay(admin, url, amount):
    ok(admin.post(f"{url}/record-payment", json={"payment_amount": amount}))


def test_payments_and_refunds(admin_client, bill, owed):
    url, _ = bill
    pay(admin_client, url, "30")
    assert owed() == 70
    pay(admin_client, url, "70")
    assert owed() == 0
    ok(agree(admin_client, "POST", f"{url}/refund", json={"refund_amount": "40", "reason": "Returned check"}))
    assert owed() == 40


def test_a_payment_of_more_than_the_bill_leaves_credit(admin_client, bill, owed):
    ok(agree(admin_client, "POST", f"{bill[0]}/record-payment", json={"payment_amount": "130"}))
    assert owed() == -30


def test_an_online_payment(admin_client, anon_client, monkeypatch, bill, owed):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))
    ok(deliver(anon_client, event("bill", bill[1], 6000)))
    assert owed() == 40


def test_waiving_and_reopening(admin_client, bill, owed):
    ok(agree(admin_client, "PATCH", bill[0], json={"payment_status": "waived"}))
    assert owed() == 0
    ok(agree(admin_client, "POST", f"{bill[0]}/reopen", reason="Waived in error"))
    assert owed() == 100


def test_a_changed_or_deleted_bill(admin_client, bill, owed):
    ok(admin_client.patch(bill[0], json={"amount_due": "40"}))
    assert owed() == 40
    ok(agree(admin_client, "DELETE", bill[0]))
    assert owed() == 0


def test_a_bill_moved_to_another_account(admin_client, bill, owed):
    other = make_account(admin_client, previous_balance=5)
    ok(admin_client.patch(bill[0], json={"account_number": other["account_number"].lower()}))
    assert (owed(), account(other["id"])["previous_balance"]) == (0, 105)


def test_a_late_fee(admin_client, bill, owed):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15}))
    ok(agree(admin_client, "POST", "/api/utilities/apply-late-fees?send_emails=false"))
    assert owed() == 115
