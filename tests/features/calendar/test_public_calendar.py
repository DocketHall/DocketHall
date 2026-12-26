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


"""The public month: meetings, events and bookings together, and what staff do to events."""

from datetime import date

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.complaints import audits
from tests.support.modules import leave_out, switch_off
from tests.support.payments import ok, sql

URL = "/api/calendar"


def add_event(admin, **fields):
    return ok(admin.post(f"{URL}/events", json={"title": "Fair", "event_date": "2030-01-15", **fields}), 201)


def month(client, value="2030-01"):
    return ok(client.get(f"{URL}/public", params={"month": value}))


def book(status="approved", **fields):
    hall = sql("INSERT INTO reservable_facilities (name, sort_order) VALUES ('Hall', 2) RETURNING id")[0]
    values = {"facility_id": hall, "facility_name": "Hall", "event_date": "2030-01-15", "requester_name": "Pat",
              "reservation_number": "RES-1", "status": status, **fields}
    return hall, sql(
        f"INSERT INTO facility_reservations ({', '.join(values)}) VALUES ({', '.join(['%s'] * len(values))}) RETURNING id",
        *values.values())[0]


# ------------------------------------------------------------------ the public month


def test_the_month_lists_everything_in_order_of_time(admin_client, anon_client):
    meeting = make_agenda(admin_client, title="Regular Meeting", meeting_date="2030-01-15", meeting_time="7:00 PM")["id"]
    finalize(admin_client, meeting)
    evening = add_event(admin_client, title="Concert", start_time="9 pm", end_time="10 pm", location="Park", category="Public Works",
                        description="Bring a chair")["id"]
    morning = add_event(admin_client, title="Walk", start_time="8:30 am")["id"]
    all_day = add_event(admin_client, title="Closed")["id"]
    hall, booking = book(rental_mode="hourly", start_time="10:00", end_time="12:00")

    data = month(anon_client)
    assert data["month"] == "2030-01"
    assert [i["uid"] for i in data["items"]] == [
        f"event-{all_day}", f"event-{morning}", f"res-{booking}", f"agenda-{meeting}", f"event-{evening}"]
    by_uid = {i["uid"]: i for i in data["items"]}
    assert by_uid[f"agenda-{meeting}"] == {
        "uid": f"agenda-{meeting}", "kind": "meeting", "title": "City Council: Regular Meeting", "event_date": "2030-01-15",
        "start_time": "7:00 PM", "location": "", "category": "Public Meeting",
        "description": "Finalized meeting agenda published on Public Portal."}
    assert by_uid[f"event-{evening}"] == {
        "uid": f"event-{evening}", "kind": "event", "title": "Concert", "event_date": "2030-01-15", "start_time": "9 pm",
        "end_time": "10 pm", "location": "Park", "category": "Public Works", "description": "Bring a chair"}
    assert by_uid[f"res-{booking}"] == {
        "uid": f"res-{booking}", "kind": "reservation", "title": "Hall — Reserved", "event_date": "2030-01-15",
        "start_time": "10:00", "end_time": "12:00", "location": "Hall", "category": "Facility Reserved", "description": ""}
    assert data["booked_slots"] == [{
        "facility_id": hall, "facility_name": "Hall", "event_date": "2030-01-15", "rental_mode": "hourly",
        "start_time": "10:00", "end_time": "12:00", "pending": False}]
    assert [f["name"] for f in data["facilities"]] == ["Hall"]


def test_the_month_leaves_out_what_is_not_public(admin_client, anon_client):
    make_agenda(admin_client, meeting_date="2030-01-15")
    add_event(admin_client, is_public=False)
    add_event(admin_client, event_date="2030-02-01")
    add_event(admin_client, event_date="2029-12-31")
    book(status="pending", contact_verified=False)
    sql("UPDATE reservable_facilities SET is_active = FALSE")
    data = month(anon_client)
    assert (data["items"], data["booked_slots"], data["facilities"]) == ([], [], [])


def test_a_request_from_someone_we_know_shows_as_pending_and_not_as_an_event(anon_client):
    hall, _ = book(status="pending", contact_verified=True)
    data = month(anon_client)
    assert data["items"] == []
    assert data["booked_slots"] == [{
        "facility_id": hall, "facility_name": "Hall", "event_date": "2030-01-15", "rental_mode": "full_day",
        "start_time": "", "end_time": "", "pending": True}]


def test_a_whole_day_booking_and_the_end_of_the_year(anon_client):
    book(event_date="2030-12-31")
    (item,) = month(anon_client, "2030-12")["items"]
    assert (item["event_date"], item["start_time"]) == ("2030-12-31", "All Day")


def test_a_month_shows_bookings_from_its_first_day_through_its_last(anon_client):
    hall, _ = book(event_date="2029-12-31")
    for number, day in enumerate(("2030-01-01", "2030-01-31", "2030-02-01"), start=2):
        sql("INSERT INTO facility_reservations (facility_id, facility_name, event_date, requester_name, reservation_number, status) "
            "VALUES (%s, 'Hall', %s, 'Pat', %s, 'approved')", hall, day, f"RES-{number}")
    assert [slot["event_date"] for slot in month(anon_client)["booked_slots"]] == ["2030-01-01", "2030-01-31"]


def test_bookings_go_when_facility_reservations_are_off(admin_client, anon_client):
    book()
    ok(admin_client.patch("/api/modules/admin/reservations", json={"features": {"reservations": False}}))
    data = month(anon_client)
    assert (data["items"], data["booked_slots"], data["facilities"]) == ([], [], [])


@pytest.mark.parametrize("take_away", [switch_off, leave_out])
def test_bookings_go_when_the_rentals_are_off_or_gone(anon_client, monkeypatch, take_away):
    book()
    assert month(anon_client)["booked_slots"]
    take_away(monkeypatch, "reservations")
    data = month(anon_client)
    assert (data["items"], data["booked_slots"], data["facilities"]) == ([], [], [])


def hide(monkeypatch, card):
    monkeypatch.setattr("app.registry.get_hidden_home_cards", lambda: {card})


@pytest.mark.parametrize("take_away", [switch_off, leave_out, hide])
def test_meetings_go_when_agendas_are_off_or_gone_or_hidden(admin_client, anon_client, monkeypatch, take_away):
    meeting = make_agenda(admin_client, meeting_date="2030-01-15")["id"]
    finalize(admin_client, meeting)
    file = {"kind": "meeting", "item_id": meeting}
    assert anon_client.get(f"{URL}/public/ics", params=file).status_code == 200
    take_away(monkeypatch, "agendas")
    assert month(anon_client)["items"] == []
    gone = anon_client.get(f"{URL}/public/ics", params=file)
    assert (gone.status_code, gone.json()["detail"]) == (404, "Meeting not found")


@pytest.mark.parametrize("bad", ["soon", "2030-13", "2030"])
def test_a_month_that_is_none_is_refused(anon_client, bad):
    res = anon_client.get(f"{URL}/public", params={"month": bad})
    assert (res.status_code, res.json()["detail"]) == (400, "month must be YYYY-MM")


def test_without_a_month_it_is_this_one(anon_client):
    from app.civic_time import city_today

    assert month(anon_client, "")["month"] == city_today().strftime("%Y-%m")


# ------------------------------------------------------------------ files for a resident's own calendar


def test_a_published_meeting_can_be_downloaded(admin_client, anon_client):
    meeting = make_agenda(admin_client, title="Regular Meeting", meeting_date="2030-01-15")["id"]
    file = {"kind": "meeting", "item_id": meeting}
    draft = anon_client.get(f"{URL}/public/ics", params=file)
    assert (draft.status_code, draft.json()["detail"]) == (404, "Meeting not found")

    finalize(admin_client, meeting)
    res = anon_client.get(f"{URL}/public/ics", params=file)
    assert res.headers["content-disposition"] == f'attachment; filename="meeting-{meeting}.ics"'
    lines = res.text.split("\r\n")
    assert f"UID:meeting-{meeting}@dockethall" in lines
    assert {"SUMMARY:Regular Meeting", "DESCRIPTION:City Council"} <= set(lines)
    assert not [line for line in lines if line.startswith("LOCATION")]

    sql("UPDATE agenda_preferences SET meeting_location = 'Council Chambers, 2nd floor' WHERE id = 1")
    named = anon_client.get(f"{URL}/public/ics", params=file).text.split("\r\n")
    assert "LOCATION:Council Chambers\\, 2nd floor" in named


def test_a_downloaded_event_names_only_a_place_it_has(admin_client, anon_client):
    for place, lines in (("", []), ("Library", ["LOCATION:Library"])):
        event = add_event(admin_client, is_public=True, location=place)["id"]
        res = anon_client.get(f"{URL}/public/ics", params={"kind": "event", "item_id": event})
        assert [line for line in res.text.split("\r\n") if line.startswith("LOCATION")] == lines


def test_an_event_that_is_not_public_cannot_be_downloaded(admin_client, anon_client):
    hidden = add_event(admin_client, is_public=False)["id"]
    res = anon_client.get(f"{URL}/public/ics", params={"kind": "event", "item_id": hidden})
    assert (res.status_code, res.json()["detail"]) == (404, "Event not found")


# ------------------------------------------------------------------ staff


def test_staff_add_change_and_delete_an_event(admin_client):
    made = add_event(admin_client, title="  Fair ", category="Party", location=" Park ")
    assert (made["title"], made["category"], made["location"], made["created_by"]) == ("Fair", "Community Event", "Park", "admin")
    url = f"{URL}/events/{made['id']}"
    changed = ok(admin_client.patch(url, json={
        "title": " Big fair ", "event_date": "2030-01-16", "start_time": " 9 am ", "end_time": " 5 pm ", "location": " Square ",
        "category": "Public Works", "description": " Rides ", "is_public": False}))
    assert changed == {
        **made, "title": "Big fair", "event_date": "2030-01-16", "start_time": "9 am", "end_time": "5 pm", "location": "Square",
        "category": "Public Works", "description": "Rides", "is_public": False}
    assert ok(admin_client.patch(url, json={"category": "Party"}))["category"] == "Community Event"
    assert ok(admin_client.delete(url)) == {"deleted": True, "id": made["id"]}
    assert ok(admin_client.get(f"{URL}/events")) == []
    assert audits("calendar.event") == [
        ("admin", f"calendar.event_{what}", "calendar_events", str(made["id"])) for what in ("created", "updated", "updated", "deleted")]


def test_what_staff_cannot_save(admin_client):
    url = f"{URL}/events/{add_event(admin_client)['id']}"
    refused = [
        admin_client.post(f"{URL}/events", json={"title": " ", "event_date": "2030-01-15"}),
        admin_client.post(f"{URL}/events", json={"title": "Fair", "event_date": "soon"}),
        admin_client.patch(url, json={"title": " "}),
        admin_client.patch(url, json={"event_date": "soon"}),
        admin_client.patch(url, json={}),
        admin_client.patch(f"{URL}/events/999999", json={"title": "Fair"}),
        admin_client.delete(f"{URL}/events/999999"),
    ]
    assert [(r.status_code, r.json()["detail"]) for r in refused] == [
        (400, "Event title is required"), (400, "Event date must be YYYY-MM-DD"), (400, "Event title cannot be empty"),
        (400, "Event date must be YYYY-MM-DD"), (400, "No fields to update"), (404, "Event not found"), (404, "Event not found")]


def test_the_staff_list_comes_in_pages(admin_client):
    late, early = add_event(admin_client, event_date="2030-03-01")["id"], add_event(admin_client, event_date="2030-01-01")["id"]
    first = admin_client.get(f"{URL}/events", params={"limit": 1})
    assert [e["id"] for e in ok(first)] == [early]
    assert [e["id"] for e in ok(admin_client.get(f"{URL}/events", params={"limit": 1, "offset": 1}))] == [late]


def test_searching_events_hides_private_ones_from_residents(admin_client):
    from app.modules.calendar.queries import search_events
    from app.db import pool

    hidden = add_event(admin_client, title="Staff picnic", is_public=False, event_date="2030-01-01")["id"]
    shown = add_event(admin_client, title="Picnic", location="Park")["id"]
    add_event(admin_client, title="Parade")
    with pool.connection() as conn:
        def found(*args, **kwargs):
            return [r["id"] for r in search_events(conn, *args, **kwargs)]

        assert found("picnic", public_only=True) == found("park", public_only=True) == [shown]
        assert found("picnic", public_only=False) == [hidden, shown]
        assert found("picnic", date(2030, 1, 2), public_only=False) == [shown]
        assert len(found("", public_only=False)) == 3
        assert found("", public_only=False, limit=1) == [hidden]


def test_hours_the_city_holds_a_facility_are_explained(admin_client, anon_client):
    sql("INSERT INTO reservable_facilities (name, sort_order) VALUES ('Hall', 2)")
    sql("INSERT INTO agenda_preferences (id, meeting_location) VALUES (1, 'Hall') "
        "ON CONFLICT (id) DO UPDATE SET meeting_location = EXCLUDED.meeting_location")
    make_agenda(admin_client, meeting_date="2030-01-16", meeting_time="6:00 PM")
    (held,) = month(anon_client, "2030-01")["items"]
    assert (held["title"], held["event_date"], held["start_time"], held["end_time"]) == (
        "Hall — In use by the city", "2030-01-16", "18:00", "21:00")


def test_a_hold_is_explained_only_by_that_days_entry_at_that_place():
    from app.modules.calendar.public_month import _unexplained

    items = [{"event_date": "2031-05-01", "location": "Town Hall, Room 2"}]
    named = {"event_date": "2031-05-01", "location": "town hall"}
    elsewhere = {"event_date": "2031-05-01", "location": "Park Pavilion"}
    another_day = {"event_date": "2031-05-02", "location": "Town Hall"}
    assert _unexplained([named, elsewhere, another_day], items) == [elsewhere, another_day]
