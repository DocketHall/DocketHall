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


"""Applicants cannot learn about other people's registrations by trying ids."""

import pytest
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import make_contractor, sign_up


@pytest.fixture()
def draft(admin_client, api_app):
    person = sign_up(api_app)
    return person, make_permit(admin_client, person, save_as_draft=True)


def choose(client, permit, contractor):
    return client.patch(f"/api/permits/{permit['id']}/draft", json={"contractor_id": contractor})


def test_a_registration_that_is_not_active_looks_like_one_that_does_not_exist(admin_client, draft):
    person, permit = draft
    contractor = make_contractor(admin_client, business_name="Suspended Co")["id"]
    sql("UPDATE contractor_licenses SET status = 'suspended' WHERE id = %s", contractor)
    unknown = choose(person, permit, 999999)
    hidden = choose(person, permit, contractor)
    assert (hidden.status_code, hidden.json()) == (unknown.status_code, unknown.json()) == (400, unknown.json())


def test_an_applicant_can_choose_an_active_registration_or_their_own(admin_client, draft):
    person, permit = draft
    contractor = make_contractor(admin_client)["id"]
    assert ok(choose(person, permit, contractor))["contractor_name"] == "Oakridge Builders"
    sql("UPDATE contractor_licenses SET status = 'suspended', user_id = %s WHERE id = %s", person.user["id"], contractor)
    other = make_contractor(admin_client, business_name="Elm Electric")["id"]
    ok(choose(person, permit, other))
    assert ok(choose(person, permit, contractor))["contractor_name"] == "Oakridge Builders"
