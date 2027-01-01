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

"""Waiting for something another thread or session does, instead of sleeping for a guessed time."""

"""Two people, or a person and Stripe, change the same money at the same moment. The second sees what the first did."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from app.payments import stripe_api

from tests.support.payments import deliver, event, held, make_bill, make_permit, make_registration, make_reservation, meanwhile, ok, sql
from tests.support.questions import agree
from tests.support.waiting import blocked_sessions, wait_until

BILLS = "/api/payments/bills"


def both(bill, call):
    """The answers to `call`, made twice while the bill is held, so that neither can finish before the other has begun."""
    from app.db import pool

    with ThreadPoolExecutor(2) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute("SELECT 1 FROM municipal_bills WHERE id = %s FOR UPDATE", (bill["id"],))
            jobs = [threads.submit(call) for _ in range(2)]
            wait_until(lambda: blocked_sessions() + sum(job.done() for job in jobs) >= 2, "the requests never reached the bill")
        return [job.result() for job in jobs]


def paid(bill):
    return tuple(sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"]))


def test_a_bill_paid_twice_over_the_counter_is_paid_once(admin_client):
    bill = make_bill(admin_client)
    answers = both(bill, lambda: admin_client.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": "100.00"}))
    assert sum(res.status_code == 200 for res in answers) == 1, [res.text for res in answers]
    assert paid(bill) == ("paid", 10000)


@pytest.mark.parametrize("what", ["refund", "reopen"])
def test_money_is_given_back_once(admin_client, what):
    bill = make_bill(admin_client)
    ok(admin_client.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": "100.00"}))
    body = {"json": {"refund_amount": "100.00"}} if what == "refund" else {"reason": "Paid by mistake"}
    answers = both(bill, lambda: agree(admin_client, "POST", f"{BILLS}/{bill['id']}/{what}", **body))
    assert sum(res.status_code == 200 for res in answers) == 1, [res.text for res in answers]
    given = sql("SELECT COALESCE(sum(amount_cents), 0) FROM bill_transactions WHERE bill_id = %s AND kind <> 'payment'", bill["id"])[0]
    assert abs(given) == 10000


def test_a_late_fee_is_charged_once(admin_client):
    bill = make_bill(admin_client, due_date="2020-01-01")
    # Without holding the bill: a run leaves out what somebody else is changing.
    with ThreadPoolExecutor(2) as threads:
        for _ in range(2):
            threads.submit(agree, admin_client, "POST", f"{BILLS}/apply-late-fees", json={"bill_type": "citation", "flat_fee": "10"})
    assert sql("SELECT amount_due_cents FROM municipal_bills WHERE id = %s", bill["id"])[0] == 11000


def test_a_permit_paid_a_moment_earlier_keeps_the_second_payment_for_staff(admin_client, applicant_client, anon_client, monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    permit = make_permit(admin_client, applicant_client)
    body = event("permit", permit["id"], 10000)
    res = meanwhile("UPDATE permits SET payment_status = 'paid' WHERE id = %s", (permit["id"],), lambda: deliver(anon_client, body))
    assert res.status_code == 200
    assert [p["amount_cents"] for p in held(admin_client, body["data"]["object"]["id"])] == [10000]
    assert sql("SELECT count(*) FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'payment'", permit["id"])[0] == 0


@pytest.mark.parametrize("change", ["payment_status = 'paid'", "status = 'cancelled'"])
@pytest.mark.parametrize("kind", ["reservation", "program_registration"])
def test_a_booking_paid_or_cancelled_a_moment_earlier_keeps_the_payment_for_staff(admin_client, anon_client, monkeypatch, kind, change):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    booked, table = (
        (make_reservation(fee_cents=5000), "facility_reservations") if kind == "reservation"
        else (make_registration(admin_client, anon_client, fee="$50.00"), "program_registrations")
    )
    body = event(kind, booked["id"], 5000)
    assert meanwhile(f"UPDATE {table} SET {change} WHERE id = %s", (booked["id"],), lambda: deliver(anon_client, body)).status_code == 200
    assert [p["amount_cents"] for p in held(admin_client, body["data"]["object"]["id"])] == [5000]
    state = sql(f"SELECT status, payment_status FROM {table} WHERE id = %s", booked["id"])
    assert ("cancelled" in state, "paid" in state) == ("cancelled" in change, "paid" in change)
