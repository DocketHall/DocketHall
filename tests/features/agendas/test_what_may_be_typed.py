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
"""Days and times that a meeting may have, however it is typed in."""

import datetime as dt

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda, patch_agenda
from tests.support.clock import set_clock
from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.questions import agree, question

NEW = {"title": "Regular Meeting", "body": "City Council"}


@pytest.fixture(params=["/api/agendas", "/api/agendas/next-meeting"])
def start(request, admin_client):
    """Both ways to make an agenda: blank or from a template, and from the last meeting."""
    return lambda **fields: (admin_client, "POST", request.param, {**NEW, "meeting_date": day(30), **fields})


def send(client, method, url, body):
    return client.request(method, url, json=body)


@pytest.mark.parametrize(("offset", "why"), [(-1, "That day has passed"), (800, "more than two years")])
def test_an_unlikely_day_is_asked_about_and_can_be_meant(start, offset, why):
    count = sql("SELECT COUNT(*) FROM agendas")
    client, method, url, body = start(meeting_date=day(offset))
    asked = question(send(client, method, url, body))
    assert why in asked["because"][0] and asked["button"] == "Use This Date"
    assert sql("SELECT COUNT(*) FROM agendas") == count
    assert ok(agree(client, method, url, json=body), 201)["meeting_date"] == day(offset)


@pytest.mark.parametrize("offset", [0, 1, 700])
def test_today_and_the_coming_two_years_are_not_asked_about(start, offset):
    ok(send(*start(meeting_date=day(offset))), 201)


@pytest.mark.parametrize("fields", [
    {"meeting_date": "0027-01-12"}, {"meeting_date": "2027-02-30"}, {"meeting_date": ""}, {"meeting_time": "banana"}, {"meeting_time": "25:00"},
    {"meeting_time": "7"}, {"title": "  "},
])
def test_what_cannot_be_right_is_refused_at_its_field(start, fields):
    refused = send(*start(**fields))
    assert refused.status_code in (400, 422) and refused.json()["detail"][0]["loc"][-1] == next(iter(fields))


@pytest.mark.parametrize("typed", ["18:30", "6:30 PM", "7 pm", ""])
def test_a_time_is_read_as_people_write_it(start, typed):
    assert ok(send(*start(meeting_time=typed)), 201)["meeting_time"] == typed


def test_a_change_of_day_or_time_meets_the_same_rules(admin_client):
    url = f"/api/agendas/{make_agenda(admin_client)['id']}"
    assert "That day has passed" in question(admin_client.patch(url, json={"meeting_date": day(-1)}))["because"][0]
    assert admin_client.patch(url, json={"meeting_time": "banana"}).status_code == 400
    assert admin_client.patch(url, json={"meeting_date": "0027-01-12"}).status_code == 422


def test_what_was_saved_before_these_rules_does_not_stop_other_changes(admin_client):
    agenda = make_agenda(admin_client)["id"]
    sql("UPDATE agendas SET meeting_date = %s, meeting_time = 'After supper' WHERE id = %s", day(-5), agenda)
    sent = {"title": "Corrected", "meeting_date": day(-5), "meeting_time": "After supper"}
    assert ok(admin_client.patch(f"/api/agendas/{agenda}", json=sent))["title"] == "Corrected"


def test_a_copy_leaves_a_day_that_has_passed_behind(admin_client):
    for offset, kept in ((-1, None), (0, day(0)), (9, day(9))):
        agenda = make_agenda(admin_client, meeting_date=day(offset))["id"]
        assert ok(admin_client.post(f"/api/agendas/{agenda}/clone"), 201)["meeting_date"] == kept


def test_a_time_to_publish_that_has_passed_is_refused(admin_client):
    agenda = make_agenda(admin_client)["id"]
    past = (dt.datetime.now(dt.UTC) - dt.timedelta(minutes=5)).isoformat()
    refused = admin_client.patch(f"/api/agendas/{agenda}", json={"scheduled_publish_at": past})
    assert refused.status_code == 400 and "That time has passed" in refused.text
    assert get_agenda(admin_client, agenda)["scheduled_publish_at"] is None


def test_this_very_moment_is_a_time_to_publish(admin_client, monkeypatch):
    set_clock(monkeypatch, "2027-02-09T15:00:00+00:00")
    agenda = make_agenda(admin_client)["id"]
    assert patch_agenda(admin_client, agenda, scheduled_publish_at="2027-02-09T15:00:00+00:00")["scheduled_publish_at"]


def test_the_usual_meeting_time_is_a_time(admin_client):
    url = "/api/agendas/preferences"
    before = ok(admin_client.get(url))["meeting_time"]
    assert admin_client.put(url, json={"meeting_time": "evening"}).status_code == 400
    assert ok(admin_client.get(url))["meeting_time"] == before


def test_a_new_agenda_for_a_proposal_asks_about_its_day(admin_client):
    url = "/api/agendas/council/submissions"
    proposal = ok(admin_client.post(url, json={"title": "Crosswalk"}), 201)["id"]
    sent = {"new_agenda_title": "Special", "new_agenda_date": day(-1)}
    assert "That day has passed" in question(admin_client.post(f"{url}/{proposal}/accept", json=sent))["because"][0]


@pytest.mark.parametrize("field", ["effective_date", "expiration_date"])
def test_an_item_is_filed_with_real_dates(admin_client, field):
    agenda = make_agenda(admin_client, "Contract", meeting_date=day(0))
    finalize(admin_client, agenda["id"])
    item = agenda["items"][0]["id"]
    refused = admin_client.post(f"/api/agendas/{agenda['id']}/items/{item}/archive-to-records", json={field: "soon"})
    assert refused.status_code == 400 and refused.json()["detail"][0]["loc"][-1] == field
