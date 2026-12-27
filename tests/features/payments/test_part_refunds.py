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
"""Giving back part of what was paid, to the cent."""

import pytest

from tests.support.payments import account, make_account, make_bill, ok, sql
from tests.support.questions import agree


def pay(admin, bill, amount):
    return ok(admin.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": amount}))


def refund(admin, bill, amount, **over):
    return agree(admin, "POST", f"/api/payments/bills/{bill['id']}/refund", json={"refund_amount": amount, "refund_method": "check", **over})


def test_parts_can_be_refunded_until_nothing_is_left(admin_client):
    bill = make_bill(admin_client, amount_due="$100.01")
    pay(admin_client, bill, "100.01")
    for amount, left, status in (("33.34", "$66.67", "partial"), ("33.33", "$33.34", "partial"), ("33.34", "$0.00", "unpaid")):
        done = ok(refund(admin_client, bill, amount))
        assert (done["amount_paid"], done["payment_status"]) == (left, status)
    assert refund(admin_client, bill, "0.01").status_code in (400, 409)
    assert sql("SELECT sum(amount_cents) FROM bill_transactions WHERE bill_id = %s AND kind = 'refund'", bill["id"])[0] == 10001


@pytest.mark.parametrize("amount", ["0", "-5", "40.01", "lots"])
def test_a_refund_of_nothing_or_of_more_than_was_paid_changes_nothing(admin_client, amount):
    bill = make_bill(admin_client)
    pay(admin_client, bill, "40")
    assert refund(admin_client, bill, amount).status_code in (400, 422)
    assert sql("SELECT amount_paid_cents, payment_status FROM municipal_bills WHERE id = %s", bill["id"]) == (4000, "partial")
    assert sql("SELECT count(*) FROM bill_transactions WHERE bill_id = %s AND kind = 'refund'", bill["id"])[0] == 0


def test_a_part_refund_is_owed_again_on_the_water_account(admin_client):
    made = make_account(admin_client)
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"], amount_due="$80.45")
    owed = account(made["id"])["previous_balance"]
    pay(admin_client, bill, "80.45")
    ok(refund(admin_client, bill, "20.15"))
    assert round(account(made["id"])["previous_balance"] - (owed - 80.45), 2) == 20.15
