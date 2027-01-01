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

"""A utility bill belongs to the account with its number, and what only one type of bill has goes with the bill."""
from tests.support.payments import make_account, make_bill, ok, sql, stored_bill


def test_a_new_account_takes_over_the_bills_with_its_number(admin_client):
    bill = make_bill(admin_client, bill_type="utility", account_number="w-9")
    other = make_bill(admin_client, bill_type="utility", account_number="W-10")
    fine = make_bill(admin_client, account_number="W-9")
    assert stored_bill(bill["id"])["utility_account_id"] is None
    made = make_account(admin_client, "W-9")
    assert [stored_bill(b["id"])["utility_account_id"] for b in (bill, other, fine)] == [made["id"], None, None]


def test_a_bill_follows_the_number_that_staff_correct(admin_client):
    first, second = make_account(admin_client, "W-1"), make_account(admin_client, "W-2")
    bill = make_bill(admin_client, bill_type="utility", account_number="W-1")
    url = f"/api/payments/bills/{bill['id']}"
    assert stored_bill(bill["id"])["utility_account_id"] == first["id"]
    ok(admin_client.patch(url, json={"account_number": "w-2"}))
    assert stored_bill(bill["id"])["utility_account_id"] == second["id"]
    ok(admin_client.patch(url, json={"account_number": "W-3"}))
    assert stored_bill(bill["id"])["utility_account_id"] is None


def test_a_deleted_bill_takes_its_parts_along(admin_client):
    bill = make_bill(admin_client, bill_type="utility")
    sql("INSERT INTO utility_statements (bill_id) VALUES (%s)", bill["id"])
    sql("DELETE FROM municipal_bills WHERE id = %s", bill["id"])
    assert sql("SELECT count(*) FROM utility_statements")[0] == 0
