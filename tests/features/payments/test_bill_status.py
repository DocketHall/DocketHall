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
"""Source rules for billing that no request could show."""
"""An open bill's status follows its amounts, and what is owed is the same everywhere."""

import pytest

from app.text.words import in_sentence
from tests.support.payments import make_bill, ok, sql
from tests.support.questions import agree

BILLS = "/api/payments/bills"


def a_bill(admin, paid="", **over):
    bill = make_bill(admin, amount_due="100", **over)
    if paid:
        ok(admin.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": paid, "payment_method": "Cash"}))
    return bill


@pytest.mark.parametrize(("paid", "change", "status", "balance"), [
    ("50", {"amount_due": "50"}, "paid", "$0.00"),
    ("50", {"amount_due": "50.01"}, "partial", "$0.01"),
    ("50", {"amount_paid": "0"}, "unpaid", "$100.00"),
    ("50", {"amount_paid": "100"}, "paid", "$0.00"),
    ("", {"amount_paid": "25"}, "partial", "$75.00"),
    ("50", {"notes": "Called"}, "partial", "$50.00"),
    ("50", {"payment_status": "unpaid"}, "partial", "$50.00"),
    ("50", {"payment_status": "paid"}, "paid", "$0.00"),
    ("50", {"payment_status": "waived"}, "waived", "$0.00"),
])
def test_a_corrected_amount_decides_the_status(admin_client, paid, change, status, balance):
    bill = a_bill(admin_client, paid)
    saved = ok(agree(admin_client, "PATCH", f"{BILLS}/{bill['id']}", json=change))
    assert (saved["payment_status"], saved["balance_due"]) == (status, balance)
    assert bool(saved["paid_at"]) == (status == "paid")


def test_a_waived_bill_stays_waived_when_its_amount_is_corrected(admin_client):
    bill = a_bill(admin_client)
    ok(agree(admin_client, "PATCH", f"{BILLS}/{bill['id']}", json={"payment_status": "waived"}))
    saved = ok(admin_client.patch(f"{BILLS}/{bill['id']}", json={"amount_due": "80"}))
    assert (saved["payment_status"], saved["balance_due"]) == ("waived", "$0.00")


@pytest.mark.parametrize("status", ["paid", "waived", "refunded", "rolled_over", "certified_to_tax"])
def test_a_bill_that_is_not_open_takes_no_payment(admin_client, status):
    bill = a_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    refused = admin_client.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": "5"})
    assert (refused.status_code, refused.json()["detail"]) == (409, f"No payment can be recorded, because this bill is {in_sentence('bill_status', status)}")
