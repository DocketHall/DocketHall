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

"""Which bills and accounts a change to the ledger reaches, and which it leaves alone."""


import pytest

from tests.support.payments import (
    account,
    clerk,
    make_account,
    make_bill,
    meanwhile,
    ok,
    set_on_bill,
    sql,
    stored_bill,
    uid,
    upload_confirmed,
)
from tests.support.questions import agree

BILLS = "/api/payments/bills"


def column(bill, name):
    return stored_bill(bill["id"])[name]


def pay(admin, bill, amount="100.00"):
    return admin.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": amount})


def transactions(client, bill):
    return client.get(f"{BILLS}/{bill['id']}/transactions")


def test_changing_one_charge_leaves_the_other_bills_alone(admin_client):
    from app.db import pool
    from app.payments.bill_queries import change_charge

    bill, other = make_bill(admin_client), make_bill(admin_client)
    with pool.connection() as conn:
        change_charge(conn, bill["id"], amount_cents=2500, line_items=[], description="Changed", service_address="",
                      due_date=None, fine_cents=2500)
    assert (column(bill, "amount_due_cents"), column(other, "amount_due_cents")) == (2500, 10000)


def test_only_utility_bills_name_utility_accounts(admin_client):
    from app.db import pool
    from app.payments.bill_queries import open_utility_cents, utility_accounts_billed

    made, other = make_account(admin_client, "W-1")["id"], make_account(admin_client, "W-2")["id"]
    water = make_bill(admin_client, bill_type="utility", account_number="W-1")
    fine = make_bill(admin_client, account_number="W-1")
    make_bill(admin_client, bill_type="utility", account_number="W-2")
    with pool.connection() as conn:
        assert utility_accounts_billed(conn, [water["reference_number"], fine["reference_number"]]) == [made]
        assert open_utility_cents(conn, [made]) == {made: 10000}
        assert open_utility_cents(conn, [made, other]) == {made: 10000, other: 10000}


@pytest.mark.parametrize(("close", "status"), [("roll over", "rolled_over"), ("certify", "certified_to_tax")])
def test_closing_an_accounts_statements_closes_only_its_open_utility_bills(admin_client, close, status):
    from app.values.civic_time import city_today
    from app.db import pool
    from app.payments.carried_debt import certify_open_statements, roll_over_earlier_statements

    account = make_account(admin_client, "W-1")["id"]
    make_account(admin_client, "W-2")
    mine = make_bill(admin_client, bill_type="utility", account_number="W-1")
    newest = make_bill(admin_client, bill_type="utility", account_number="W-1")
    paid = make_bill(admin_client, bill_type="utility", account_number="W-1")
    ok(pay(admin_client, paid))
    neighbour = make_bill(admin_client, bill_type="utility", account_number="W-2")
    fine = make_bill(admin_client, account_number="W-1")
    sql("UPDATE municipal_bills SET due_date = '2000-01-01'")
    with pool.connection() as conn:
        if close == "certify":
            certify_open_statements(conn, account, city_today(), lambda _owed: "")
        else:
            roll_over_earlier_statements(
                conn, stored_bill(newest["id"]), balance_cents=0, credit_left_cents=0, off_cents=0)
    assert column(mine, "payment_status") == status
    assert column(paid, "payment_status") == "paid"
    assert column(neighbour, "payment_status") == column(fine, "payment_status") == "unpaid"


def test_mail_tracking_updates_only_the_bill_of_that_letter(admin_client):
    from app.db import pool
    from app.payments.bill_queries import record_mail_progress

    mailed, other = make_bill(admin_client), make_bill(admin_client)
    set_on_bill(mailed["id"], mail_job_id="job-1", mail_status="mailed")
    set_on_bill(other["id"], mail_job_id="job-2", mail_status="mailed")
    with pool.connection() as conn:
        assert record_mail_progress(conn, "job-1", "delivered")
    assert (column(mailed, "mail_status"), column(other, "mail_status")) == ("delivered", "mailed")


def test_locking_a_bills_account_locks_no_other_account(admin_client):
    from app.db import pool
    from app.modules.utilities.balances import lock_utility_accounts

    own, other = make_account(admin_client), make_account(admin_client)
    water = make_bill(admin_client, bill_type="utility", account_number=own["account_number"])
    make_bill(admin_client, bill_type="utility", account_number=other["account_number"])
    fine = make_bill(admin_client, account_number=other["account_number"])

    def free(made):
        with pool.connection() as conn:
            return conn.execute("SELECT 1 FROM utility_accounts WHERE id = %s FOR UPDATE SKIP LOCKED", (made["id"],)).fetchone() is not None

    # The other account's bill comes first, so a lock that takes just any utility bill's account would show.
    later = make_bill(admin_client, bill_type="utility", account_number=own["account_number"])
    sql("UPDATE municipal_bills SET notes = 'moved to the end' WHERE id = %s", water["id"])
    for bill in (water, later):
        with pool.connection() as conn, conn.transaction():
            lock_utility_accounts(conn, bill_id=bill["id"])
            assert (free(own), free(other)) == (False, True)
    with pool.connection() as conn, conn.transaction():
        lock_utility_accounts(conn, bill_id=fine["id"])
        assert free(own) and free(other)


def test_a_bill_of_another_type_leaves_the_utility_balance_alone(admin_client):
    made = make_account(admin_client)
    make_bill(admin_client, account_number=made["account_number"])
    assert account(made["id"])["previous_balance"] == 0


def test_an_import_moves_no_waived_bill_and_no_balance(admin_client):
    old, new = make_account(admin_client), make_account(admin_client)
    bill = make_bill(admin_client, bill_type="utility", account_number=old["account_number"])
    ok(agree(admin_client, "PATCH", f"{BILLS}/{bill['id']}", json={"payment_status": "waived"}))
    text = f"reference_number,bill_type,account_number,amount_due\n{bill['reference_number']},utility,{new['account_number']},100.00\n"
    assert ok(upload_confirmed(admin_client, f"{BILLS}/import-csv", text))["updated"] == 0
    assert column(bill, "account_number") == old["account_number"]
    assert (account(old["id"])["previous_balance"], account(new["id"])["previous_balance"]) == (0, 0)


def test_when_a_bill_was_paid_follows_its_status(admin_client):
    bill, waived = make_bill(admin_client), make_bill(admin_client)
    ok(agree(admin_client, "PATCH", f"{BILLS}/{bill['id']}", json={"payment_status": "paid"}))
    assert column(bill, "paid_at") is not None
    assert [t["reason"] for t in ok(transactions(admin_client, bill))] == ["Marked paid"]
    ok(agree(admin_client, "PATCH", f"{BILLS}/{waived['id']}", json={"payment_status": "waived"}))
    assert column(waived, "paid_at") is None

    reopened = make_bill(admin_client)
    sql("UPDATE municipal_bills SET paid_at = now() WHERE id = %s", reopened["id"])
    ok(admin_client.patch(f"{BILLS}/{reopened['id']}", json={"payment_status": "unpaid"}))
    assert column(reopened, "paid_at") is None


def test_a_corrected_amount_paid_says_so(admin_client):
    bill = make_bill(admin_client)
    ok(admin_client.patch(f"{BILLS}/{bill['id']}", json={"amount_paid": "25.00"}))
    assert [t["reason"] for t in ok(transactions(admin_client, bill))] == ["Amount paid corrected"]


def test_each_bill_lists_only_its_own_transactions(admin_client):
    first, second = make_bill(admin_client), make_bill(admin_client)
    ok(pay(admin_client, first))
    ok(pay(admin_client, second, "40.00"))
    assert [t["amount_cents"] for t in ok(transactions(admin_client, second))] == [4000]


def test_the_type_of_the_bill_asked_for_decides_who_sees_its_transactions(admin_client):
    make_bill(admin_client, bill_type="utility")
    fine = make_bill(admin_client)
    assert transactions(clerk("utilities.manage"), fine).status_code == 403


@pytest.mark.parametrize(("method", "path", "body"), [
    ("GET", "/transactions", None), ("GET", "/receipt.pdf", None), ("DELETE", "", None),
    ("POST", "/record-payment", {"payment_amount": "1.00"}),
])
def test_a_bill_that_does_not_exist_is_not_found(admin_client, method, path, body):
    make_bill(admin_client)
    assert admin_client.request(method, f"{BILLS}/999999999{path}", json=body).status_code == 404


def test_a_payment_on_a_bill_deleted_meanwhile_finds_no_bill(admin_client):
    bill = make_bill(admin_client)
    res = meanwhile("DELETE FROM municipal_bills WHERE id = %s", (bill["id"],), lambda: pay(admin_client, bill))
    assert res.status_code == 404


def test_a_closed_bill_says_why_it_cannot_be_deleted(admin_client):
    bill = make_bill(admin_client)
    ok(pay(admin_client, bill))
    res = agree(admin_client, "DELETE", f"{BILLS}/{bill['id']}")
    assert (res.status_code, res.json()["detail"]) == (409, "Cannot delete a bill that is paid, rolled over, or certified to property taxes in whole or in part")


def test_a_bill_for_nothing_is_paid_only_by_a_payment(admin_client):
    from app.payments.bill_status import open_status

    assert open_status(0, 0) == "unpaid"
    bill = make_bill(admin_client, reference_number=f"ZERO-{uid()}")
    sql("UPDATE municipal_bills SET amount_due_cents = 0 WHERE id = %s", bill["id"])
    assert ok(pay(admin_client, bill, "5.00"))["payment_status"] == "paid"
