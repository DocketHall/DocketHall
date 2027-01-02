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

"""Who does the work of a permit, whether that contractor is registered, and the permits that ask for a registered one."""
import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import make_contractor, set_status
from tests.support.questions import agree, question

TYPED = {"contractor_name": "Elm Builders", "contractor_license": "BC-77"}


def asks_for(permit, registration):
    sql("UPDATE permit_types SET contractor_registration = %s WHERE id = %s RETURNING id", registration, permit["permit_type_id"])


def read(client, permit):
    return ok(client.get(f"/api/permits/{permit['id']}"))


def who(permit):
    return permit["performed_by"], permit["contractor_standing"]


def holds(admin, permit):
    return [left["text"] for left in ok(admin.get(f"/api/permits/{permit['id']}/next"))["left"]]


@pytest.mark.parametrize(("sent", "expected"), [
    ({"performed_by": "owner"}, ("owner", "owner")),
    ({"performed_by": "contractor", **TYPED}, ("contractor", "not_registered")),
    (TYPED, ("contractor", "not_registered")),
    ({"performed_by": "contractor"}, ("contractor", "not_registered")),
    ({}, ("", "owner")),
])
def test_the_answer_of_the_applicant_is_kept(admin_client, applicant_client, sent, expected):
    permit = make_permit(admin_client, applicant_client, **sent)
    assert who(permit) == expected
    assert who(read(admin_client, permit)) == expected


def test_an_owner_who_does_the_work_names_no_contractor(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, performed_by="owner", **TYPED)
    assert (permit["contractor_name"], permit["contractor_license"], permit["contractor_id"]) == ("", "", None)
    url = f"/api/permits/{permit['id']}"
    named = ok(admin_client.patch(url, json=TYPED))
    assert who(named) == ("contractor", "not_registered") and named["contractor_name"] == "Elm Builders"
    back = ok(admin_client.patch(url, json={"performed_by": "owner"}))
    assert who(back) == ("owner", "owner") and back["contractor_name"] == ""
    kept = ok(admin_client.patch(url, json={"owner_name": "Pat"}))
    assert who(kept) == ("owner", "owner")


def test_a_draft_keeps_the_answer_until_it_is_changed(admin_client, applicant_client):
    draft = make_permit(admin_client, applicant_client, performed_by="owner", save_as_draft=True)
    url = f"/api/permits/{draft['id']}/draft"
    assert who(ok(applicant_client.patch(url, json={"owner_name": "Pat"}))) == ("owner", "owner")
    assert who(ok(applicant_client.patch(url, json=TYPED | {"performed_by": "contractor"}))) == ("contractor", "not_registered")


def test_an_annual_license_does_not_ask(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET permit_kind = 'annual_license' WHERE id = %s RETURNING id", permit["id"])
    assert who(read(admin_client, permit)) == ("", "")
    assert who(ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"performed_by": "owner"}))) == ("", "")


def test_the_standing_follows_the_registration(admin_client, applicant_client):
    contractor = make_contractor(admin_client)
    other = make_permit(admin_client, applicant_client, **TYPED)
    permit = make_permit(admin_client, applicant_client, contractor_id=contractor["id"])
    for status, standing in (("active", "registered"), ("pending", "pending"), ("suspended", "registered")):
        sql("UPDATE contractor_licenses SET status = %s WHERE id = %s RETURNING id", status, contractor["id"])
        assert who(read(admin_client, permit)) == ("contractor", standing)
    assert who(read(admin_client, other)) == ("contractor", "not_registered")


def test_a_typed_license_counts_only_once_staff_have_reviewed_the_registration(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, **TYPED)
    contractor = make_contractor(admin_client, license_number="bc-77")
    sql("UPDATE permits SET contractor_id = NULL WHERE id = %s RETURNING id", permit["id"])
    sql("UPDATE contractor_licenses SET license_checked = FALSE WHERE id = %s RETURNING id", contractor["id"])
    assert read(admin_client, permit)["contractor_standing"] == "not_registered"
    sql("UPDATE contractor_licenses SET license_checked = TRUE WHERE id = %s RETURNING id", contractor["id"])
    assert read(admin_client, permit)["contractor_standing"] == "registered"


@pytest.mark.parametrize(("sent", "text"), [
    (TYPED, "The contractor is not registered with the city: Elm Builders."),
    ({"contractor_license": "BC-77"}, "The contractor is not registered with the city: BC-77."),
    ({"performed_by": "contractor"}, "No contractor is named."),
    ({"performed_by": "owner"}, None),
])
def test_only_a_permit_that_requires_a_registered_contractor_is_held(admin_client, applicant_client, sent, text):
    permit = make_permit(admin_client, applicant_client, **sent)
    set_status(permit, "approved")
    for registration in ("not_needed", "warn", "required"):
        asks_for(permit, registration)
        about = [hold for hold in holds(admin_client, permit) if "contractor" in hold]
        assert about == ([text] if text and registration == "required" else []), registration
        assert read(admin_client, permit)["contractor_registration"] == registration


def test_staff_can_issue_it_anyway_with_a_reason(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, **TYPED)
    asks_for(permit, "required")
    set_status(permit, "approved")
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    url = f"/api/permits/{permit['id']}"
    asked = question(admin_client.patch(url, json={"status": "issued"}))
    assert "The contractor is not registered with the city: Elm Builders." in asked["because"]
    assert ok(agree(admin_client, "PATCH", url, json={"status": "issued"}, reason="Known to the city"))["status"] == "issued"


def test_nothing_is_held_while_contractors_cannot_register(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, **TYPED)
    asks_for(permit, "required")
    set_status(permit, "approved")
    assert [hold for hold in holds(admin_client, permit) if "registered" in hold]
    sql("UPDATE core_modules SET features = features || '{\"contractors\": false}' WHERE module_id = 'permits'")
    assert [hold for hold in holds(admin_client, permit) if "registered" in hold] == []


def test_staff_choose_what_a_category_asks(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    url = f"/api/permits/admin/types/{permit['permit_type_id']}"
    assert ok(admin_client.patch(url, json={"contractor_registration": "required"}))["contractor_registration"] == "required"
    assert ok(admin_client.patch(url, json={"description": "Fences"}))["contractor_registration"] == "required"
    assert admin_client.patch(url, json={"contractor_registration": "sometimes"}).status_code == 422
