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


import pytest

from app.values.civic_time import parse_clock
from app.values.dates import in_words
from app.modules.reservations.city_use import is_at, span

from tests.support.assistant import agreed, done
from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.questions import agree, question

URL = "/api/calendar"
HERE = "Town Hall (12 Oak Street)"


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
    return agree(admin, "PATCH", f"{URL}/reservations/{made['id']}", reason="It meets at the library", json={"status": "approved"})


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
            409, f"Town Hall is in use for a city meeting or event from 6:00 PM to 8:00 PM on {in_words(day())}")
    else:
        assert res.status_code == 201, res.text


def test_an_event_with_no_time_takes_the_whole_day(admin_client, anon_client, hall):
    event(admin_client, start_time="", end_time="")
    res = ask(anon_client, hall, "08:00", "09:00")
    assert res.json()["detail"] == f"Town Hall is in use for a city meeting or event on {in_words(day())}"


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
        409, f"Cannot approve: Town Hall is in use for “Parks Committee” from 6:00 PM to 8:00 PM on {in_words(day())}")
    assert sql("SELECT status FROM facility_reservations WHERE id = %s", made["id"]) == ("pending",)
    assert listed(admin_client) == {made["id"]: "Overlaps “Parks Committee” from 6:00 PM to 8:00 PM"}


def test_only_requests_and_bookings_still_to_come_show_a_clash(admin_client, anon_client, hall):
    today, declined, past = (ok(ask(anon_client, hall, event_date=day(n)), 201) for n in (0, 30, 31))
    ok(approve(admin_client, today))
    ok(agree(admin_client, "PATCH", f"{URL}/reservations/{declined['id']}", json={"status": "declined"}))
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
    assert res.json()["detail"] == f"Town Hall is in use for a city meeting or event from 6:00 PM to 9:00 PM on {in_words(day())}"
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


# ------------------------------------------------------------------ what residents see before they ask


def slots(client, path="/facilities/public"):
    return ok(client.get(f"{URL}{path}"))["booked_slots"]


def test_the_hours_of_city_events_show_as_taken_without_saying_why(admin_client, anon_client, hall):
    event(admin_client, title="Closed Session", is_public=False)
    event(admin_client, event_date=day(31), start_time="", end_time="")
    event(admin_client, event_date=day(32), start_time="23:00", end_time="")
    event(admin_client, event_date=day(-1))
    event(admin_client, event_date=day(33), location="Library")

    def slot(on, mode="hourly", start="", end=""):
        return {"facility_id": hall, "event_date": day(on), "rental_mode": mode, "start_time": start, "end_time": end}

    assert slots(anon_client) == [
        slot(30, start="18:00", end="20:00"), slot(31, mode="full_day"), slot(32, start="23:00", end="23:59")]


def test_the_month_calendar_shows_city_hours_from_its_first_day_to_its_last(admin_client, anon_client, hall):
    for on in ("2030-02-28", "2030-03-01", "2030-03-31", "2030-04-01"):
        event(admin_client, event_date=on, is_public=False)
    taken = slots(anon_client, "/public?month=2030-03")
    assert [(s["event_date"], s["facility_id"], s["facility_name"]) for s in taken] == [
        ("2030-03-01", hall, "Town Hall"), ("2030-03-31", hall, "Town Hall")]
    assert "Parks Committee" not in str(taken)


# ------------------------------------------------------------------ scheduling a meeting over a rental


def meeting_place(where):
    sql("UPDATE agenda_preferences SET meeting_location = %s WHERE id = 1", where)


def meet(admin, **fields):
    return ok(agree(admin, "POST", "/api/agendas", json={
        "title": "Regular Meeting", "body": "City Council", "meeting_date": day(), "meeting_time": "6:00 PM", **fields}), 201)


def rented(admin, anon, hall, *hours, **fields):
    made = ok(ask(anon, hall, *hours, **fields), 201)
    ok(approve(admin, made))
    return made["reservation_number"]


def test_a_full_day_rental_cannot_be_asked_for_on_a_meeting_night(admin_client, anon_client, hall):
    meeting_place("Town Hall")
    meet(admin_client)
    res = ask(anon_client, hall)
    assert res.json()["detail"] == f"Town Hall is in use for a city meeting or event from 6:00 PM to 9:00 PM on {in_words(day())}"


def test_a_full_day_request_made_before_the_meeting_cannot_be_approved(admin_client, anon_client, hall):
    meeting_place("Town Hall")
    made = ok(ask(anon_client, hall), 201)
    meet(admin_client)
    res = approve(admin_client, made)
    assert (res.status_code, res.json()["detail"]) == (
        409, f"Cannot approve: Town Hall is in use for “Regular Meeting” from 6:00 PM to 9:00 PM on {in_words(day())}")


def test_a_cancelled_meeting_leaves_the_room_free(admin_client, anon_client, hall):
    meeting_place("Town Hall")
    url = f"/api/agendas/{meet(admin_client)['id']}"
    ok(agree(admin_client, "PATCH", url, reason="Emergency meeting", json={"status": "Finalized Agendas"}))
    assert ask(anon_client, hall).status_code == 409
    ok(agree(admin_client, "POST", f"{url}/cancel", reason="No quorum tonight"))
    ok(ask(anon_client, hall), 201)


def test_staff_are_told_when_a_meeting_is_put_over_a_rental(admin_client, anon_client, hall):
    meeting_place("Town Hall")
    number = rented(admin_client, anon_client, hall, "19:00", "21:00")
    warning = f"Town Hall is rented then ({number})"

    over = meet(admin_client)
    assert over["rental_warning"] == warning
    assert ok(admin_client.post(f"/api/agendas/{over['id']}/clone"), 201)["rental_warning"] == warning

    later = meet(admin_client, meeting_date=day(31))
    assert later["rental_warning"] == ""
    url = f"/api/agendas/{later['id']}"
    assert ok(admin_client.patch(url, json={"meeting_date": day()}))["rental_warning"] == warning
    assert ok(admin_client.patch(url, json={"title": "Special Meeting"}))["rental_warning"] == ""
    assert ok(admin_client.patch(url, json={"meeting_time": "9:00 AM"}))["rental_warning"] == ""
    assert ok(admin_client.patch(url, json={"meeting_time": "8:00 PM"}))["rental_warning"] == warning

    assert done("create_agenda", title="Vote", meeting_date=day(), meeting_time="7:00 PM")["rental_warning"] == warning


# ------------------------------------------------------------------ no Meeting Location set


UNPLACED = (
    "“Regular Meeting” meets that day from 6:00 PM to 9:00 PM, and no Meeting Location is set. "
    "Check where it meets, and set the Meeting Location in the agenda preferences."
)


def test_without_a_meeting_location_staff_are_warned_and_residents_are_not_stopped(admin_client, anon_client, hall):
    meeting_place("  ")
    meet(admin_client)
    pending = ok(ask(anon_client, hall, "09:00", "10:00"), 201)
    waiting = ok(ask(anon_client, hall, "11:00", "12:00"), 201)
    sql("UPDATE facility_reservations SET status = 'unconfirmed', confirm_expires_at = now() + interval '1 hour' "
        "WHERE id = %s", waiting["id"])
    assert slots(anon_client) == []
    assert listed(admin_client) == {pending["id"]: UNPLACED, waiting["id"]: UNPLACED}

    asked = question(admin_client.patch(f"{URL}/reservations/{pending['id']}", json={"status": "approved"}))
    assert asked["because"][-1] == UNPLACED and asked["reason"]
    assert ok(approve(admin_client, pending))["city_conflict"] == UNPLACED
    assert agreed(
        "decide_facility_reservation", reservation_id=waiting["id"], status="approved", reason="It meets at the library"
    )["city_warning"] == UNPLACED
    assert listed(admin_client) == {pending["id"]: UNPLACED, waiting["id"]: UNPLACED}


def test_a_meeting_on_another_day_or_in_another_place_is_not_named(admin_client, anon_client, hall):
    meeting_place("")
    meet(admin_client, meeting_date=day(31))
    # An event with no location is not a meeting that might be anywhere.
    event(admin_client, location="")
    made = ok(ask(anon_client, hall), 201)
    assert listed(admin_client) == {made["id"]: ""}
    meet(admin_client)
    meeting_place("Library")
    assert listed(admin_client) == {made["id"]: ""}
    assert done("decide_facility_reservation", reservation_id=made["id"], status="approved")["city_warning"] == ""


def test_without_a_meeting_location_a_new_meeting_names_every_rental_that_day(admin_client, anon_client, hall):
    meeting_place("")
    assert meet(admin_client)["rental_warning"] == ""
    number = rented(admin_client, anon_client, hall, "08:00", "09:00")
    assert meet(admin_client)["rental_warning"] == (
        f"Town Hall is rented that day ({number}), and no Meeting Location is set in the agenda preferences")
    assert meet(admin_client, meeting_date=day(31))["rental_warning"] == ""


def bell(admin):
    return [i for i in ok(admin.get("/api/notifications/pending"))["items"] if i["key"] == "reservation-meeting-location"]


def test_the_bell_asks_for_the_meeting_location(admin_client, hall):
    meeting_place("")
    assert bell(admin_client) == []
    meet(admin_client, meeting_date=day(-1))
    assert bell(admin_client) == []
    meet(admin_client)
    assert [(i["title"], i["detail"], i["route"]) for i in bell(admin_client)] == [(
        "Set the Meeting Location in the agenda preferences",
        f"Without it, residents can rent the room where “Regular Meeting” meets on {in_words(day())}.",
        "#preferences-agenda",
    )]
    meeting_place("Library")
    assert bell(admin_client) == []
    meeting_place("")
    sql("UPDATE reservable_facilities SET is_active = FALSE")
    assert bell(admin_client) == []
