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



"""What applicants can change about an application before they send it."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import attach, catch_mail, set_status, sign_up
from tests.support.questions import agree


@pytest.fixture()
def draft(admin_client, applicant_client):
    return make_permit(admin_client, applicant_client, save_as_draft=True)


def choose(client, draft, number):
    return client.patch(f"/api/permits/{draft['id']}/draft", json={"prerequisite_permit_id": number})


def prerequisites(permit):
    return [lp["permit_id"] for lp in permit["linked_permits"] if lp["direction"] == "prerequisite"]


def test_the_prerequisite_of_a_draft_can_be_chosen_changed_and_removed(admin_client, applicant_client, draft):
    first, second = (make_permit(admin_client, applicant_client)["id"] for _ in range(2))
    for number, expected in ((first, [first]), (first, [first]), (second, [second]), (None, []), (None, [])):
        assert prerequisites(ok(choose(applicant_client, draft, number))) == expected
    ok(choose(applicant_client, draft, first))
    saved = ok(applicant_client.patch(f"/api/permits/{draft['id']}/draft", json={"project_name": "Yard"}))
    assert prerequisites(saved) == [first]


def test_only_the_prerequisite_the_form_shows_is_replaced(admin_client, applicant_client, draft):
    first, second, third = (make_permit(admin_client, applicant_client)["id"] for _ in range(3))
    for number in (first, second):
        ok(applicant_client.post(f"/api/permits/{draft['id']}/links", json={"related_permit_id": number, "relationship": "enabled_by"}))
    assert sorted(prerequisites(ok(choose(applicant_client, draft, third)))) == [second, third]


def test_applicants_cannot_choose_or_replace_someone_elses_permit(admin_client, applicant_client, api_app, draft):
    mine, theirs = make_permit(admin_client, applicant_client)["id"], make_permit(admin_client, sign_up(api_app))["id"]
    assert choose(applicant_client, draft, theirs).status_code == 403
    assert prerequisites(ok(choose(admin_client, draft, theirs))) == [theirs]
    for number in (mine, None):
        assert choose(applicant_client, draft, number).status_code == 403
    assert prerequisites(ok(applicant_client.get(f"/api/permits/{draft['id']}"))) == [theirs]


def test_a_prerequisite_must_be_another_permit_that_exists(applicant_client, draft):
    assert choose(applicant_client, draft, draft["id"]).status_code == 400
    assert choose(applicant_client, draft, 999999).status_code == 400


def test_the_prerequisite_is_fixed_once_the_city_has_the_application(admin_client, applicant_client, draft):
    other = make_permit(admin_client, applicant_client)["id"]
    set_status(draft, "needs_info")
    assert choose(applicant_client, draft, other).status_code == 409


def test_applicants_can_remove_their_own_file_from_a_draft(admin_client, applicant_client, draft, monkeypatch):
    ok(attach(applicant_client, draft), 201)
    ok(attach(admin_client, draft, name="city.pdf"), 201)
    mine, citys = (r[0] for r in sql("SELECT array_agg(ARRAY[id] ORDER BY id) FROM permit_documents WHERE permit_id = %s", draft["id"])[0])
    sent = catch_mail(monkeypatch)
    url = f"/api/permits/{draft['id']}/documents"
    assert [d["id"] for d in ok(agree(applicant_client, "DELETE", f"{url}/{mine}"))["documents"]] == [citys]
    assert agree(applicant_client, "DELETE", f"{url}/{citys}").status_code == 403
    assert sent == []  # the city has not received the application


def test_only_the_drafts_own_prerequisite_is_replaced(admin_client, applicant_client, draft):
    first, second, neighbor = (make_permit(admin_client, applicant_client)["id"] for _ in range(3))
    other = make_permit(admin_client, applicant_client, save_as_draft=True)
    ok(choose(applicant_client, other, first))
    ok(applicant_client.post(f"/api/permits/{neighbor}/links", json={"related_permit_id": draft["id"], "relationship": "related"}))
    links = sql("SELECT array_agg(id ORDER BY id) FROM permit_links")[0]
    assert prerequisites(ok(choose(applicant_client, draft, second))) == [second]
    assert sql("SELECT array_agg(id ORDER BY id) FROM permit_links")[0][:2] == links


def test_moving_one_draft_leaves_the_checked_parcels_of_others(admin_client, applicant_client, draft):
    other = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET parcel_verified_by = 'clerk'")
    ok(applicant_client.patch(f"/api/permits/{draft['id']}/draft", json={"property_address": "77 New St"}))
    assert [sql("SELECT parcel_verified_by FROM permits WHERE id = %s", p["id"])[0] for p in (draft, other)] == ["", "clerk"]


def test_one_persons_drafts_do_not_count_for_another(admin_client, applicant_client, api_app, draft, monkeypatch):
    monkeypatch.setattr("app.modules.permits.applications.applying._MAX_DRAFTS_PER_USER", 1)
    make_permit(admin_client, sign_up(api_app), save_as_draft=True)
