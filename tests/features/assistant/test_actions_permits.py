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


"""Permits, inspections, fees, parcels and bills changed through the assistant."""

import pytest

from tests.support.assistant import agreed, done, refused, sql
from tests.support.payments import make_permit


@pytest.fixture()
def permit(admin_client):
    return make_permit(admin_client, admin_client)


def add(client, path, **body):
    res = client.post(f"/api/permits/admin/{path}", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


@pytest.mark.parametrize("tool,args,error", [
    ("get_permit_details", {}, "Permit 'PRM-0' not found"),
    ("schedule_inspection", {}, "Permit 'PRM-0' not found"),
    ("update_permit_status", {"status": "closed"}, "Permit 'PRM-0' not found"),
    ("add_permit_fee", {"description": "Extra", "amount_dollars": 5}, "Permit PRM-0 not found"),
    ("send_permit_message", {"body": "Hello"}, "Permit PRM-0 not found"),
])
def test_a_permit_that_does_not_exist_is_named_in_the_refusal(admin_client, tool, args, error):
    assert refused(tool, permit_number="PRM-0", **args) == error


def test_a_fee_of_exactly_a_million_dollars_is_accepted(permit):
    added = agreed("add_permit_fee", permit_number=permit["permit_number"], description="Impact", amount_dollars=1_000_000)
    assert added["amount_cents"] == 100_000_000


def test_a_utility_bill_of_exactly_a_million_dollars_is_accepted(admin_client):
    assert done("create_utility_bill", payer_name="Pat", amount_due="1000000")["amount_due"] == "$1,000,000.00"


@pytest.mark.parametrize("type_name,use_name,error", [
    ("Retired", "Shed", "Permit type 'Retired' not found. Available types: "),
    ("Fence", "Old", "Permit use 'Old' not found. Available uses for Fence: New"),
    ("Fence", "Porch", "Permit use 'Porch' not found. Available uses for Fence: New"),
])
def test_only_the_active_types_and_their_own_active_uses_can_be_applied_for(admin_client, type_name, use_name, error):
    fence, deck, retired = (add(admin_client, "types", name=n) for n in ("Fence", "Deck", "Retired"))
    add(admin_client, "uses", permit_type_id=fence, name="New", fee_amount="$5.00")
    old = add(admin_client, "uses", permit_type_id=fence, name="Old", fee_amount="$5.00")
    add(admin_client, "uses", permit_type_id=deck, name="Porch", fee_amount="$5.00")
    sql("UPDATE permit_uses SET is_active = FALSE WHERE id = %s", old)
    sql("UPDATE permit_types SET is_active = FALSE WHERE id = %s", retired)
    problem = refused("create_permit", permit_type_name=type_name, permit_use_name=use_name,
                      applicant_name="Pat", property_address="1 Main", description="Work")
    # Other types may be listed after the first, but no other use may be.
    assert problem.startswith(error) if type_name == "Retired" else problem == error


@pytest.mark.parametrize("args,error", [
    ({"result": "maybe"}, "Invalid inspection result 'maybe'. Must be one of:"),
    ({}, "No fields provided"),
    ({"notes": "n"}, "Inspection #999999 not found"),
])
def test_an_inspection_change_is_refused_with_its_reason(admin_client, args, error):
    assert refused("update_inspection", inspection_id=999999, **args).startswith(error)


def test_an_inspection_is_changed_by_its_own_id(admin_client, permit):
    other = make_permit(admin_client, admin_client)
    done("schedule_inspection", permit_number=permit["permit_number"], inspection_type="Footing")
    second = done("schedule_inspection", permit_number=other["permit_number"], inspection_type="Framing")["inspection_id"]
    assert done("update_inspection", inspection_id=second, notes="Ready")["inspection_type"] == "Framing"
    assert sql("SELECT notes FROM permit_inspections WHERE id = %s", second) == [("Ready",)]


def test_a_second_parcel_can_be_added(admin_client):
    done("create_parcel", parcel_id="A-1", address="1 Main")
    done("create_parcel", parcel_id="A-2", address="2 Main")
    assert sql("SELECT count(*) FROM permit_parcels WHERE parcel_id IN ('A-1', 'A-2')") == [(2,)]


def test_changing_a_record_needs_something_to_change(admin_client):
    record = done("create_public_record", title="Budget")["record_id"]
    assert refused("update_public_record", doc_id=record) == "No fields provided to update"
