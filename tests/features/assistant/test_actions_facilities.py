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


"""Which facilities the assistant can create and book."""

from datetime import date, timedelta

import pytest

from app.values.civic_time import city_today
from app.db import pool
from app.modules.reservations.handlers import name_facility
from tests.support.assistant import done, refused, sql

SOON = (date.today() + timedelta(days=30)).isoformat()
PAT = {"requester_name": "Pat", "requester_phone": "555-0100"}
pytestmark = pytest.mark.usefixtures("admin_client")


@pytest.fixture(autouse=True)
def lodge(admin_client):
    sql("INSERT INTO reservable_facilities (name, daily_fee, hourly_fee) VALUES ('Lodge', '$80.00', '$20.00 per hour')")


def test_an_inactive_facility_cannot_be_booked():
    sql("UPDATE reservable_facilities SET is_active = FALSE WHERE name = 'Lodge'")
    assert refused("create_facility_reservation", facility_name="Lodge", **PAT, event_date=SOON).startswith(
        "Active facility matching 'Lodge' not found"
    )


def test_a_facility_can_be_booked_for_today():
    with pool.connection() as conn:
        today = city_today(conn).isoformat()
    assert done("create_facility_reservation", facility_name="Lodge", **PAT, event_date=today)["event_date"] == today


def test_a_booking_must_end_later_than_it_starts():
    assert refused("create_facility_reservation", facility_name="Lodge", **PAT, event_date=SOON,
                   start_time="10:00", end_time="10:00") == "end_time: End time must be after start time"


def test_a_new_facility_needs_a_name():
    assert refused("create_facility", name=" ") == "name: This is required"


def test_a_facility_with_another_name_can_be_added():
    done("create_facility", name="Shelter")
    assert sql("SELECT count(*) FROM reservable_facilities WHERE name = 'Shelter'") == [(1,)]


def test_a_proposed_booking_takes_the_exact_name_of_an_existing_facility():
    assert name_facility({"facility_name": " lodge "}, [])["facility_name"] == "Lodge"


def test_a_booking_can_be_proposed_with_the_facility_it_needs():
    args = {"facility_name": "Shelter"}
    assert name_facility(args, [{"tool": "create_facility", "args": {"name": "Shelter"}}]) == args


def test_the_assistant_books_no_hours_too_short_to_rent():
    assert refused("create_facility_reservation", facility_name="Lodge", **PAT, event_date=SOON,
                   start_time="10:00", end_time="10:29") == "end_time: An hourly rental is at least 30 minutes"


def test_a_capacity_in_words_is_not_saved():
    assert refused("create_facility", name="Barn", capacity="many") == "capacity: Enter how many people fit as a whole number, such as 60"
