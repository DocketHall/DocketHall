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
"""What differs from one type of bill to the next, and what does not depend on its module."""

import pytest

from app.payments.bills import bill_ledger_route, bill_types_allowed_for, lookup_hint
from tests.support.payments import make_bill, ok, turn_off

BILLS = "/api/payments/bills"


@pytest.mark.parametrize(("permission", "types"), [
    ("settings.manage", {"utility", "citation", "license", "misc"}),
    ("utilities.manage", {"utility"}),
    ("citations.manage", {"citation"}),
    ("licensing.manage", {"license", "misc"}),
    ("permits.review", set()),
])
def test_each_permission_opens_its_own_bills(permission, types):
    assert bill_types_allowed_for({"permissions": [permission]}) == types


@pytest.mark.parametrize(("bill_type", "page"), [
    ("utility", "utilities-manage/ledger"), ("citation", "citations-manage"),
    ("license", "license-fees"), ("misc", "license-fees"), ("", "license-fees"),
])
def test_staff_are_sent_to_the_page_that_lists_the_bill(bill_type, page):
    assert bill_ledger_route(bill_type) == page


@pytest.mark.parametrize(("bill_type", "amount_counts"), [("utility", True), ("citation", False), ("license", False)])
def test_only_utility_customers_are_told_that_the_amount_will_do(bill_type, amount_counts):
    assert ("the amount billed" in lookup_hint(bill_type, "R-1")) is amount_counts


@pytest.mark.parametrize(("bill_type", "prefix"), [("utility", "UTIL"), ("citation", "CIT"), ("license", "LIC"), ("misc", "FEE")])
def test_a_bill_without_a_number_gets_one_for_its_type(admin_client, bill_type, prefix):
    assert make_bill(admin_client, bill_type=bill_type)["reference_number"].startswith(f"{prefix}-")


@pytest.mark.parametrize(("module", "bill_type"), [("utilities", "utility"), ("citations", "citation"), ("licensing", "license")])
def test_staff_still_handle_the_bills_of_a_module_that_is_off(admin_client, module, bill_type):
    bill = make_bill(admin_client, bill_type=bill_type)
    turn_off(module)
    assert [b["id"] for b in ok(admin_client.get(BILLS, params={"q": bill["reference_number"]}))] == [bill["id"]]
    paid = ok(admin_client.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": "100.00"}))
    assert paid["payment_status"] == "paid"
