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

"""A facility that the city uses for a meeting or event cannot be rented for those hours, and staff are told of clashes."""

from datetime import timedelta

import pytest

from app.civic_time import city_today, parse_clock
from app.modules.reservations.city_use import is_at, span

from tests.support.assistant import done
from tests.support.payments import ok, sql

URL = "/api/calendar"
HERE = "Town Hall (12 Oak Street)"


def day(days=30):
    return (city_today() + timedelta(days=days)).isoformat()


@pytest.fixture()
def hall(admin_client):
    # Another facility, so that looking up the wrong one shows.
    ok(admin_client.post(f"{URL}/facilities", json={"name": "Pavilion", "daily_fee": "$10.00"}), 201)
    return ok(admin_client.post(f"{URL}/facilities", json={
        "name": "Town Hall", "daily_fee": "$100.00", "hourly_fee": "$25.00"}), 201)["id"]


def event(admin, **fields):
    return ok(admin.post(f"{URL}/events", json={
        "title": "Parks Committee", "event_date": day(), "start_time": "18:00", "end_time": "20:00", "location": HERE,
        **fields}), 201)


def ask(client, hall, start="", end="", **fields):
    hours = {"rental_mode": "hourly", "start_time": start, "end_time": end} if start else {}
    return client.post(f"{URL}/reservations/public", json={
        "facility_id": hall, "event_date": day(), "requester_name": "Pat", "requester_phone": "555-0100", **hours, **fields})


def approve(admin, made):
    return admin.patch(f"{URL}/reservations/{made['id']}", json={"status": "approved"})


def listed(admin):
    return {r["id"]: r["city_conflict"] for r in ok(admin.get(f"{URL}/reservations"))}


@pytest.mark.parametrize(("location", "name", "there"), [
    ("Town Hall", "Town Hall", True),
    ("town hall", "Town Hall", True),
    ("Town Hall (12 Oak Street)", "Town Hall", True),
    ("Council Chambers, Town Hall", "Town Hall", True),
    ("12 Oak Street - Town Hall", "Town Hall", True),
    ("Elk's Lodge, Room 2", "Elks Lodge", True),
    ("Town Hall Annex", "Town Hall", False),
    ("Old Town Hall", "Town Hall", False),
    ("", "Town Hall", False),
    ("", "!", False),
])
def test_which_places_are_the_facility(location, name, there):
    assert is_at(location, name) is there


@pytest.mark.parametrize(("typed", "clock"), [
    ("19:00", (19, 0)),
    ("7:05", (7, 5)),
    ("7 pm", (19, 0)),
    ("1 PM", (13, 0)),
    ("12 pm", (12, 0)),
    ("12:30 a.m.", (0, 30)),
    ("10:30 PM", (22, 30)),
    ("23:59", (23, 59)),
    ("7", None),
    ("0 pm", None),
    ("13 pm", None),
    ("24:00", None),
    ("10:60", None),
    ("noon", None),
    ("", None),
])
def test_times_as_staff_type_them(typed, clock):
    assert parse_clock(typed) == clock


@pytest.mark.parametrize(("start", "end", "minutes"), [
    ("18:00", "20:00", (1080, 1200)),
    ("6:30 PM", "", (1110, 1290)),
    ("18:00", "18:00", (1080, 1260)),
    ("18:00", "17:00", (1080, 1260)),
    ("23:00", "", (1380, 1440)),
    ("", "20:00", (0, 1440)),
    ("evening", "", (0, 1440)),
])
def test_the_hours_a_meeting_takes(start, end, minutes):
    assert span(start, end) == minutes


@pytest.mark.parametrize(("start", "end", "refused"), [
    ("16:00", "18:00", False),
    ("20:00", "22:00", False),
    ("17:00", "18:30", True),
    ("19:30", "21:00", True),
    ("", "", True),
])
def test_residents_cannot_ask_for_the_hours_of_an_event(admin_client, anon_client, hall, start, end, refused):
    event(admin_client, is_public=False)
    res = ask(anon_client, hall, start, end)
    if refused:
        assert (res.status_code, res.json()["detail"]) == (
            409, f"Town Hall is in use for a city meeting or event from 18:00 to 20:00 on {day()}")
    else:
        assert res.status_code == 201, res.text


def test_an_event_with_no_time_takes_the_whole_day(admin_client, anon_client, hall):
    event(admin_client, start_time="", end_time="")
    res = ask(anon_client, hall, "08:00", "09:00")
    assert res.json()["detail"] == f"Town Hall is in use for a city meeting or event on {day()}"


def test_events_elsewhere_or_on_another_day_do_not_count(admin_client, anon_client, hall):
    event(admin_client, location="Library")
    event(admin_client, event_date=day(31))
    assert ask(anon_client, hall).status_code == 201


def test_staff_cannot_approve_over_an_event_added_later(admin_client, anon_client, hall):
    made = ok(ask(anon_client, hall, "19:00", "21:00"), 201)
    assert listed(admin_client) == {made["id"]: ""}
    event(admin_client)
    res = approve(admin_client, made)
    assert (res.status_code, res.json()["detail"]) == (
        409, f"Cannot approve: Town Hall is in use for “Parks Committee” from 18:00 to 20:00 on {day()}")
    assert sql("SELECT status FROM facility_reservations WHERE id = %s", made["id"]) == ("pending",)
    assert listed(admin_client) == {made["id"]: "Overlaps “Parks Committee” from 18:00 to 20:00"}


def test_only_requests_and_bookings_still_to_come_show_a_clash(admin_client, anon_client, hall):
    today, declined, past = (ok(ask(anon_client, hall, event_date=day(n)), 201) for n in (0, 30, 31))
    ok(approve(admin_client, today))
    ok(admin_client.patch(f"{URL}/reservations/{declined['id']}", json={"status": "declined"}))
    sql("UPDATE facility_reservations SET event_date = %s WHERE id = %s", day(-1), past["id"])
    for n in (0, 30, -1):
        event(admin_client, event_date=day(n), start_time="", end_time="")
    assert listed(admin_client) == {today["id"]: "Overlaps “Parks Committee”", declined["id"]: "", past["id"]: ""}


def test_the_staff_list_can_be_narrowed_by_status(admin_client, anon_client, hall):
    waiting, agreed = (ok(ask(anon_client, hall, event_date=day(n)), 201)["id"] for n in (30, 31))
    ok(approve(admin_client, {"id": agreed}))
    for status, ids in (("all", {waiting, agreed}), ("pending", {waiting}), ("approved", {agreed})):
        assert {r["id"] for r in ok(admin_client.get(f"{URL}/reservations", params={"status": status}))} == ids


def test_a_council_meeting_takes_the_usual_meeting_place(admin_client, anon_client, hall):
    sql("UPDATE agenda_preferences SET meeting_location = %s WHERE id = 1", HERE)
    ok(admin_client.post("/api/agendas", json={
        "title": "Regular Meeting", "body": "City Council", "meeting_date": day(), "meeting_time": "6:00 PM"}), 201)
    res = ask(anon_client, hall, "20:00", "21:00")
    assert res.json()["detail"] == f"Town Hall is in use for a city meeting or event from 18:00 to 21:00 on {day()}"
    assert ask(anon_client, hall, "21:00", "22:00").status_code == 201
    assert ask(anon_client, hall, event_date=day(31)).status_code == 201


def test_staff_are_told_when_they_schedule_over_a_rental(admin_client, anon_client, hall):
    made = ok(ask(anon_client, hall, "19:00", "21:00"), 201)
    assert event(admin_client)["rental_warning"] == ""
    sql("DELETE FROM calendar_events")
    ok(approve(admin_client, made))
    warning = f"Town Hall is rented then ({made['reservation_number']})"

    over = event(admin_client)
    assert over["rental_warning"] == warning
    assert event(admin_client, location="Library")["rental_warning"] == ""
    assert event(admin_client, event_date=day(31))["rental_warning"] == ""
    before = event(admin_client, start_time="17:00", end_time="19:00")
    assert before["rental_warning"] == ""

    moved = ok(admin_client.patch(f"{URL}/events/{before['id']}", json={"end_time": "19:30"}))
    assert moved["rental_warning"] == warning


def test_a_whole_day_rental_clashes_with_any_hour(admin_client, anon_client, hall):
    made = ok(ask(anon_client, hall), 201)
    ok(approve(admin_client, made))
    assert event(admin_client, start_time="07:00", end_time="08:00")["rental_warning"] != ""


def test_the_assistant_is_told_too(admin_client, anon_client, hall):
    made = ok(ask(anon_client, hall), 201)
    ok(approve(admin_client, made))
    warning = f"Town Hall is rented then ({made['reservation_number']})"
    added = done("create_calendar_event", title="Vote", event_date=day(), location="Town Hall")
    assert added["rental_warning"] == warning
    changed = done("update_calendar_event", event_id=added["event_id"], title="Election")
    assert changed["rental_warning"] == warning
