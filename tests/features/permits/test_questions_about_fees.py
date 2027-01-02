"""Permit fees and renewal bills: forgiving, refunding, removing and billing many ask first."""

import pytest

from tests.features.permits.test_waived_and_paid_fees import _add, _permit
from tests.support.payments import ok, sql
from tests.support.questions import agree, question as asked


@pytest.fixture()
def permit(admin_client):
    """A permit with a $100 fee, and its number."""
    pid = _permit(admin_client)
    return f"/api/permits/{pid}", ok(admin_client.get(f"/api/permits/{pid}"))["permit_number"], pid


def entries(pid):
    return sql("SELECT count(*) FROM permit_fee_entries WHERE permit_id = %s", pid)[0]


def test_a_waiver_names_the_amount(admin_client, permit):
    url, number, pid = permit
    before = entries(pid)
    waiver = {"entry_type": "waiver", "amount_dollars": 60, "description": "Hardship"}
    question = asked(admin_client.post(f"{url}/fees", json=waiver))
    assert (question["title"], question["because"][0]) == (f"Waive $60.00 of permit {number}?", "$60.00 will no longer be owed.")
    assert entries(pid) == before
    fee = _add(admin_client, pid, "fee", 50)["fee_entries"][-1]
    line = asked(admin_client.patch(f"{url}/fees/{fee['id']}", json={"status": "waived"}))
    assert line["title"] == f'Waive "Fee" on permit {number}?'
    whole = asked(admin_client.patch(url, json={"payment_status": "waived"}))
    assert (whole["title"], whole["because"][0]) == (f"Waive the fee of permit {number}?", "$150.00 will no longer be owed.")


@pytest.mark.parametrize(("paid", "back", "kind"), [("payment", "refund", "a refund"), ("escrow_deposit", "escrow_refund", "an escrow refund")])
def test_a_refund_asks_and_says_that_no_money_moves(admin_client, permit, paid, back, kind):
    url, number, pid = permit
    _add(admin_client, pid, paid, 40)
    question = asked(admin_client.post(f"{url}/fees", json={"entry_type": back, "amount_dollars": 40, "description": "Back"}))
    assert question["title"] == f"Record {kind} of $40.00 on permit {number}?"
    assert question["because"][0] == "No money is sent. Return it yourself."


def test_a_payment_says_whether_the_applicant_got_a_receipt(admin_client, permit):
    url, _, pid = permit
    assert _add(admin_client, pid, "payment", 40)["told"] == "No email address was given or confirmed, so tell them yourself."
    fee = _add(admin_client, pid, "fee", 50)
    assert fee["told"] == ""  # no money came in
    paid = ok(admin_client.patch(f"{url}/fees/{fee['fee_entries'][-1]['id']}", json={"status": "paid", "amount_paid_dollars": 50}))
    assert paid["told"] == "No email address was given or confirmed, so tell them yourself."


def test_removing_an_entry_asks(admin_client, permit):
    url, _, pid = permit
    fee = _add(admin_client, pid, "fee", 50)["fee_entries"][-1]
    assert asked(admin_client.delete(f"{url}/fees/{fee['id']}"))["title"] == 'Remove "Fee" ($50.00) from the ledger?'
    ok(agree(admin_client, "DELETE", f"{url}/fees/{fee['id']}"))


def test_a_second_calculation_asks_before_it_replaces_the_first(admin_client, permit):
    url, _, pid = permit
    body = {"square_feet": 1000, "rate_per_sqft": 0.5, "plan_review_pct": 0, "add_to_ledger": True}
    ok(agree(admin_client, "POST", f"{url}/fees/calculate", json=body))
    before = entries(pid)
    question = asked(admin_client.post(f"{url}/fees/calculate", json={**body, "square_feet": 2000}))
    assert question["title"] == "Replace 1 fee with the new calculation?"
    assert question["because"][0].endswith(": $500.00")
    assert entries(pid) == before
