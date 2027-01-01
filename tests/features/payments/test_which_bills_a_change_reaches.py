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

from datetime import UTC, datetime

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
        assert not record_mail_progress(conn, "job-1", "in_transit")  # reported late: it has arrived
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


def test_correcting_the_number_on_a_bill_keeps_its_own_type(admin_client):
    make_bill(admin_client)  # a citation, which has no utility account
    first, second = make_account(admin_client, "W-1"), make_account(admin_client, "W-2")
    water = make_bill(admin_client, bill_type="utility", account_number="W-1")
    assert column(water, "utility_account_id") == first["id"]
    ok(admin_client.patch(f"{BILLS}/{water['id']}", json={"account_number": "W-2"}))
    assert column(water, "utility_account_id") == second["id"]


def test_asking_for_one_citation_again_leaves_the_others_dismissed(admin_client):
    from app.db import pool
    from app.payments.bill_queries import reopen_bill

    again, other = make_bill(admin_client), make_bill(admin_client)
    for bill in (again, other):
        set_on_bill(bill["id"], dispute_status="dismissed")
    with pool.connection() as conn:
        reopen_bill(conn, again["id"], paid_cents=0, status="unpaid")
    assert (column(again, "dispute_status"), column(other, "dispute_status")) == ("", "dismissed")


def test_clearing_one_fine_cancels_no_other(admin_client):
    from app.db import pool
    from app.payments.bill_queries import waive_fine

    cleared, other = make_bill(admin_client), make_bill(admin_client)
    with pool.connection() as conn:
        assert waive_fine(conn, cleared["id"])["reference_number"] == cleared["reference_number"]
    assert (column(cleared, "payment_status"), column(other, "payment_status")) == ("waived", "unpaid")


def test_contesting_a_citation_touches_and_answers_with_that_one(admin_client):
    from app.db import pool
    from app.payments.bill_queries import contest_bill

    other, contested = make_bill(admin_client), make_bill(admin_client)
    sql("UPDATE municipal_bills SET updated_at = '2020-01-02'")
    with pool.connection() as conn:
        row = contest_bill(conn, reference_number=contested["reference_number"], bill_type="citation", reason="Not mine",
                           contact_email="pat@example.com", contact_phone="")
    assert row["id"] == contested["id"]
    assert column(other, "updated_at").year == 2020 < column(contested, "updated_at").year


def test_a_late_payment_goes_to_the_statement_that_carries_that_bill(admin_client):
    from app.db import pool
    from app.payments.bill_checkout import _current_statement_for_rolled_over_bill

    def statement(number):
        return make_bill(admin_client, bill_type="utility", account_number=number)["id"]

    for number in ("W-1", "W-2"):
        make_account(admin_client, number)
    earlier, mine, neighbours, waived = (statement(number) for number in ("W-1", "W-1", "W-2", "W-1"))
    sql("UPDATE municipal_bills SET payment_status = 'rolled_over' WHERE id = ANY(%s)", [mine, neighbours])
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", waived)
    with pool.connection() as conn:
        assert _current_statement_for_rolled_over_bill(conn, mine) is None  # only an earlier one is open
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", earlier)
    newest, theirs = statement("W-1"), statement("W-2")
    with pool.connection() as conn:
        assert _current_statement_for_rolled_over_bill(conn, mine) == newest
        assert _current_statement_for_rolled_over_bill(conn, neighbours) == theirs
        assert _current_statement_for_rolled_over_bill(conn, waived) is None  # the city gave it up: nothing carries it
        assert _current_statement_for_rolled_over_bill(conn, newest) is None


def test_a_bill_counts_as_sent_only_when_its_own_letter_went_out(admin_client):
    from app.db import pool
    from app.payments.late_fee_queries import count_not_sent
    from app.values.civic_time import city_today

    def held():
        bill = make_bill(admin_client, bill_type="utility", payer_email="pat@example.com")
        sql("UPDATE municipal_bills SET notice_held = TRUE, due_date = '2000-01-01' WHERE id = %s", bill["id"])
        return bill["id"]

    def waiting():
        with pool.connection() as conn:
            return count_not_sent(conn, ["utility"], city_today(), mail_on=True)

    letter, printing, _nothing = held(), held(), held()
    set_on_bill(printing, mail_status="processing")  # given to the printer, not mailed yet
    assert waiting() == 3
    set_on_bill(letter, mail_status="mailed", mailed_at="2026-11-02T12:00:00Z")
    assert waiting() == 2


def test_certifying_locks_the_bills_of_that_account_only(admin_client):
    from app.db import pool
    from app.modules.utilities.tax_certification_queries import lock_open_bills

    own = make_account(admin_client, "W-1")
    make_account(admin_client, "W-2")
    mine, neighbours = (make_bill(admin_client, bill_type="utility", account_number=number) for number in ("W-1", "W-2"))

    def free(bill):
        return sql("SELECT 1 FROM municipal_bills WHERE id = %s FOR UPDATE SKIP LOCKED", bill["id"]) is not None

    with pool.connection() as conn, conn.transaction():
        lock_open_bills(conn, own["id"])
        assert (free(mine), free(neighbours)) == (False, True)


def test_a_balance_is_taken_off_only_once_for_a_tax_year(admin_client):
    from app.db import pool
    from app.modules.utilities.tax_certification_queries import take_off_ledger

    made = make_account(admin_client, previous_balance=80)
    with pool.connection() as conn:
        assert take_off_ledger(conn, made["id"], 3000, 2030)
        assert not take_off_ledger(conn, made["id"], 3000, 2030)
        assert account(made["id"])["previous_balance"] == 80  # not saved yet
    assert account(made["id"])["previous_balance"] == 50
    with pool.connection() as conn:
        assert take_off_ledger(conn, made["id"], 1000, 2031)


def test_an_account_takes_over_from_another_at_its_address_and_never_from_itself(admin_client):
    from app.db import pool
    from app.modules.utilities.queries import lock_active_account_at

    before = make_account(admin_client, "W-1", service_address="1 Main St")
    now = make_account(admin_client, "W-2", service_address="1 Main St")
    with pool.connection() as conn:
        assert lock_active_account_at(conn, now["id"], "", "1 main st")["id"] == before["id"]


def test_the_list_of_accounts_says_when_there_are_more(admin_client):
    for number in ("W-1", "W-2", "W-3"):
        make_account(admin_client, number)
    first = admin_client.get("/api/utilities/accounts?limit=2")
    assert [a["account_number"] for a in ok(first)] == ["W-1", "W-2"]
    assert first.headers["X-Has-More"] == "true"
    last = admin_client.get("/api/utilities/accounts?limit=2&offset=2")
    assert (len(ok(last)), last.headers["X-Has-More"]) == (1, "false")


def add_bill(number, account=None, **statement):
    """Straight in the database, as a bill from before may be."""
    bill = sql("INSERT INTO municipal_bills (reference_number, bill_type, account_number, utility_account_id) "
               "VALUES (%s, 'utility', %s, %s) RETURNING id", f"B-{uid()}", number, account)[0]
    if statement:
        set_on_bill(bill, **statement)
    return bill


def test_a_new_account_leaves_a_bill_that_has_one(api_client):
    from app.db import pool
    from app.payments.bill_queries import give_bills_their_account

    old, new = (sql("INSERT INTO utility_accounts (account_number, customer_name) VALUES (%s, 'Pat') RETURNING id", n)[0] for n in ("W-1", "W-2"))
    taken, free = add_bill("W-2", old), add_bill("W-2")
    with pool.connection() as conn:
        give_bills_their_account(conn, {new: "W-2"})
    assert [stored_bill(bill)["utility_account_id"] for bill in (taken, free)] == [old, new]


def test_a_statement_learns_where_it_carried_from_only_if_it_carried_and_does_not_know(api_client):
    from app.db import pool
    from app.payments.bill_queries import remember_where_carried_from

    old, new = (sql("INSERT INTO utility_accounts (account_number, customer_name) VALUES (%s, 'Pat') RETURNING id", n)[0] for n in ("W-1", "W-2"))
    bills = [add_bill("W-2", new, carried_debt_cents=0), add_bill("W-2", new, batch_id="B-1"), add_bill("W-2", new, carried_debt_cents=5, carried_from=old)]
    with pool.connection() as conn:
        remember_where_carried_from(conn)
    assert [stored_bill(bill)["carried_from"] for bill in bills] == [new, None, old]


def test_only_a_bill_that_residents_can_look_up_says_where_to_pay_online(api_client, monkeypatch):
    from app.db import pool
    from app.payments import bill_pdfs

    monkeypatch.setattr(bill_pdfs, "public_bill_types", lambda: {"utility"})
    monkeypatch.setattr(bill_pdfs, "get_external_payment_url", lambda _conn: "https://pay.example.com")
    monkeypatch.setattr(bill_pdfs.mail, "email_base_url", lambda: "https://city.example.com")
    with pool.connection() as conn:
        assert [bill_pdfs.online_pay_base(conn, kind) for kind in ("utility", "license")] == ["https://city.example.com", ""]


def test_only_the_bill_of_that_type_and_number_is_contested(admin_client):
    from app.db import pool
    from app.payments.bill_queries import contest_bill

    bills = [make_bill(admin_client) for _ in range(2)]
    numbers = [bill["reference_number"].upper() for bill in bills]

    def contest(kind, number):
        with pool.connection() as conn:
            return contest_bill(conn, kind, number, "Not mine", contact_email="", contact_phone="")

    assert contest("utility", numbers[1]) is None
    assert contest("citation", "NO-SUCH-BILL") is None
    assert contest("citation", numbers[1])["id"] == bills[1]["id"]
    assert contest("citation", numbers[0])["id"] == bills[0]["id"]


def test_an_added_bill_answers_with_its_own_number(api_client):
    from app.db import pool
    from app.payments.bill_queries import insert_bill

    with pool.connection() as conn:
        added = [insert_bill(conn, {"bill_type": "citation", "reference_number": number, "payer_name": "Pat", "amount_due_cents": 100},
                             "reference_number")["reference_number"] for number in ("C-1", "C-2")]
    assert added == ["C-1", "C-2"]


def test_a_new_account_number_moves_a_bill_as_the_type_it_has_itself(admin_client):
    from app.db import pool
    from app.payments.bill_queries import change_bill

    made = make_account(admin_client, "W-1")["id"]
    make_account(admin_client, "W-2")
    fine = make_bill(admin_client)
    water = make_bill(admin_client, bill_type="utility", account_number="W-2")
    with pool.connection() as conn:
        # Changing a row moves it in the table, so the second time the other bill comes first if it did not before.
        for bill in (water, water, fine, fine):
            change_bill(conn, bill["id"], {"account_number": "W-1", "payment_status": "unpaid"})
    assert (column(fine, "utility_account_id"), column(water, "utility_account_id")) == (None, made)


def test_a_statement_counts_as_sent_only_once_its_own_letter_went_out(admin_client):
    from app.payments.bill_queries import NOT_SENT_YET

    printed, going, cancelled, no_address = (
        make_bill(admin_client, bill_type="utility", payer_email=email) for email in ("a@example.com", "b@example.com", "c@example.com", "")
    )
    sql("UPDATE municipal_bills SET notice_held = TRUE")
    set_on_bill(printed["id"], mailed_at=datetime.now(UTC), mail_job_id="ltr_1", mail_status="delivered")
    set_on_bill(going["id"], mailed_at=None, mail_job_id="ltr_2", mail_status="submitting")
    set_on_bill(cancelled["id"], mailed_at=datetime.now(UTC), mail_job_id="ltr_3", mail_status="canceled")
    waiting = sql(f"SELECT array_agg(id ORDER BY id) FROM municipal_bills WHERE {NOT_SENT_YET}")[0]
    assert waiting == [going["id"], cancelled["id"]] and no_address["id"] not in waiting


def test_an_account_has_its_own_number_and_balance(admin_client):
    from app.db import pool
    from app.modules.utilities.balances import balance_cents, number_of

    ids = [make_account(admin_client, number)["id"] for number in ("W-1", "W-2")]
    sql("UPDATE utility_accounts SET previous_balance_cents = CASE account_number WHEN 'W-1' THEN 100 ELSE 200 END")
    with pool.connection() as conn:
        assert [(number_of(conn, i), balance_cents(conn, i)) for i in ids] == [("W-1", 100), ("W-2", 200)]


def test_a_new_account_takes_over_only_from_an_active_one(admin_client):
    from app.db import pool
    from app.modules.utilities.queries import lock_active_account_at

    closed = make_account(admin_client, "W-1", meter_id="M-1")["id"]
    with pool.connection() as conn:
        assert lock_active_account_at(conn, 0, "M-1", "")["account_number"] == "W-1"
        assert lock_active_account_at(conn, closed, "M-1", "") is None  # not from itself
        conn.execute("UPDATE utility_accounts SET status = 'closed' WHERE id = %s", (closed,))
        assert lock_active_account_at(conn, 0, "M-1", "") is None


def test_a_card_payment_is_credited_to_its_own_bill_and_describes_that_one(admin_client):
    from app.db import pool
    from app.payments.bill_checkout import BILL_PAYMENTS

    other, bill = make_bill(admin_client), make_bill(admin_client)
    with pool.connection() as conn:
        assert BILL_PAYMENTS.record_payment(conn, bill["id"], "cs_test_1", 10000) == bill["id"]
        described = [BILL_PAYMENTS.describe(conn, asked["id"]) for asked in (other, bill)]
    assert [(item.reference, item.status) for item in described] == [(other["reference_number"], "unpaid"), (bill["reference_number"], "paid")]


def test_only_card_payments_for_what_was_asked_about_are_given(api_client):
    from app.db import pool
    from app.payments.bill_queries import card_payments

    for kind in ("permit", "bill"):
        sql("INSERT INTO stripe_processed_sessions (session_id, item_type, item_id) VALUES (%s, %s, 1)", f"cs_{kind}", kind)
    with pool.connection() as conn:
        assert [row["session_id"] for row in card_payments(conn, ["permit"])] == ["cs_permit"]


def test_only_what_was_waived_with_that_permit_is_owed_again(admin_client):
    from app.db import pool
    from app.payments.bill_queries import restore_revocation_waivers, standing_bills, waive_for_revocation

    for number, status, with_permit in (("LIC-1-A", "waived", True), ("LIC-1-B", "paid", True), ("LIC-1-C", "waived", False),
                                        ("LIC-1-D", "refunded", False), ("LIC-2-A", "waived", True), ("LIC-2-B", "paid", False)):
        bill = make_bill(admin_client)["id"]
        sql("UPDATE municipal_bills SET reference_number = %s, payment_status = %s, waived_on_revocation = %s WHERE id = %s", number, status, with_permit, bill)
    with pool.connection() as conn:
        counted = standing_bills(conn, [f"LIC-1-{letter}" for letter in "ABCD"])
        assert sorted(row["reference_number"] for row in counted) == ["LIC-1-B", "LIC-1-C"]
        assert [row["reference_number"] for row in restore_revocation_waivers(conn, "LIC-1-")] == ["LIC-1-A"]
        conn.execute("UPDATE municipal_bills SET payment_status = 'unpaid' WHERE reference_number = 'LIC-2-B'")
        assert [row["reference_number"] for row in waive_for_revocation(conn, "LIC-1-")] == ["LIC-1-A"]
