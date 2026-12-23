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


"""The renewals list and property history respect bill permissions and switched-off features."""

import pytest
from tests.support.payments import clerk, ok, sql, turn_off

URL = "/api/permits/renewals/upcoming?days=60"


@pytest.fixture()
def billed_contractor(admin_client):
    sql("INSERT INTO contractor_licenses (license_number, business_name, status, email, license_expires_at) "
        "VALUES ('L1', 'Oakridge Builders', 'active', 'oak@example.com', CURRENT_DATE + 10)")
    number = ok(admin_client.get(URL))["items"][0]["bill_reference"]
    sql("INSERT INTO municipal_bills (reference_number, bill_type, payer_name, amount_due_cents, payment_status) "
        "VALUES (%s, 'license', 'Oakridge Builders', 5000, 'paid')", number)


def test_bill_details_need_the_permission_for_that_bill(billed_contractor):
    def bill(client):
        (item,) = ok(client.get(URL))["items"]
        return item["bill_exists"], item["payment_status"], item["bill_amount"]

    assert bill(clerk("permits.manage")) == (True, "", "")
    assert bill(clerk("permits.manage", "licensing.manage")) == (True, "paid", "$50.00")


def test_contractors_leave_the_list_when_licensing_is_off(billed_contractor):
    turn_off("licensing")
    assert ok(clerk("permits.manage").get(URL))["items"] == []


def test_property_history_leaves_out_inspection_programs_when_they_are_off(api_client):
    sql("INSERT INTO recurring_compliance_programs (program_type, property_address, owner_name) VALUES ('Rental', '12 Oak St', 'Olive Owner')")
    client = clerk("permits.manage")

    def programs():
        return ok(client.get("/api/permits/parcels/profile?address=12 Oak St"))["compliance_programs"]

    assert len(programs()) == 1
    sql("""UPDATE core_modules SET features = features || '{"compliance_programs": false}'::jsonb WHERE module_id = 'licensing'""")
    assert programs() == []
