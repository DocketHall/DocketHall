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

"""What happens to money Stripe has already captured: credited once, or kept for staff."""

import uuid

import pytest

from tests.support.payments import held, make_account, make_bill, make_reservation, ok, sql
from tests.support.questions import agree


def _session() -> str:
    return f"cs_test_{uuid.uuid4().hex}"


def _settle(item_type, item_id, session_id, cents, currency="usd"):
    from app.payments.stripe_routes import _settle_captured_payment

    return _settle_captured_payment(item_type, item_id, session_id, cents, currency, "usd", source="in a test")


def _reservation_status(reservation):
    return sql("SELECT payment_status FROM facility_reservations WHERE id = %s", reservation["id"])[0]


def _audit_note(bill):
    return sql("SELECT summary FROM core_audit_log WHERE action = 'payment.bill_paid' AND target_id = %s", str(bill["id"]))[0]


def test_a_session_is_credited_only_once(admin_client):
    reservation, session = make_reservation(), _session()
    assert _settle("reservation", reservation["id"], session, 8000) == "applied"
    assert _settle("reservation", reservation["id"], session, 8000) == "duplicate"
    assert _reservation_status(reservation) == "paid"
    assert held(admin_client, session) == []


def test_a_repeated_session_does_not_pay_a_fee_that_is_owed_again(admin_client):
    reservation, session = make_reservation(), _session()
    assert _settle("reservation", reservation["id"], session, 8000) == "applied"
    sql("UPDATE facility_reservations SET payment_status = 'unpaid' WHERE id = %s", reservation["id"])
    assert _settle("reservation", reservation["id"], session, 8000) == "duplicate"
    assert _reservation_status(reservation) == "unpaid"
    assert held(admin_client, session) == []


def test_a_second_payment_for_a_paid_reservation_is_held(admin_client):
    reservation, second = make_reservation(), _session()
    assert _settle("reservation", reservation["id"], _session(), 8000) == "applied"
    assert _settle("reservation", reservation["id"], second, 8000) == "unapplied"
    [kept] = held(admin_client, second)
    assert (kept["amount_cents"], kept["reason"]) == (8000, "facility reservation is paid")


def test_too_little_for_a_reservation_is_held_and_leaves_it_owing(admin_client):
    reservation, session = make_reservation(), _session()
    assert _settle("reservation", reservation["id"], session, 5000) == "unapplied"
    assert _reservation_status(reservation) == "unpaid"
    assert held(admin_client, session)[0]["reason"] == "amount paid is less than the current fee"


def test_money_in_another_currency_is_held(admin_client):
    reservation, session = make_reservation(), _session()
    assert _settle("reservation", reservation["id"], session, 8000, "eur") == "unapplied"
    assert _reservation_status(reservation) == "unpaid"
    assert held(admin_client, session)[0]["reason"] == "paid in EUR, but this site uses USD"


def test_part_of_a_bill_is_recorded_as_a_transaction(admin_client):
    bill, session = make_bill(admin_client), _session()
    assert _settle("bill", bill["id"], session, 4000) == "applied"
    assert sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"]) == ("partial", 4000)
    assert sql("SELECT kind, amount_cents, payment_ref FROM bill_transactions WHERE bill_id = %s", bill["id"]) == (
        "payment", 4000, session)


def test_paying_a_rolled_over_statement_credits_the_one_that_carries_it(admin_client):
    account = make_account(admin_client)["account_number"]
    old, new = (make_bill(admin_client, bill_type="utility", account_number=account, due_date="2099-01-01")
                for _ in range(2))
    sql("UPDATE municipal_bills SET payment_status = 'rolled_over' WHERE id = %s", old["id"])
    sql("UPDATE municipal_bills SET payment_status = 'unpaid', amount_paid_cents = NULL WHERE id = %s", new["id"])
    assert _settle("bill", old["id"], _session(), 10000) == "applied"
    status = "SELECT payment_status FROM municipal_bills WHERE id = %s"
    assert sql(status, old["id"]) == ("rolled_over",)
    assert sql(status, new["id"]) == ("paid",)
    assert _audit_note(new).endswith(f"(paid on rolled-over bill #{old['id']})")


def test_the_audit_log_names_another_bill_only_when_there_was_one(admin_client):
    bill = make_bill(admin_client)
    assert _settle("bill", bill["id"], _session(), 10000) == "applied"
    assert _audit_note(bill) == f"bill #{bill['id']} in a test"


def test_money_for_a_rolled_over_statement_never_goes_to_an_older_bill(admin_client):
    account, session = make_account(admin_client)["account_number"], _session()
    older, rolled_over, newest = (make_bill(admin_client, bill_type="utility", account_number=account) for _ in range(3))
    for bill, status in ((older, "unpaid"), (rolled_over, "rolled_over"), (newest, "paid")):
        sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    assert _settle("bill", rolled_over["id"], session, 10000) == "unapplied"
    assert len(held(admin_client, session)) == 1
    assert sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", older["id"]) == ("unpaid", None)


def test_money_for_something_no_longer_on_file_is_held(admin_client):
    session = _session()
    assert _settle("reservation", 999999999, session, 100) == "unapplied"
    [kept] = [p for p in ok(admin_client.get("/api/payments/unapplied")) if p["session_id"] == session]
    assert kept["reason"] == "facility reservation is no longer on file"


def test_money_for_a_rolled_over_statement_skips_a_newer_one_that_is_settled(admin_client):
    account = make_account(admin_client)["account_number"]
    rolled_over, owed, settled = (make_bill(admin_client, bill_type="utility", account_number=account) for _ in range(3))
    for bill, status in ((rolled_over, "rolled_over"), (settled, "paid")):
        sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    assert _settle("bill", rolled_over["id"], _session(), 10000) == "applied"
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", owed["id"]) == ("paid",)


def test_a_captured_payment_of_nothing_leaves_the_bill_as_it_was(admin_client):
    bill, session = make_bill(admin_client), _session()
    assert _settle("bill", bill["id"], session, 0) == "unapplied"
    assert sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"]) == ("unpaid", None)


def _credit_what_is_owed(bill):
    """Credit a payment that states no amount."""
    from app.db import pool
    from app.payments.stripe_routes import _mark_item_paid

    with pool.connection() as conn, conn.transaction():
        assert _mark_item_paid(conn, "bill", bill["id"], _session()) == bill["id"]
    return sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"])


def _payments(bill):
    return sql("SELECT array_agg(amount_cents ORDER BY id) FROM bill_transactions WHERE bill_id = %s", bill["id"])[0]


def test_a_payment_with_no_amount_stated_credits_only_what_is_still_owed(admin_client):
    bill = make_bill(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "40"}))
    assert _credit_what_is_owed(bill) == ("paid", 10000)
    assert _payments(bill) == [4000, 6000]


def test_no_payment_of_nothing_is_written_down(admin_client):
    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = 'partial', amount_paid_cents = 10000 WHERE id = %s", bill["id"])
    assert _credit_what_is_owed(bill) == ("paid", 10000)
    assert _payments(bill) is None


def _stored(bill):
    return sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"])


def test_a_captured_payment_is_credited_from_and_to_its_own_bill(admin_client):
    older = make_bill(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{older['id']}/record-payment", json={"payment_amount": "30"}))
    paid, untouched = make_bill(admin_client), make_bill(admin_client)
    assert _settle("bill", paid["id"], _session(), 10000) == "applied"
    assert [_stored(b) for b in (older, paid, untouched)] == [("partial", 3000), ("paid", 10000), ("unpaid", None)]


@pytest.mark.parametrize(("old_status", "old_number", "new_number"), [
    ("waived", "A-1", "A-1"),        # settled, not rolled over
    ("rolled_over", "A-1", "B-2"),   # the open statement is another account's
    ("rolled_over", "", ""),         # no account ties the two together
])
def test_money_for_a_bill_goes_only_to_the_statement_that_carries_it(admin_client, old_status, old_number, new_number):
    old = make_bill(admin_client, bill_type="utility", account_number=old_number)
    newer = make_bill(admin_client, bill_type="utility", account_number=new_number)
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", old_status, old["id"])
    assert _settle("bill", old["id"], _session(), 10000) == "unapplied"
    assert _stored(newer) == ("unpaid", None)


def test_money_for_a_waived_bill_does_not_follow_another_rolled_over_account(admin_client):
    waived = make_bill(admin_client, bill_type="utility", account_number="A-1")
    rolled_over, carries = (make_bill(admin_client, bill_type="utility", account_number="B-2") for _ in range(2))
    for bill, status in ((waived, "waived"), (rolled_over, "rolled_over")):
        sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    assert _settle("bill", waived["id"], _session(), 10000) == "unapplied"
    assert _stored(carries) == ("unpaid", None)


def test_a_credited_payment_is_not_taken_for_another_that_is_held(admin_client):
    from app.payments.stripe_routes import _is_held_for_staff

    reservation, credited, kept = make_reservation(), _session(), _session()
    assert _settle("reservation", reservation["id"], credited, 8000) == "applied"
    assert _settle("reservation", reservation["id"], kept, 8000) == "unapplied"
    assert (_is_held_for_staff(credited), _is_held_for_staff(kept)) == (False, True)


def test_a_held_payment_puts_its_own_amount_on_the_bill(admin_client):
    reservation, sessions = make_reservation(), [_session(), _session()]
    for session, cents in zip(sessions, (1000, 2500), strict=True):
        assert _settle("reservation", reservation["id"], session, cents) == "unapplied"
    bill = make_bill(admin_client)
    [second] = held(admin_client, sessions[1])
    ok(agree(admin_client, "POST", f"/api/payments/unapplied/{second['id']}/resolve",
             json={"action": "apply_to_bill", "reference_number": bill["reference_number"]}))
    assert sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"]) == ("partial", 2500)
