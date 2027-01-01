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
"""One count of what waits for a person: the page, the header and the assistant read the same items."""

import pytest
from app.accounts import notifications
from app.registry import notification_items

from tests.support.assistant import ADMIN, done, plain, sql
from tests.support.payments import ok
from tests.support.permits import sign_up


def complaints(number, start=0):
    for i in range(start, start + number):
        sql("INSERT INTO complaints (complaint_number, status, subject_property_address, conduct_description) "
            "VALUES (%s, 'submitted', '9 Elm', 'Weeds')", f"C-{i}")


@pytest.fixture
def few(monkeypatch):
    """Three of a kind are read, where the real number would make the test slow."""
    for module in (notification_items, notifications):
        monkeypatch.setattr(module, "MOST_OF_A_KIND", 3)


def pending(client):
    return ok(client.get("/api/notifications/pending"))


def test_the_count_is_whole_up_to_the_limit_and_says_so_past_it(admin_client, few):
    before = pending(admin_client)["count"]
    complaints(3)
    found = pending(admin_client)
    assert (found["count"], found["at_least"]) == (before + 3, False)
    complaints(1, start=3)
    found = pending(admin_client)
    assert (found["count"], found["at_least"]) == (before + 3, True)


def test_addresses_to_verify_are_counted_the_same_way(admin_client, few):
    ask = "INSERT INTO address_verifications (user_id, address_text, household_key, connection, proof_kind, status) VALUES (%s, %s, %s, 'owner', 'lease', 'waiting')"
    for i in range(4):
        assert pending(admin_client)["at_least"] is False, i
        home = sql("INSERT INTO users (username, email, password_hash) VALUES (%s, %s, 'x') RETURNING id", f"r{i}", f"r{i}@example.com")[0][0]
        sql(ask, home, f"{i} Elm", f"{i} elm")
    found = pending(admin_client)
    assert found["at_least"] is True
    assert sum(item["badge"] == "Address to verify" for item in found["items"]) == 3


def test_more_than_twenty_of_a_kind_are_counted(admin_client):
    before = pending(admin_client)["count"]
    complaints(30)
    assert pending(admin_client)["count"] == before + 30


def test_a_part_that_could_not_be_read_makes_the_count_a_least(admin_client, monkeypatch):
    from app.modules.complaints import notifications as complaint_notifications, parts

    def broken(_bell):
        raise RuntimeError("no")

    assert pending(admin_client)["at_least"] is False
    monkeypatch.setattr(complaint_notifications, "complaint_items", broken)
    monkeypatch.setattr(parts, "complaint_items", broken)
    assert pending(admin_client)["at_least"] is True


def test_the_assistant_gives_the_number_in_the_header(admin_client):
    complaints(30)
    sql("INSERT INTO public_works_orders (work_order_number, category, location, description, priority, status) "
        "VALUES ('W-1', 'Road', 'Main', 'Pothole', 'high', 'open')")
    page = pending(admin_client)
    told = done("list_action_items", {**ADMIN, "id": admin_client.get("/api/me").json()["id"]})
    assert told["count"] == page["count"] >= 31
    assert told["count_is_at_least"] is False
    assert told["urgent"] == sum(i["severity"] == "urgent" for i in page["items"]) >= 1
    assert told["by_kind"]["New Complaint"] == 30
    assert [plain(i["title"]) for i in told["items"]] == [i["title"] for i in page["items"][:25]]
    assert len(done("list_action_items", limit=2)["items"]) == 2
    assert len(done("list_action_items", limit=-5)["items"]) == 1
    assert len(done("list_action_items", limit=99)["items"]) == page["count"]
    complaints(30, start=30)
    assert len(done("list_action_items", limit=99)["items"]) == 50


def test_the_assistant_says_when_there_is_more(admin_client, few):
    complaints(4)
    assert done("list_action_items")["count_is_at_least"] is True


def test_a_resolved_item_comes_back_after_ninety_days(admin_client):
    complaints(1)
    (key,) = [i["key"] for i in pending(admin_client)["items"] if i["key"].startswith("complaint-")]
    ok(admin_client.post("/api/notifications/resolve", json={"item_key": key}))
    for days, listed in ((89, False), (91, True)):
        sql("UPDATE user_notification_resolutions SET resolved_at = now() - make_interval(days => %s) WHERE item_key = %s", days, key)
        assert (key in [i["key"] for i in pending(admin_client)["items"]]) is listed, days


def test_an_item_that_one_person_resolved_stays_on_the_list_of_others(admin_client, api_app):
    complaints(1)
    (key,) = [i["key"] for i in pending(admin_client)["items"] if i["key"].startswith("complaint-")]
    clerk = sign_up(api_app, "non_admin_staff", "complaints.manage")
    ok(clerk.post("/api/notifications/resolve", json={"item_key": key}))
    assert key not in [i["key"] for i in pending(clerk)["items"]]
    assert key in [i["key"] for i in pending(admin_client)["items"]]
