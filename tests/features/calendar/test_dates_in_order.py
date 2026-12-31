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

"""Events, board terms and news posts cannot end before they start."""

from datetime import date

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree

EVENTS = "/api/calendar/events"
SEATS = "/api/directory/boards"


def event(admin, start, end):
    return admin.post(EVENTS, json={"title": "Fair", "event_date": "2099-06-01", "start_time": start, "end_time": end})


@pytest.mark.parametrize(("start", "end", "status"), [
    ("5:00 PM", "9:00 AM", 400), ("6:00 PM", "5:00 PM", 400), ("10:00 PM", "1:00 AM", 201),
    ("6:00 PM", "6:00 AM", 201), ("9:00 AM", "9:00 AM", 201), ("noon", "9:00 AM", 201), ("", "", 201), ("9:00 AM", "", 201), ("", "9:00 AM", 400), (" ", "9:00 AM", 400),
])
def test_an_event_may_end_early_only_after_an_evening(admin_client, start, end, status):
    assert event(admin_client, start, end).status_code == status


def test_a_change_that_ends_an_event_before_it_starts_is_not_kept(admin_client):
    made = ok(event(admin_client, "9:00 AM", "11:00 AM"), 201)
    res = admin_client.patch(f"{EVENTS}/{made['id']}", json={"end_time": "8:00 AM"})
    assert res.status_code == 400 and res.json()["detail"][0]["loc"][-1] == "end_time"
    assert sql("SELECT end_time FROM calendar_events WHERE id = %s", made["id"]) == ("11:00 AM",)
    sql("UPDATE calendar_events SET end_time = '8:00 AM' WHERE id = %s", made["id"])
    ok(admin_client.patch(f"{EVENTS}/{made['id']}", json={"title": "Old Fair"}))


def test_an_event_that_ends_also_starts(admin_client):
    made = ok(event(admin_client, "9:00 AM", "11:00 AM"), 201)
    res = admin_client.patch(f"{EVENTS}/{made['id']}", json={"start_time": ""})
    assert res.status_code == 400 and res.json()["detail"][0]["loc"][-1] == "start_time"
    ok(admin_client.patch(f"{EVENTS}/{made['id']}", json={"start_time": "", "end_time": ""}))


def test_a_board_term_cannot_end_before_it_starts(admin_client):
    seat = {"board_name": "Parks", "member_name": "Pat Lee", "term_start": "2030-01-01", "term_end": "2029-12-31"}
    assert admin_client.post(SEATS, json=seat).status_code == 400
    made = ok(admin_client.post(SEATS, json={**seat, "term_end": "2030-01-01"}), 201)
    assert admin_client.patch(f"{SEATS}/{made['id']}", json={"term_start": "2031-01-01"}).status_code == 400
    assert sql("SELECT term_start FROM city_board_members WHERE id = %s", made["id"]) == (date(2030, 1, 1),)
    ok(admin_client.patch(f"{SEATS}/{made['id']}", json={"term_end": ""}))


def test_a_post_cannot_stop_before_it_is_published(admin_client):
    category = ok(admin_client.post("/api/blog/categories", json={"name": "Dates in order"}), 201)["id"]
    post = {"title": "Order", "category_id": category, "publish_at": "2099-06-10", "expires_at": "2099-06-01"}
    res = agree(admin_client, "POST", "/api/blog/posts", json=post)
    assert res.status_code == 400 and res.json()["detail"][0]["loc"][-1] == "expires_at"
    noon = {"title": "One day", "publish_at": "2099-06-10T18:00:00Z", "expires_at": "2099-06-10"}  # the same day in the city
    ok(agree(admin_client, "POST", "/api/blog/posts", json={**post, **noon}), 201)
    made = ok(agree(admin_client, "POST", "/api/blog/posts", json={**post, "expires_at": "2099-06-20"}), 201)
    assert admin_client.patch(f"/api/blog/posts/{made['id']}", json={"expires_at": "2099-06-01"}).status_code == 400
    assert sql("SELECT expires_at::text FROM blog_posts WHERE id = %s", made["id"]) == ("2099-06-20",)
    # A stop date in the past, with no start date typed, files an old post away.
    ok(agree(admin_client, "POST", "/api/blog/posts", json={"title": "Old", "category_id": category, "expires_at": "2020-01-01"}), 201)
