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

from tests.support.payments import make_permit, ok
from tests.support.permits import make_contractor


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
    assert edit(admin_client, permit, project_description="Deck") == (None, "Handy Pat", "NEW-1")
