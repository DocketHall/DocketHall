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
"""Events that repeat: which days they get, and how they are taken away again."""

from datetime import date

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree, question

URL = "/api/calendar/events"


def add(client, **fields):
    return client.post(URL, json={"title": "Market", "event_date": "2030-01-08", "start_time": "9:00 AM", **fields})


def days(client):
    return [e["event_date"] for e in ok(client.get(URL))]


@pytest.fixture(autouse=True)
def empty(admin_client):
    sql("DELETE FROM calendar_events")


@pytest.mark.parametrize(("first", "repeats", "until", "expected"), [
    ("2030-01-08", "", None, ["2030-01-08"]),
    ("2030-01-08", "weekly", "2030-01-22", ["2030-01-08", "2030-01-15", "2030-01-22"]),
    ("2030-01-08", "two_weeks", "2030-02-04", ["2030-01-08", "2030-01-22"]),
    # The second Tuesday, over the end of the year.
    ("2030-11-12", "monthly", "2031-02-28", ["2030-11-12", "2030-12-10", "2031-01-14", "2031-02-11"]),
    # The fifth Thursday is the last one where a month has four.
    ("2030-01-31", "monthly", "2030-05-31", ["2030-01-31", "2030-02-28", "2030-03-28", "2030-04-25", "2030-05-30"]),
    ("2028-02-29", "yearly", "2032-03-01", ["2028-02-29", "2029-02-28", "2030-02-28", "2031-02-28", "2032-02-29"]),
])
def test_the_days_of_an_event(first, repeats, until, expected):
    from app.modules.calendar.repeating import days_until

    found = days_until(date.fromisoformat(first), repeats, date.fromisoformat(until) if until else None)
    assert [day.isoformat() for day in found] == expected


def test_each_day_is_an_event_that_can_be_changed_alone(admin_client, anon_client):
    made = ok(add(admin_client, repeats="weekly", repeats_until="2030-01-22"), 201)
    assert (made["how_many_added"], made["in_series"], made["event_date"]) == (3, True, "2030-01-08")
    second = ok(admin_client.get(URL))[1]
    ok(admin_client.patch(f"{URL}/{second['id']}", json={"event_date": "2030-01-16"}))
    assert days(admin_client) == ["2030-01-08", "2030-01-16", "2030-01-22"]
    shown = ok(anon_client.get("/api/calendar/public", params={"month": "2030-01"}))["items"]
    assert [i["title"] for i in shown] == ["Market"] * 3
    once = ok(add(admin_client), 201)
    assert "how_many_added" not in once and once["in_series"] is False


@pytest.mark.parametrize(("fields", "words"), [
    ({"repeats": "weekly"}, "Choose the last day"),
    ({"repeats": "weekly", "repeats_until": "2030-01-07"}, "before it starts"),
    ({"repeats": "weekly", "repeats_until": "2031-03-04"}, "more than 60"),
    ({"repeats": "daily", "repeats_until": "2030-01-20"}, "repeats"),
])
def test_what_cannot_repeat_adds_nothing(admin_client, fields, words):
    res = add(admin_client, **fields)
    assert res.status_code in (400, 422) and words in res.text
    assert days(admin_client) == []


def test_sixty_events_are_not_too_many(admin_client):
    assert ok(add(admin_client, repeats="weekly", repeats_until="2031-02-25"), 201)["how_many_added"] == 60


def test_an_event_goes_alone_or_with_the_later_ones(admin_client):
    ok(add(admin_client, repeats="weekly", repeats_until="2030-02-05"), 201)
    other = ok(add(admin_client, title="Another", event_date="2030-01-29", repeats="weekly", repeats_until="2030-01-29"), 201)
    first, second, third, *_ = ok(admin_client.get(URL))
    ok(agree(admin_client, "DELETE", f"{URL}/{first['id']}"))
    assert days(admin_client) == ["2030-01-15", "2030-01-22", "2030-01-29", "2030-01-29", "2030-02-05"]
    url = f"{URL}/{third['id']}?and_later=true"
    assert "It and 2 later events are deleted" in question(admin_client.delete(url))["because"][0]
    assert len(days(admin_client)) == 5
    ok(agree(admin_client, "DELETE", url))
    assert [e["id"] for e in ok(admin_client.get(URL))] == [second["id"], other["id"]]
    alone = ok(add(admin_client, event_date="2030-06-01"), 201)
    ok(agree(admin_client, "DELETE", f"{URL}/{alone['id']}?and_later=true"))
    assert days(admin_client) == ["2030-01-15", "2030-01-29"]


def test_a_rental_on_any_of_the_days_is_named_with_its_day(admin_client):
    hall = sql("INSERT INTO reservable_facilities (name, sort_order) VALUES ('Hall', 2) RETURNING id")[0]
    sql("INSERT INTO facility_reservations (facility_id, facility_name, event_date, requester_name, reservation_number, status) "
        "VALUES (%s, 'Hall', '2030-01-15', 'Pat', 'RES-1', 'approved')", hall)
    made = ok(add(admin_client, location="Hall", repeats="weekly", repeats_until="2030-01-22"), 201)
    assert made["rental_warning"] == "on 15 Jan 2030 Hall is rented then (RES-1)"
