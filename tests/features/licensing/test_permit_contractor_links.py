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
"""Bills for licenses, registrations and inspections that are up for renewal."""

"""Which contractor a permit names after staff change its contractor fields."""

import pytest

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import make_contractor
from tests.support.questions import agree


def named(permit):
    return permit["contractor_id"], permit["contractor_name"], permit["contractor_license"]


@pytest.fixture
def registered(admin_client):
    """Two registrations: what a permit linked to each one shows."""
    return {
        key: (make_contractor(admin_client, business_name=name, license_number=number)["id"], name, number)
        for key, name, number in (("a", "Ash Builders", "A-1"), ("b", "Birch Builders", "B-2"))
    }


def edit(admin, permit, **change):
    return named(ok(admin.patch(f"/api/permits/{permit['id']}", json=change)))


@pytest.mark.parametrize(("change", "expected"), [
    ({"contractor_id": 0}, (None, "", "")),
    ({"contractor_license": "B-2"}, "b"),
    # Staff chose to keep this registration, so it supplies the license.
    ({"contractor_id": "a", "contractor_license": "B-2"}, "a"),
    ({"contractor_name": "", "contractor_license": ""}, (None, "", "")),
    ({"contractor_name": "", "contractor_license": "B-2"}, "b"),
])
def test_editing_a_linked_permit(admin_client, applicant_client, registered, change, expected):
    permit = make_permit(admin_client, applicant_client, contractor_id=registered["a"][0])
    if "contractor_id" in change and change["contractor_id"] in registered:
        change = {**change, "contractor_id": registered[change["contractor_id"]][0]}
    assert edit(admin_client, permit, **change) == (registered[expected] if isinstance(expected, str) else expected)


@pytest.mark.parametrize(("change", "expected"), [
    ({"contractor_id": None}, (None, "", "")),
    ({"contractor_name": "Pat Homes"}, (None, "Pat Homes", "NEW-1")),
    ({"contractor_license": "NEW-2"}, (None, "Handy Pat", "NEW-2")),
    ({"contractor_name": "New Co", "contractor_license": ""}, (None, "New Co", "")),
])
def test_editing_a_permit_with_an_unregistered_contractor(admin_client, applicant_client, change, expected):
    permit = make_permit(admin_client, applicant_client, contractor_name="Handy Pat", contractor_license="NEW-1")
    assert edit(admin_client, permit, **change) == expected


def test_an_unrelated_edit_does_not_link_a_later_registration(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, contractor_name="Handy Pat", contractor_license="NEW-1")
    make_contractor(admin_client, license_number="NEW-1")
    # Adding a registration links the permits waiting for it. Staff have since unlinked this one.
    sql("UPDATE permits SET contractor_id = NULL, contractor_name = 'Handy Pat' WHERE id = %s", permit["id"])
    assert edit(admin_client, permit, project_description="Deck") == (None, "Handy Pat", "NEW-1")


MINE, REGISTRY = "/api/permits/contractors/mine", "/api/permits/contractors"


@pytest.fixture
def taken(applicant_client):
    """Somebody registers the license number of a contractor who is not registered yet."""
    body = {"license_number": f"SQ-{uid()}", "business_name": "Not Them", "insurance_expires_at": "2099-12-31"}
    return ok(applicant_client.post(MINE, json=body), 201)["contractor"]


def test_a_license_number_somebody_registered_does_not_hold_up_permits_until_staff_review_it(admin_client, taken):
    number = taken["license_number"]

    def names_the_number():
        permit = make_permit(admin_client, admin_client, fee="", contractor_name="Real Builders", contractor_license=number.lower())
        issued = admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "issued"})
        return named(permit), issued.status_code

    assert names_the_number() == ((None, "Real Builders", number.lower()), 200)
    ok(admin_client.patch(f"{REGISTRY}/{taken['id']}", json={"notes": "Called them", "status": "pending"}))
    assert names_the_number() == ((None, "Real Builders", number.lower()), 200)
    ok(agree(admin_client, "PATCH", f"{REGISTRY}/{taken['id']}", json={"status": "suspended"}))
    assert names_the_number() == ((taken["id"], "Not Them", number), 409)


def test_a_reviewed_contractor_cannot_leave_the_check_by_changing_something(admin_client, applicant_client, taken):
    def found(number):
        return ok(admin_client.get(f"{REGISTRY}/check", params={"license": number}))["matched"]

    ok(admin_client.patch(f"{REGISTRY}/{taken['id']}", json={"status": "active"}))
    number = taken["license_number"]
    # Lapsed insurance still shows on permits while the change waits for review.
    ok(agree(applicant_client, "PATCH", MINE, json={"insurance_expires_at": "2020-01-01", "license_number": number.lower()}))
    assert found(number)
    # Another number is one nobody has reviewed.
    ok(agree(applicant_client, "PATCH", MINE, json={"license_number": f"{number}-2"}))
    assert not found(f"{number}-2")
    ok(agree(applicant_client, "PATCH", MINE, json={"phone": "555-010-0100"}))
    assert not found(f"{number}-2")
    # The city's own list vouches for the numbers in it.
    file = {"file": ("c.csv", f"license_number,business_name\n{number}-2,Oakridge Builders\n".encode(), "text/csv")}
    ok(agree(admin_client, "POST", f"{REGISTRY}/import-csv", files=file))
    assert found(f"{number}-2")
