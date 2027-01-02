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

"""Joining a permit whose contractor was only typed to a registration."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import catch_mail, make_contractor, set_status, sign_up

TYPED = {"contractor_name": "Elm Builders, LLC", "contractor_license": "BC-77"}


@pytest.fixture
def permit(admin_client, applicant_client):
    make_contractor(admin_client, business_name="Oak Electric")  # nobody means this one
    return make_permit(admin_client, applicant_client, **TYPED)


def read(client, permit):
    return ok(client.get(f"/api/permits/{permit['id']}"))


def link(admin, permit):
    now = read(admin, permit)
    return now["contractor_id"], now["contractor_standing"]


def matches(client, permit):
    return ok(client.get(f"/api/permits/{permit['id']}/contractor-matches"))


def unreviewed(contractor):
    """As when somebody registers online."""
    sql("UPDATE contractor_licenses SET status = 'pending', license_checked = FALSE WHERE id = %s RETURNING id", contractor["id"])


def test_registrations_with_the_typed_license_or_name_are_suggested(admin_client, permit):
    name = make_contractor(admin_client, business_name="ELM BUILDERS INC.")
    revoked = make_contractor(admin_client, business_name="Elm Builders")
    sql("UPDATE contractor_licenses SET status = 'revoked' WHERE id = %s RETURNING id", revoked["id"])
    make_contractor(admin_client, business_name="Elmwood Builders")
    number = make_contractor(admin_client, business_name="Zed Roofing", license_number="bc-77", status="pending")
    unreviewed(number)
    found = matches(admin_client, permit)
    assert [(m["id"], m["same_license"], m["status"]) for m in found["matches"]] == [(number["id"], True, "pending"), (name["id"], False, "active")]
    assert found["can_register"] is True


def test_a_permit_without_a_name_or_license_matches_nothing(admin_client, applicant_client):
    make_contractor(admin_client, business_name="LLC")
    permit = make_permit(admin_client, applicant_client, performed_by="contractor")
    assert matches(admin_client, permit)["matches"] == []


def test_staff_link_a_suggestion(admin_client, permit):
    contractor = make_contractor(admin_client, business_name="Elm Builders")
    changed = ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"contractor_id": contractor["id"]}))
    assert (changed["contractor_id"], changed["contractor_standing"]) == (contractor["id"], "registered")


def test_registering_what_was_typed_waits_for_review_and_then_counts(admin_client, permit):
    url = f"/api/permits/{permit['id']}/register-contractor"
    made = ok(admin_client.post(url))
    assert made["contractor_standing"] == "pending" and made["contractor_name"] == TYPED["contractor_name"]
    assert sql("SELECT status, license_checked, license_number FROM contractor_licenses WHERE id = %s", made["contractor_id"])[:3] == ("pending", False, "BC-77")
    assert admin_client.post(url).status_code == 409
    ok(admin_client.patch(f"/api/permits/contractors/{made['contractor_id']}", json={"status": "active"}))
    assert link(admin_client, permit) == (made["contractor_id"], "registered")


def test_registering_needs_a_name_a_license_and_one_that_is_free(admin_client, applicant_client, permit):
    nameless = make_permit(admin_client, applicant_client, contractor_license="BC-78")
    assert admin_client.post(f"/api/permits/{nameless['id']}/register-contractor").status_code == 400
    unreviewed(make_contractor(admin_client, license_number="bc-77", status="pending"))
    assert admin_client.post(f"/api/permits/{permit['id']}/register-contractor").status_code == 409
    assert link(admin_client, permit) == (None, "not_registered")
    assert admin_client.post("/api/permits/999999/register-contractor").status_code == 404


def test_approval_links_the_open_permits_that_gave_the_license(admin_client, applicant_client, permit):
    closed, other = make_permit(admin_client, applicant_client, **TYPED), make_permit(admin_client, applicant_client, **TYPED | {"contractor_license": "BC-9"})
    set_status(closed, "closed")
    contractor = make_contractor(admin_client, license_number="bc-77", business_name="Elm Builders", status="pending")
    unreviewed(contractor)
    assert link(admin_client, permit) == (None, "not_registered")
    ok(admin_client.patch(f"/api/permits/contractors/{contractor['id']}", json={"phone": "651-555-0100"}))
    assert link(admin_client, permit) == (None, "not_registered")
    ok(admin_client.patch(f"/api/permits/contractors/{contractor['id']}", json={"status": "active"}))
    assert link(admin_client, permit) == (contractor["id"], "registered")
    assert sql("SELECT note FROM permit_activity_log WHERE permit_id = %s AND action = 'Contractor Linked'", permit["id"])[0] == "Elm Builders (bc-77) is registered now"
    assert read(admin_client, closed)["contractor_id"] is None and read(admin_client, other)["contractor_id"] is None


def test_a_contractor_staff_add_is_linked_at_once_unless_it_waits(admin_client, applicant_client, permit):
    other = make_permit(admin_client, applicant_client, **TYPED | {"contractor_license": "BC-9"})
    added = make_contractor(admin_client, license_number="BC-77")
    make_contractor(admin_client, license_number="BC-9", status="pending")
    assert link(admin_client, permit)[0] == added["id"]
    assert read(admin_client, other)["contractor_id"] is None


def test_an_invitation_goes_to_the_contractor(admin_client, permit, monkeypatch):
    sent = catch_mail(monkeypatch)
    url = f"/api/permits/{permit['id']}/invite-contractor"
    assert ok(admin_client.post(url, json={"email": "elm@example.com"})) == {"told": "elm@example.com was emailed."}
    [(to, subject, body)] = sent
    assert to == ["elm@example.com"] and subject.startswith("Register as a contractor with ")
    assert permit["permit_number"] in body and "license number BC-77" in body
    assert sql("SELECT note FROM permit_activity_log WHERE permit_id = %s AND action = 'Contractor Invited'", permit["id"])[0] == "Asked elm@example.com to register"
    for wrong in ("", "elm"):
        assert admin_client.post(url, json={"email": wrong}).status_code in (400, 422)
    assert len(sent) == 1


def test_no_more_than_three_invitations_a_day(admin_client, permit, monkeypatch):
    sent = catch_mail(monkeypatch)
    monkeypatch.setattr("app.limits.public_limits.is_rate_limiting_enabled", lambda: True)
    url = f"/api/permits/{permit['id']}/invite-contractor"
    assert [admin_client.post(url, json={"email": "elm@example.com"}).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert len(sent) == 3


def test_a_registered_contractor_is_not_invited(admin_client, applicant_client, monkeypatch):
    permit = make_permit(admin_client, applicant_client, contractor_id=make_contractor(admin_client)["id"])
    sent = catch_mail(monkeypatch)
    assert admin_client.post(f"/api/permits/{permit['id']}/invite-contractor", json={"email": "elm@example.com"}).status_code == 409
    assert sent == []


def test_who_may_do_it(api_app, applicant_client, permit):
    url = f"/api/permits/{permit['id']}"
    clerk = sign_up(api_app, "non_admin_staff", "permits.manage")
    assert matches(clerk, permit)["can_register"] is False
    assert clerk.post(f"{url}/register-contractor").status_code == 403
    assert applicant_client.get(f"{url}/contractor-matches").status_code == 403
    assert applicant_client.post(f"{url}/register-contractor").status_code == 403
    assert applicant_client.post(f"{url}/invite-contractor", json={"email": "elm@example.com"}).status_code == 403
