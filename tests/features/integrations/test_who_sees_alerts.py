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


"""The deadline list and the bell show each person only the work they may see."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.platform import sign_up
from tests.support.questions import agree


@pytest.fixture()
def late_work(admin_client, anon_client):
    ok(anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "Minutes"}), 201)
    sql("UPDATE public_records_requests SET due_date = '2020-01-01'")
    ok(admin_client.post("/api/complaints", json={"conduct_description": "Tall grass", "subject_property_address": "1 Elm St"}))
    sql("UPDATE complaints SET created_at = now() - interval '1 year'")
    make_permit(admin_client, admin_client)
    sql("UPDATE permits SET status = 'submitted', created_at = now() - interval '1 year', updated_at = now() - interval '1 year'")


RULES = {"records": {"foia_deadline"}, "complaints": {"complaint_resolution"}, "permits": {"permit_review", "permit_decision"}}


@pytest.mark.parametrize(("permissions", "modules"), [
    (["records.manage"], {"records"}), (["complaints.manage"], {"complaints"}), (["permits.manage"], {"permits"}),
    (["records.manage", "permits.manage"], {"records", "permits"}), (["settings.manage"], {"records", "complaints", "permits"}),
])
def test_deadlines_are_listed_only_for_modules_the_reader_manages(late_work, permissions, modules):
    answer = ok(sign_up("non_admin_staff", *permissions).get("/api/sla/alerts"))
    assert {a["module_id"] for a in answer["alerts"]} == modules
    assert answer["summary"]["total"] == len(modules)
    assert set(answer["summary"]["by_rule"]) == set().union(*(RULES[module] for module in modules))


@pytest.mark.parametrize(("permissions", "anonymous", "shown"), [
    (["complaints.manage", "complaints.view_private"], False, "Pat Neighbor"),
    (["complaints.manage", "complaints.view_private"], True, "a resident"),
    (["complaints.manage"], False, "a resident"),
])
def test_the_bell_names_a_complainant_only_to_staff_who_may_know(admin_client, permissions, anonymous, shown):
    ok(admin_client.post("/api/complaints", json={"conduct_description": "Noise", "complainant_name": "Pat Neighbor"}))
    sql("UPDATE complaints SET status = 'submitted', complainant_name = 'Pat Neighbor', is_anonymous = %s", anonymous)
    text = sign_up("non_admin_staff", *permissions).get("/api/notifications/pending").text
    assert "New Complaint" in text
    assert shown in text
    assert ("Pat Neighbor" in text) is (shown == "Pat Neighbor")


def test_the_support_account_can_clear_the_bell_without_leaving_a_trace(api_client, anon_client, monkeypatch):
    """It is not in the city's list of users, so there is nobody to save the choice for."""
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", "support@example.com")
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", "Sup3rS3cretSupport!")
    ok(anon_client.post("/api/login", json={"username": "support@example.com", "password": "Sup3rS3cretSupport!"}))
    ok(anon_client.post("/api/notifications/resolve", json={"item_key": "complaint-1"}))
    ok(agree(anon_client, "POST", "/api/notifications/resolve-all", json={"item_keys": ["complaint-1", "complaint-2"]}))
    assert sql("SELECT count(*) FROM user_notification_resolutions")[0] == 0
