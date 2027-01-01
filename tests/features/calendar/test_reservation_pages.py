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

"""The public pages for what a city rents: their addresses and what they load."""

from __future__ import annotations

import uuid

import pytest

from app.modules.spots.links import default_link_name
from app.modules.reservations.links import facility_path, program_path
from app.registry.reserve_links import is_link_name
from tests.support.payments import sql


@pytest.mark.parametrize(
    ("name", "link"),
    [
        ("Storage Racks 2027", "storage-racks"),
        ("2031 season", "season"),
        ("2027", "spots"),
        ("Program 5 lockers", "rent-program-5-lockers"),
        ("Facility", "rent-facility"),
    ],
)
def test_a_link_name_is_made_from_the_period_name(name, link):
    assert default_link_name(name) == link
    assert is_link_name(link)


def test_facility_and_program_addresses_carry_the_id_and_name():
    assert facility_path(3, "Town Hall!") == "/reserve/facility-3-town-hall"
    assert program_path(7, "") == "/reserve/program-7"


def _period(admin, **over):
    tag = uuid.uuid4().hex[:6]
    made = admin.post("/api/calendar/spots/maps", json={"name": f"Room {tag}"})
    assert made.status_code == 201, made.text
    body = {
        "name": "Storage Racks 2031", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00",
        "ends_at": "2031-10-31T23:59", "price_cents": 4000, "map_ids": [made.json()["id"]], **over,
    }
    res = admin.post("/api/calendar/spots/periods", json=body)
    assert res.status_code == 201, res.text
    return res.json(), body


def test_a_link_name_can_be_edited_and_next_years_copy_keeps_it(admin_client):
    period, body = _period(admin_client)
    assert period["link_name"] == "storage-racks"
    url = f"/api/calendar/spots/periods/{period['id']}"

    renamed = admin_client.put(url, json={**body, "link_name": "Racks"})
    assert renamed.json()["link_name"] == "racks"
    # Saving without one, or under a new name, leaves the address alone.
    assert admin_client.put(url, json={**body, "name": "Summer 2031"}).json()["link_name"] == "racks"

    copy = admin_client.post(f"{url}/copy")
    assert copy.status_code == 201, copy.text
    assert copy.json()["link_name"] == "racks"


@pytest.mark.parametrize("bad", ["two words", "-racks", "facility-3-hall", "program-9"])
def test_a_link_name_that_is_no_address_is_refused(admin_client, bad):
    period, body = _period(admin_client)
    res = admin_client.put(f"/api/calendar/spots/periods/{period['id']}", json={**body, "link_name": bad})
    assert res.status_code == 400, res.text


def test_a_period_saved_before_link_names_has_one(admin_client):
    period, _ = _period(admin_client)
    sql("UPDATE spot_periods SET link_name = '' WHERE id = %s", period["id"])
    listed = admin_client.get("/api/calendar/spots/periods").json()
    assert next(p for p in listed if p["id"] == period["id"])["link_name"] == "storage-racks"


def test_facilities_can_be_requested_with_the_calendar_turned_off(admin_client, anon_client):
    facility = admin_client.post("/api/calendar/facilities", json={"name": "Town Hall"}).json()
    sql(
        "INSERT INTO facility_reservations (reservation_number, facility_id, facility_name, event_date, requester_name, status) "
        "VALUES ('RES-T-1', %s, 'Town Hall', CURRENT_DATE + 30, 'Pat', 'approved')",
        facility["id"],
    )
    assert admin_client.patch("/api/modules/admin/calendar", json={"enabled": False}).status_code == 200

    assert anon_client.get("/api/calendar/public").status_code == 404
    data = anon_client.get("/api/calendar/facilities/public").json()
    assert [f["name"] for f in data["facilities"]] == ["Town Hall"]
    assert [(s["facility_id"], s["rental_mode"]) for s in data["booked_slots"]] == [(facility["id"], "full_day")]
    assert "requester_name" not in data["booked_slots"][0]


@pytest.mark.parametrize(("status", "known", "shown"), [
    ("approved", False, [False]), ("pending", True, [True]),
    # These do not hold the day, so it must stay open to others.
    ("pending", False, []), ("unconfirmed", False, []), ("declined", True, []), ("cancelled", True, []),
])
def test_the_facility_calendar_shows_exactly_what_holds_a_day(admin_client, anon_client, status, known, shown):
    facility = admin_client.post("/api/calendar/facilities", json={"name": "Town Hall"}).json()
    sql(
        "INSERT INTO facility_reservations (reservation_number, facility_id, facility_name, event_date, requester_name, status, contact_verified) "
        "VALUES ('RES-T-1', %s, 'Town Hall', CURRENT_DATE + 30, 'Pat', %s, %s)",
        facility["id"], status, known,
    )
    slots = anon_client.get("/api/calendar/facilities/public").json()["booked_slots"]
    assert [s["pending"] for s in slots] == shown
    day = sql("SELECT (CURRENT_DATE + 30)::text")[0]
    asked = admin_client.post("/api/calendar/reservations/public", json={
        "facility_id": facility["id"], "event_date": day, "requester_name": "Lee", "requester_phone": "555-0100"})
    assert asked.status_code == (409 if shown else 201), asked.text


def test_the_public_facility_list_follows_the_reservations_switch(admin_client, anon_client):
    res = admin_client.patch("/api/modules/admin/reservations", json={"features": {"reservations": False}})
    assert res.status_code == 200, res.text
    assert anon_client.get("/api/calendar/facilities/public").status_code == 404
