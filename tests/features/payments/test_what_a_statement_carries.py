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

"""A utility statement carries older debt and credit. Undoing it gives them back, and a payment above it becomes credit."""

import pytest

from tests.support.payments import account, days_ago, make_account, make_bill, ok, sql, upload, upload_confirmed
from tests.support.questions import agree, question as asked

BILLS = "/api/payments/bills"


def statement(admin, made, amount, due=-30):
    return ok(agree(admin, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "due_date": days_ago(due), "line_items_override": [{"label": "Water", "amount": amount}]}), 201)


def stored(bill) -> tuple[str, int]:
    return tuple(sql("SELECT payment_status, amount_due_cents - COALESCE(amount_paid_cents, 0) FROM municipal_bills WHERE id = %s", bill["id"]))


def balance(made):
    return account(made["id"])["previous_balance"]


@pytest.fixture()
def made(admin_client):
    return make_account(admin_client)


@pytest.fixture()
def two(admin_client, made):
    """$100 that was not paid, and the next statement of $80, which carries it."""
    return statement(admin_client, made, "100"), statement(admin_client, made, "80")


def test_deleting_a_statement_opens_the_one_it_carried(admin_client, made, two):
    old, new = two
    url = f"{BILLS}/{new['id']}"
    question = asked(admin_client.delete(url))
    assert question["because"][:2] == [
        "It is for $180.00.",
        f"It carried $100.00 from before. {old['reference_number']} is open again with $100.00 to pay.",
    ]
    assert (stored(old)[0], balance(made)) == ("rolled_over", 180)
    ok(agree(admin_client, "DELETE", url))
    assert (stored(old), balance(made)) == (("unpaid", 10000), 100)
    again = statement(admin_client, made, "80")
    assert (again["amount_due"], stored(old)[0]) == ("$180.00", "rolled_over")


@pytest.mark.parametrize(("opening", "after"), [(30, 30), (-20, -20)])
def test_deleting_a_statement_gives_back_a_balance_that_was_on_no_bill(admin_client, opening, after):
    made = make_account(admin_client, previous_balance=opening)
    new = statement(admin_client, made, "80")
    question = asked(admin_client.delete(f"{BILLS}/{new['id']}"))
    kind = f"${opening}.00" if opening > 0 else f"${-opening}.00 of credit"
    assert question["because"][1].endswith(f"{kind} goes back on account {made['account_number']}.")
    ok(agree(admin_client, "DELETE", f"{BILLS}/{new['id']}"))
    assert balance(made) == after


def test_waiving_a_statement_waives_only_its_own_charges(admin_client, made, two):
    old, new = two
    url = f"{BILLS}/{new['id']}"
    question = asked(admin_client.patch(url, json={"payment_status": "waived"}))
    assert question["because"][0] == "$80.00 will no longer be owed."
    assert f"{old['reference_number']} is open again with $100.00 to pay" in question["because"][1]
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "waived"}))
    assert (stored(old), stored(new), balance(made)) == (("unpaid", 10000), ("waived", 8000), 100)
    # What went back to the old statement is not owed a second time when the waiver is undone.
    ok(agree(admin_client, "POST", f"{url}/reopen", reason="Waived in error"))
    assert (stored(new), balance(made)) == (("unpaid", 8000), 180)


def test_a_payment_counts_for_the_oldest_debt_first(admin_client, made, two):
    old, new = two
    url = f"{BILLS}/{new['id']}"
    ok(admin_client.post(f"{url}/record-payment", json={"payment_amount": "30"}))
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "waived"}))
    assert (stored(old), stored(new), balance(made)) == (("partial", 7000), ("waived", 8000), 70)
    assert sql("SELECT SUM(amount_paid_cents) FROM municipal_bills")[0] == 3000


def test_nothing_goes_back_once_the_older_debt_is_paid(admin_client, made, two):
    old, new = two
    url = f"{BILLS}/{new['id']}"
    ok(admin_client.post(f"{url}/record-payment", json={"payment_amount": "130"}))
    question = asked(admin_client.patch(url, json={"payment_status": "waived"}))
    assert question["because"][0] == "$50.00 will no longer be owed."
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "waived"}))
    assert (stored(old), stored(new), balance(made)) == (("paid", 0), ("waived", 5000), 0)


def test_refunding_and_cancelling_gives_back_the_older_debt(admin_client, made, two):
    old, new = two
    url = f"{BILLS}/{new['id']}"
    ok(admin_client.post(f"{url}/record-payment", json={"payment_amount": "180"}))
    body = {"refund_amount": "180", "reason": "Wrong meter", "cancel_debt": True}
    question = asked(admin_client.post(f"{url}/refund", json=body))
    assert any(f"{old['reference_number']} is open again with $100.00 to pay" in line for line in question["because"])
    ok(agree(admin_client, "POST", f"{url}/refund", json=body))
    assert (stored(old), stored(new)[0], balance(made)) == (("unpaid", 10000), "refunded", 100)


def test_one_statement_is_undone_at_a_time(admin_client, made, two):
    old, new = two
    third = statement(admin_client, made, "10")
    ok(agree(admin_client, "DELETE", f"{BILLS}/{third['id']}"))
    assert (stored(old)[0], stored(new), balance(made)) == ("rolled_over", ("unpaid", 18000), 180)


def test_a_payment_above_the_statement_is_credit_on_the_next(admin_client, made):
    first = statement(admin_client, made, "100")
    url = f"{BILLS}/{first['id']}/record-payment"
    question = asked(admin_client.post(url, json={"payment_amount": "150"}))
    says = f", and $50.00 of it becomes credit on utility account {made['account_number']}."
    assert question["because"] == [f"A payment of $150.00 is more than the $100.00 still owed{says}"]
    marked = asked(admin_client.patch(f"{BILLS}/{first['id']}", json={"payment_status": "paid", "amount_paid": "150"}))
    assert marked["because"][0] == f"A payment of $150.00 is recorded{says}"
    paid = ok(agree(admin_client, "POST", url, json={"payment_amount": "150"}))
    assert f"$50.00 is now credit on account {made['account_number']}." in paid["told"]
    assert balance(made) == -50
    assert statement(admin_client, made, "80")["amount_due"] == "$30.00"


def test_a_refund_takes_the_credit_back_first(admin_client, made):
    first = statement(admin_client, made, "100")
    ok(agree(admin_client, "POST", f"{BILLS}/{first['id']}/record-payment", json={"payment_amount": "150"}))
    ok(agree(admin_client, "POST", f"{BILLS}/{first['id']}/refund", json={"refund_amount": "60"}))
    assert (stored(first), balance(made)) == (("partial", 1000), 10)


def test_a_bill_of_another_type_gives_no_credit(admin_client, made):
    bill = make_bill(admin_client, bill_type="misc", account_number=made["account_number"])
    url = f"{BILLS}/{bill['id']}/record-payment"
    assert not any("credit" in line for line in asked(admin_client.post(url, json={"payment_amount": "150"}))["because"])
    paid = ok(agree(admin_client, "POST", url, json={"payment_amount": "150"}))
    assert ("credit" in paid["told"], balance(made)) == (False, 0)


def test_credit_beyond_a_statement_stays_on_the_account(admin_client):
    made = make_account(admin_client, previous_balance=-100)
    bill = statement(admin_client, made, "80")
    assert (bill["amount_due"], bill["payment_status"], balance(made)) == ("$0.00", "paid", -20)
    assert bill["statement_meta"]["credit_left_display"] == "$20.00"
    # It counts as paid, so it is reopened before it can be deleted. All of the credit is back then.
    ok(agree(admin_client, "POST", f"{BILLS}/{bill['id']}/reopen", reason="Wrong reading"))
    ok(agree(admin_client, "DELETE", f"{BILLS}/{bill['id']}"))
    assert balance(made) == -100
    statement(admin_client, made, "80")
    assert statement(admin_client, made, "50")["amount_due"] == "$30.00"


IMPORT = "/api/utilities/import-csv"
COLUMNS = "account_number,customer_name,previous_balance,due_date\n"


def test_a_zero_in_the_file_keeps_the_credit_and_says_so(admin_client):
    made = make_account(admin_client, previous_balance=-25)
    done = ok(upload_confirmed(admin_client, IMPORT, f"{COLUMNS}{made['account_number']},Pat,0.00,{days_ago(-30)}\n"), 201)
    assert (done["created_count"], done["errors"]) == (1, [])
    assert done["notes"] == [{
        "row": 2, "account_number": made["account_number"],
        "error": "The file says 0.00 as the previous balance, but the account has a credit of $25.00. The credit was used."}]
    assert balance(made) <= 0 and done["bills"][0]["statement_meta"]["previous_balance_display"] == "-$25.00"


def test_another_balance_than_the_credit_is_refused(admin_client):
    made = make_account(admin_client, previous_balance=-25)
    done = ok(upload(admin_client, IMPORT, f"{COLUMNS}{made['account_number']},Pat,5.00,{days_ago(-30)}\n"), 201)
    assert done["created_count"] == 0 and "a credit of $25.00" in done["errors"][0]["error"]
    assert balance(made) == -25


@pytest.mark.parametrize(("opening", "says"), [
    (200, "It still owes $200.00, which is on no open bill. Nobody will be asked for it any more."),
    (-25, "It has a credit of $25.00, which the customer loses."),
    (0, None)])
def test_deleting_an_account_names_its_balance(admin_client, opening, says):
    make_account(admin_client, previous_balance=7)  # another customer, who is not named
    made = make_account(admin_client, previous_balance=opening)
    because = asked(admin_client.delete(f"/api/utilities/accounts/{made['id']}"))["because"]
    assert because[1:-1] == ([says] if says else [])


@pytest.mark.parametrize("due", [-10, 0])
def test_certifying_leaves_the_rest_of_the_balance_on_the_open_statement(admin_client, due):
    """An opening $50 is past due. $100 rolled over and $80 of the new statement are not."""
    made = make_account(admin_client, previous_balance=50, parcel_id="PAR-1")
    make_bill(admin_client, bill_type="misc", account_number=made["account_number"], due_date=days_ago(-30))  # on no utility account
    old = statement(admin_client, made, "100", due=due)
    new = statement(admin_client, made, "80", due=-30)
    assert balance(made) == 230
    ok(agree(admin_client, "POST", "/api/utilities/tax-certification/certify?year=2030"))
    assert (balance(made), stored(old)[0], stored(new)) == (180, "rolled_over", ("unpaid", 18000))
    # Part of what it carried is with the county, so it can no longer be undone as a whole.
    refused = admin_client.delete(f"{BILLS}/{new['id']}")
    assert refused.status_code == 409 and "certified to property taxes" in refused.json()["detail"]
    ok(agree(admin_client, "PATCH", f"{BILLS}/{new['id']}", json={"payment_status": "waived"}))
    assert (stored(old), stored(new), balance(made)) == (("unpaid", 10000), ("waived", 8000), 100)


def test_certifying_a_late_statement_keeps_what_it_carries_that_is_not_due(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1")
    old = statement(admin_client, made, "100", due=-10)
    new = statement(admin_client, made, "80", due=5)
    ok(agree(admin_client, "POST", "/api/utilities/tax-certification/certify?year=2030"))
    assert (balance(made), stored(old)[0], stored(new)) == (100, "rolled_over", ("unpaid", 10000))


def lines(bill) -> list[str]:
    return [line["label"] for line in sql("SELECT line_items FROM municipal_bills WHERE id = %s", bill["id"])[0]]


def test_a_statement_due_today_keeps_its_own_charges(admin_client):
    made = make_account(admin_client, previous_balance=50, parcel_id="PAR-1")
    new = statement(admin_client, made, "80", due=0)
    ok(agree(admin_client, "POST", "/api/utilities/tax-certification/certify?year=2030"))
    assert (balance(made), stored(new), lines(new)) == (80, ("unpaid", 8000), ["Water", "Past-due balance certified to property taxes"])


def meta(bill) -> dict:
    return sql("SELECT statement_meta FROM municipal_bills WHERE id = %s", bill["id"])[0]


def test_two_open_statements_are_opened_again_newest_first(admin_client, made, two):
    """Waiving and reopening the second leaves both open, so the third carries both."""
    old, new = two
    url = f"{BILLS}/{new['id']}"
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "waived"}))
    ok(agree(admin_client, "POST", f"{url}/reopen", reason="Waived in error"))
    sql("UPDATE municipal_bills SET statement_meta = statement_meta || '{\"after_due_date_amount\": \"$88.00\"}' WHERE id = %s", new["id"])
    before = meta(new)
    third = statement(admin_client, made, "10")
    assert (third["amount_due"], stored(old)[0], stored(new)[0]) == ("$190.00", "rolled_over", "rolled_over")
    ok(admin_client.post(f"{BILLS}/{third['id']}/record-payment", json={"payment_amount": "30"}))
    ok(agree(admin_client, "PATCH", f"{BILLS}/{third['id']}", json={"payment_status": "waived"}))
    assert (stored(new), stored(old), balance(made)) == (("unpaid", 8000), ("partial", 7000), 150)
    assert meta(new) == before  # opened as it was, with its amount after the due date


def test_a_statement_that_was_paid_on_a_later_one_is_paid(admin_client, made, two):
    old, new = two
    url = f"{BILLS}/{new['id']}"
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "waived"}))
    ok(agree(admin_client, "POST", f"{url}/reopen", reason="Waived in error"))
    third = statement(admin_client, made, "10")
    ok(admin_client.post(f"{BILLS}/{third['id']}/record-payment", json={"payment_amount": "100"}))
    ok(agree(admin_client, "PATCH", f"{BILLS}/{third['id']}", json={"payment_status": "waived"}))
    assert (stored(new), stored(old)[0], balance(made)) == (("unpaid", 8000), "paid", 80)


def test_a_reopened_statement_no_longer_carries_what_went_back(admin_client, made, two):
    old, new = two
    url = f"{BILLS}/{new['id']}"
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "waived"}))
    ok(agree(admin_client, "POST", f"{url}/reopen", reason="Waived in error"))
    assert not any("carried" in line for line in asked(admin_client.delete(url))["because"])
    ok(agree(admin_client, "DELETE", url))
    assert (stored(old), balance(made)) == (("unpaid", 10000), 100)


def test_debt_and_credit_that_came_out_even_are_both_given_back(admin_client, made, two):
    """The older $100 is open while $100 too much is paid on the other, so the third statement carries nothing."""
    old, new = two
    url = f"{BILLS}/{new['id']}"
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "waived"}))
    ok(agree(admin_client, "POST", f"{url}/reopen", reason="Waived in error"))
    ok(agree(admin_client, "POST", f"{url}/record-payment", json={"payment_amount": "180"}))
    third = statement(admin_client, made, "10")
    assert (third["amount_due"], stored(old)[0]) == ("$10.00", "rolled_over")
    because = asked(admin_client.delete(f"{BILLS}/{third['id']}"))["because"]
    assert because[1] == (f"It carried $100.00 from before. {old['reference_number']} is open again with $100.00 to pay. "
                          f"$100.00 of credit goes back on account {made['account_number']}.")
    ok(agree(admin_client, "DELETE", f"{BILLS}/{third['id']}"))
    assert (stored(old), balance(made)) == (("unpaid", 10000), 0)


def test_a_first_statement_is_waived_as_it_is(admin_client, made):
    first = statement(admin_client, made, "100")
    before = meta(first), lines(first)
    ok(agree(admin_client, "PATCH", f"{BILLS}/{first['id']}", json={"payment_status": "waived"}))
    assert (meta(first), lines(first)) == before


def test_paying_exactly_what_is_owed_gives_no_credit(admin_client, made):
    first = statement(admin_client, made, "100")
    because = asked(admin_client.patch(f"{BILLS}/{first['id']}", json={"payment_status": "paid"}))["because"]
    assert because[0] == "A payment of $100.00 is recorded."
    assert "credit" not in ok(admin_client.post(f"{BILLS}/{first['id']}/record-payment", json={"payment_amount": "100"}))["told"]


@pytest.mark.parametrize(("typed", "owed", "drops"), [
    (5, 80, True), (80, 80, False), (90, 80, False), (0, -25, True), (-25, -25, False), (-30, -25, False), (-10, 0, False), (5, 0, False)])
def test_what_drops_a_balance(typed, owed, drops):
    from app.modules.utilities.balances import drops_balance

    assert drops_balance(typed, owed) is drops


def test_a_typed_balance_below_the_debt_is_refused(admin_client):
    made = make_account(admin_client, previous_balance=80)
    refused = admin_client.post("/api/utilities/generate-bill", json={
        "account_id": made["id"], "due_date": days_ago(-30), "previous_balance": 5, "line_items_override": [{"label": "Water", "amount": "10"}]})
    assert refused.status_code == 400 and "This account owes $80.00" in refused.json()["detail"]


def test_a_zero_on_an_account_with_nothing_needs_no_note(admin_client):
    made = make_account(admin_client)
    text = f"{COLUMNS}{made['account_number']},Pat,0.00,{days_ago(-30)}\n"
    assert ok(upload_confirmed(admin_client, IMPORT, text), 201)["notes"] == []


def test_a_file_that_leaves_an_account_inside_the_city_logs_no_move(admin_client):
    made = make_account(admin_client)
    ok(upload_confirmed(admin_client, IMPORT, f"{COLUMNS}{made['account_number']},Pat,,{days_ago(-30)}\n"), 201)
    assert sql("SELECT count(*) FROM core_audit_log WHERE summary LIKE 'Import %% is now %%'")[0] == 0


# ------------------------------------------------------------------ what was paid, and what credit was used, stays so


def paid_on(admin, bill, amount):
    return ok(agree(admin, "POST", f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": str(amount)}))


def waived(admin, bill):
    return ok(agree(admin, "PATCH", f"{BILLS}/{bill['id']}", json={"payment_status": "waived"}))


def ledger(bill) -> list[tuple]:
    return sql("SELECT array_agg(ARRAY[kind, amount_cents::text, payment_method, payment_ref, reason] ORDER BY id) "
               "FROM bill_transactions WHERE bill_id = %s", bill["id"])[0]


def test_what_was_paid_on_a_later_statement_is_not_asked_for_again(admin_client, made, two):
    """$150 paid on the third covers the first and half of the second's own charges, however often they are undone."""
    old, new = two
    third = statement(admin_client, made, "50")
    ok(agree(admin_client, "POST", f"{BILLS}/{third['id']}/record-payment", json={
        "payment_amount": "160", "payment_method": "cash", "payment_ref": "R-7"}))
    ok(agree(admin_client, "POST", f"{BILLS}/{third['id']}/refund", json={"refund_amount": "10"}))  # by check
    paid_on(admin_client, make_bill(admin_client), 20)  # by check, on a bill of somebody else
    sql("UPDATE bill_transactions SET created_at = '2026-03-01 18:00+00'")
    question = asked(admin_client.patch(f"{BILLS}/{third['id']}", json={"payment_status": "waived"}))
    assert question["because"][:2] == ["$50.00 will no longer be owed.", (
        f"It carried $30.00 from before. $150.00 of what was paid counts for {new['reference_number']}, which is open again with $30.00 to pay.")]
    waived(admin_client, third)
    assert (stored(new), stored(third), balance(made)) == (("partial", 3000), ("waived", 5000), 30)
    assert ledger(third)[-1] == ["moved_out", "15000", "cash", "R-7", f"To {new['reference_number']}"]
    assert ledger(new) == [["moved_in", "15000", "cash", "R-7", f"Paid on {third['reference_number']}"]]
    refused = admin_client.delete(f"{BILLS}/{new['id']}")
    assert refused.status_code == 409 and "payment history" in refused.json()["detail"]
    waived(admin_client, new)
    assert (stored(old), stored(new), balance(made)) == (("paid", 0), ("waived", 3000), 0)
    assert sql("SELECT payment_method, payment_ref, paid_at = '2026-03-01 18:00+00' FROM municipal_bills WHERE id = %s", old["id"]) == ("cash", "R-7", True)
    refused = admin_client.post(f"{BILLS}/{old['id']}/reopen")
    assert refused.json()["detail"] == "This bill was paid on a later statement. Record a refund instead of reopening it."
    # The report counts the money on the day it came in, on the bill that it paid.
    march = ok(admin_client.get("/api/payments/reconciliation?bill_type=utility&date_from=2026-03-01&date_to=2026-03-01"))
    assert "$150.00" in str(march)
    # A refund of it is recorded where the money is now.
    ok(agree(admin_client, "POST", f"{BILLS}/{old['id']}/refund", json={"refund_amount": "100"}))
    assert (stored(old), balance(made)) == (("unpaid", 10000), 100)


def test_a_refund_on_a_waived_statement_asks_for_the_debt_it_had_covered(admin_client):
    """An opening balance has no bill of its own, so the payment for it stays on the statement."""
    made = make_account(admin_client, previous_balance=60)
    bill = statement(admin_client, made, "80")
    paid_on(admin_client, bill, 50)
    waived(admin_client, bill)
    assert (stored(bill), balance(made)) == (("waived", 8000), 10)
    because = asked(admin_client.post(f"{BILLS}/{bill['id']}/refund", json={"refund_amount": "20"}))["because"]
    assert because[:2] == ["Nothing will be owed on it.",
                           f"It carried $20.00 from before. $20.00 goes back on account {made['account_number']}."]
    ok(agree(admin_client, "POST", f"{BILLS}/{bill['id']}/refund", json={"refund_amount": "20"}))
    assert (stored(bill), balance(made)) == (("waived", 8000), 30)


@pytest.mark.parametrize("undo", ["waive", "refund and cancel"])
def test_a_credit_that_a_statement_used_comes_back(admin_client, undo):
    made = make_account(admin_client, previous_balance=-25)
    bill = statement(admin_client, made, "80")
    assert (bill["amount_due"], balance(made)) == ("$55.00", 55)
    url, body = f"{BILLS}/{bill['id']}", {"payment_status": "waived"}
    method = "PATCH"
    if undo != "waive":
        paid_on(admin_client, bill, 55)
        url, method, body = f"{url}/refund", "POST", {"refund_amount": "55", "cancel_debt": True}
    because = asked(admin_client.request(method, url, json=body))["because"]
    assert f"$25.00 of credit goes back on account {made['account_number']}." in because
    ok(agree(admin_client, method, url, json=body))
    assert (balance(made), lines(bill)) == (-25, ["Water", "Credit that was used, given back to the account"])
    assert stored(bill)[1] == 8000
    assert statement(admin_client, made, "80")["amount_due"] == "$55.00"


@pytest.mark.parametrize("undo", ["refund", "reopen"])
def test_an_overpayment_that_gave_no_credit_takes_none_back(admin_client, made, undo):
    """Before overpayments became credit, $150 on a bill of $100 left the balance at nothing."""
    first = statement(admin_client, made, "100")
    paid_on(admin_client, first, 170)
    sql("UPDATE municipal_bills SET statement_meta = statement_meta - 'credit_given_cents'")
    sql("UPDATE utility_accounts SET previous_balance = 0 WHERE id = %s", made["id"])
    if undo == "refund":
        ok(agree(admin_client, "POST", f"{BILLS}/{first['id']}/refund", json={"refund_amount": "20"}))
        assert balance(made) == 0  # nor does what is still paid beyond it become credit now
    url, body = f"{BILLS}/{first['id']}/{undo}", {"refund_amount": "50"} if undo == "refund" else None
    question = asked(admin_client.post(url, json=body))
    assert not any("credit" in line for line in question["because"])
    ok(agree(admin_client, "POST", url, json=body, reason="Recorded in error"))
    assert balance(made) == (0 if undo == "refund" else 100)


def test_refunding_a_credit_that_was_used_says_what_the_account_owes(admin_client):
    make_account(admin_client, previous_balance=7)  # another customer, whose balance is not read
    made = make_account(admin_client)
    other, first = make_bill(admin_client), statement(admin_client, made, "100")
    paid_on(admin_client, first, 150)
    assert "credit_given_cents" not in meta(other) and meta(first)["credit_given_cents"] == 5000
    url, body, number = f"{BILLS}/{first['id']}/refund", {"refund_amount": "20"}, made["account_number"]
    gone = f"The $20.00 that was paid beyond it is no longer credit on account {number}."
    assert asked(admin_client.post(url, json=body))["because"][1] == gone
    statement(admin_client, made, "30")  # uses $30 of the $50
    ok(agree(admin_client, "POST", url, json=body))
    assert balance(made) == 0
    because = asked(admin_client.post(url, json=body))["because"]
    assert because[:2] == ["Nothing will be owed on it.", (
        f"{gone} $20.00 of that credit was used already, so the account owes $20.00 more, which the next statement asks for.")]
    ok(agree(admin_client, "POST", url, json=body))
    assert balance(made) == 20
    reopening = asked(admin_client.post(f"{BILLS}/{first['id']}/reopen"))["because"]
    assert "The $10.00 that was paid beyond it is no longer credit" in reopening[-1] and "$10.00 of that credit was used" in reopening[-1]


def test_a_payment_on_a_statement_for_nothing_is_all_credit(admin_client):
    made = make_account(admin_client, previous_balance=-100)
    bill = statement(admin_client, made, "80")
    ok(agree(admin_client, "POST", f"{BILLS}/{bill['id']}/reopen", reason="Wrong reading"))
    url = f"{BILLS}/{bill['id']}/record-payment"
    assert asked(admin_client.post(url, json={"payment_amount": "15"}))["because"] == [
        f"A payment of $15.00 is more than the $0.00 still owed, and $15.00 of it becomes credit on utility account {made['account_number']}."]
    assert paid_on(admin_client, bill, 15)["payment_status"] == "paid"
    assert balance(made) == -35


def test_an_overpayment_without_an_account_gives_no_credit(admin_client, made):
    bill = make_bill(admin_client, bill_type="utility", account_number="NO-SUCH")
    asking = asked(admin_client.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": "150"}))
    assert asking["because"] == ["A payment of $150.00 is more than the $100.00 still owed."]
    assert "credit" not in paid_on(admin_client, bill, 150)["told"]
    assert meta(bill).get("credit_given_cents", 0) == 0


def test_what_a_moved_statement_carried_goes_back_where_it_was(admin_client, made, two):
    old, new = two
    other = make_account(admin_client)
    ok(agree(admin_client, "PATCH", f"{BILLS}/{new['id']}", json={"account_number": other["account_number"]}))
    assert (balance(made), balance(other)) == (0, 180)
    waived(admin_client, new)
    assert (stored(old), balance(made), balance(other)) == (("unpaid", 10000), 100, 0)


def test_a_statement_for_an_account_number_is_one_for_the_account(admin_client, made):
    body = {"account_number": made["account_number"].lower(), "customer_name": "Pat", "due_date": days_ago(-30),
            "line_items_override": [{"label": "Water", "amount": "80"}]}
    bill = ok(admin_client.post("/api/utilities/generate-bill", json=body), 201)
    assert balance(made) == 80
    paid_on(admin_client, bill, 80)
    assert balance(made) == 0
    # A number with no account is only on the bill.
    alone = ok(admin_client.post("/api/utilities/generate-bill", json={**body, "account_number": "NO-SUCH"}), 201)
    assert (alone["amount_due"], balance(made)) == ("$80.00", 0)


def test_what_was_certified_is_named_on_the_statement_it_came_from(admin_client):
    """$130 of the older $200 is certified: all of the first, and $30 of the second."""
    made = make_account(admin_client, parcel_id="PAR-1")
    first, second = statement(admin_client, made, "100", due=20), statement(admin_client, made, "100", due=10)
    third = statement(admin_client, made, "80")
    ok(admin_client.post(f"{BILLS}/{third['id']}/record-payment", json={"payment_amount": "70"}))
    ok(agree(admin_client, "POST", "/api/utilities/tax-certification/certify?year=2030"))
    assert (stored(first)[0], stored(third), balance(made)) == ("certified_to_tax", ("partial", 8000), 80)
    assert lines(second)[-1] == "Past-due balance certified to property taxes"
    waived(admin_client, third)
    assert (stored(second), stored(third), balance(made)) == (("paid", 0), ("waived", 8000), 0)
    assert lines(second) == ["Water", "Past-due balance certified to property taxes"]
    assert sql("SELECT SUM(amount_paid_cents) FROM municipal_bills")[0] == 7000
    # What it carried itself went to the county, so nothing more comes back when it is cancelled too.
    ok(agree(admin_client, "POST", f"{BILLS}/{second['id']}/refund", json={"refund_amount": "70", "cancel_debt": True}))
    assert (stored(first)[0], stored(second), balance(made)) == ("certified_to_tax", ("refunded", 7000), 0)


def test_a_payment_typed_on_a_statement_counts_for_the_oldest_debt(admin_client, made):
    old = statement(admin_client, made, "100")
    new = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "due_date": days_ago(-30), "payments": 30, "adjustments": -10,
        "line_items_override": [{"label": "Water", "amount": "80"}]}), 201)
    assert new["amount_due"] == "$140.00"
    waived(admin_client, new)
    assert (stored(old), stored(new), balance(made)) == (("unpaid", 6000), ("waived", 8000), 60)
    assert lines(old) == ["Water", "Taken off on a later statement"]
    refused = admin_client.delete(f"{BILLS}/{old['id']}")  # the $30 would be lost with it
    assert refused.status_code == 409 and "payment history" in refused.json()["detail"]


def test_a_statement_lowered_below_what_it_carries_lowers_the_older_debt(admin_client, made, two):
    old, new = two
    ok(agree(admin_client, "PATCH", f"{BILLS}/{new['id']}", json={"amount_due": "70"}))
    waived(admin_client, new)
    assert (stored(old), stored(new), balance(made)) == (("unpaid", 7000), ("waived", 0), 70)


def test_a_statement_from_before_gives_back_what_it_shows(admin_client):
    """One made before what it carries was kept says it only in what it shows."""
    made = make_account(admin_client, previous_balance=40)
    old = statement(admin_client, made, "100")
    new = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "due_date": days_ago(-30), "payments": 30, "adjustments": -10,
        "line_items_override": [{"label": "Water", "amount": "80"}]}), 201)
    sql("UPDATE municipal_bills SET statement_meta = statement_meta - 'brought_forward'")
    waived(admin_client, new)
    assert (stored(old), stored(new), balance(made)) == (("unpaid", 10000), ("waived", 8000), 100)
    waived(admin_client, old)
    assert (stored(old), balance(made)) == (("waived", 10000), 0)


def test_a_statement_from_before_shows_older_debt_less_a_credit(admin_client, made, two):
    old, _new = two
    sql("UPDATE utility_accounts SET previous_balance = previous_balance - 30 WHERE id = %s", made["id"])
    third = statement(admin_client, made, "50")
    sql("UPDATE municipal_bills SET statement_meta = statement_meta - 'brought_forward' WHERE id = %s", third["id"])
    waived(admin_client, third)
    assert (stored(_new), stored(third), balance(made)) == (("unpaid", 18000), ("waived", 5000), 150)


def test_a_statement_from_before_gives_back_all_the_credit_it_shows(admin_client):
    made = make_account(admin_client, previous_balance=-100)
    bill = statement(admin_client, made, "80")
    sql("UPDATE municipal_bills SET statement_meta = statement_meta - 'brought_forward'")
    ok(agree(admin_client, "POST", f"{BILLS}/{bill['id']}/reopen", reason="Wrong reading"))
    ok(agree(admin_client, "DELETE", f"{BILLS}/{bill['id']}"))
    assert balance(made) == -100


def test_refunding_a_credit_beside_an_open_statement_says_only_that_it_is_gone(admin_client, made, two):
    """$100 is open on the older one, and $50 too much is paid on the other. Nothing has used that credit."""
    old, new = two
    waived(admin_client, new)
    ok(agree(admin_client, "POST", f"{BILLS}/{new['id']}/reopen", reason="Waived in error"))
    paid_on(admin_client, new, 130)
    assert (stored(old), balance(made)) == (("unpaid", 10000), 50)
    because = asked(admin_client.post(f"{BILLS}/{new['id']}/refund", json={"refund_amount": "20"}))["because"]
    assert because[1] == f"The $20.00 that was paid beyond it is no longer credit on account {made['account_number']}."


@pytest.fixture()
def beside(admin_client):
    """$100 on a statement that is not due, and $50 that came onto the account after it and is on none."""
    made = make_account(admin_client, parcel_id="PAR-1")
    old = statement(admin_client, made, "100")
    sql("UPDATE utility_accounts SET previous_balance = previous_balance + 50 WHERE id = %s", made["id"])
    return made, old


def test_certifying_debt_that_is_on_no_statement_leaves_the_older_statement_whole(admin_client, beside):
    made, old = beside
    new = statement(admin_client, made, "80")
    ok(agree(admin_client, "POST", "/api/utilities/tax-certification/certify?year=2030"))
    assert (stored(new), balance(made)) == (("unpaid", 18000), 180)
    waived(admin_client, new)
    assert (stored(old), lines(old), balance(made)) == (("unpaid", 10000), ["Water"], 100)


def test_a_typed_payment_counts_first_for_debt_that_is_on_no_statement(admin_client, beside):
    made, old = beside
    new = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "due_date": days_ago(-30), "payments": 70,
        "line_items_override": [{"label": "Water", "amount": "80"}]}), 201)
    assert new["amount_due"] == "$160.00"
    waived(admin_client, new)
    assert (stored(old), stored(new), balance(made)) == (("unpaid", 8000), ("waived", 8000), 80)


def test_a_typed_payment_lowers_what_is_past_due_and_not_the_new_charges(admin_client):
    made = make_account(admin_client, previous_balance=100, parcel_id="PAR-1")
    new = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "due_date": days_ago(-30), "payments": 30,
        "line_items_override": [{"label": "Water", "amount": "80"}]}), 201)
    ok(agree(admin_client, "POST", "/api/utilities/tax-certification/certify?year=2030"))
    assert (new["amount_due"], stored(new), balance(made)) == ("$150.00", ("unpaid", 8000), 80)


def test_the_report_dates_a_bill_paid_in_part_by_its_payment_and_not_by_a_refund(admin_client, made):
    bill = statement(admin_client, made, "100")
    paid_on(admin_client, bill, 50)
    ok(agree(admin_client, "POST", f"{BILLS}/{bill['id']}/refund", json={"refund_amount": "10"}))
    sql("UPDATE bill_transactions SET created_at = CASE kind WHEN 'payment' THEN '2026-03-01 18:00+00'::timestamptz ELSE '2026-04-01 18:00+00' END")
    collected = [ok(admin_client.get("/api/payments/reconciliation", params={
        "bill_type": "utility", "date_from": day, "date_to": day}))["summary"] for day in ("2026-03-01", "2026-04-01")]
    assert ["$40.00" in str(found) for found in collected] == [True, False]
