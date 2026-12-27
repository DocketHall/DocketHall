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


"""Booking city facilities through the assistant."""

from datetime import date, timedelta
import re

import pytest

from tests.support.assistant import done, refused, sql, while_uncommitted

pytestmark = pytest.mark.usefixtures("admin_client")
DAY = {"facility_name": "Pavilion", "event_date": (date.today() + timedelta(days=30)).isoformat(), "requester_name": "Pat", "requester_phone": "555-0100"}


@pytest.fixture(autouse=True)
def pavilion(admin_client):
    return sql(
        "INSERT INTO reservable_facilities (name, daily_fee, hourly_fee, deposit_amount) "
        "VALUES ('Pavilion', '$80.00', '$20.00', '$50.00') RETURNING id"
    )[0][0]


def book(facility, status="approved", number="RES-OTHER"):
    return (
        "INSERT INTO facility_reservations (reservation_number, facility_id, facility_name, event_date, requester_name, status) "
        "VALUES (%s, %s, 'Pavilion', %s, 'Sam', %s)", (number, facility, DAY["event_date"], status),
    )


@pytest.mark.parametrize("times,fee", [
    ({}, "$80.00 + $50.00 deposit"),
    ({"start_time": "9:00", "end_time": "11:30"}, "$50.00 + $50.00 deposit"),
])
def test_a_booking_gets_the_posted_fee_and_a_number_nobody_can_guess(times, fee):
    made = done("create_facility_reservation", **DAY, **times)
    assert re.fullmatch(r"RES-\d{4}-\d{4,}-[0-9A-F]{8}", made["reservation_number"])
    assert sql("SELECT fee_amount, status, reservation_number FROM facility_reservations") == [(fee, "pending", made["reservation_number"])]


@pytest.mark.parametrize("change,problem", [
    ({"event_date": "2020-01-01"}, "past"),
    ({"requester_email": "not-an-email"}, "email"),
    ({"start_time": "10:00"}, "Start time and end time are required"),
    ({"start_time": "12:00", "end_time": "10:00"}, "after start"),
    ({"start_time": "noon", "end_time": "13:00"}, "time"),
    ({"requester_name": " "}, "name"),
    ({"requester_phone": ""}, "email address or a phone number"),
    ({"requester_phone": "abc"}, "phone"),
    ({"event_date": "2099-06-01"}, "365 days"),
    ({"notes": "x" * 2001}, "2000"),
])
def test_impossible_bookings_are_refused(change, problem):
    assert problem in refused("create_facility_reservation", **{**DAY, **change})
    assert sql("SELECT count(*) FROM facility_reservations") == [(0,)]


def test_a_facility_without_an_hourly_fee_is_booked_by_the_day(pavilion):
    sql("UPDATE reservable_facilities SET hourly_fee = '' WHERE id = %s", pavilion)
    assert "full-day" in refused("create_facility_reservation", **DAY, start_time="9:00", end_time="10:00")


def test_facilities_are_listed_in_the_order_staff_gave_them(pavilion):
    sql("INSERT INTO reservable_facilities (name, sort_order, is_active) VALUES "
        "('Zoo', 0, TRUE), ('Arena', 0, TRUE), ('Barn', -1, TRUE), ('Closed', -2, FALSE)")
    assert [f["name"] for f in done("list_facilities")["facilities"]] == ["Barn", "Pavilion", "Zoo", "Arena"]


def test_a_request_whose_emailed_link_has_expired_is_hidden_as_on_the_staff_screen(admin_client, pavilion):
    query, params = book(pavilion, "unconfirmed")
    sql(query, *params)

    def listed():
        screen = admin_client.get("/api/calendar/reservations", params={"status": "unconfirmed"})
        assert screen.status_code == 200, screen.text
        assistant = done("list_facility_reservations", status="Unconfirmed")["reservations"]
        numbers = [r["reservation_number"] for r in assistant]
        assert numbers == [r["reservation_number"] for r in screen.json()]
        return numbers

    sql("UPDATE facility_reservations SET confirm_expires_at = now() + interval '1 hour'")
    assert listed() == ["RES-OTHER"]
    sql("UPDATE facility_reservations SET confirm_expires_at = now() - interval '1 hour'")
    assert listed() == []
    assert done("list_facility_reservations")["reservations"] == []


@pytest.mark.parametrize(("asked", "found"), [
    ("denied", ["RES-DECLINED"]), ("Declined", ["RES-DECLINED"]), ("cancelled", ["RES-CANCELLED"]),
    ("all", ["RES-APPROVED", "RES-CANCELLED", "RES-DECLINED", "RES-PENDING"]),
])
def test_requests_are_listed_by_the_status_that_is_stored(pavilion, asked, found):
    for status in ("pending", "approved", "declined", "cancelled"):
        query, params = book(pavilion, status, f"RES-{status.upper()}")
        sql(query, *params)
    listed = done("list_facility_reservations", status=asked)["reservations"]
    assert sorted(r["reservation_number"] for r in listed) == found


def test_an_unknown_status_is_reported_with_the_real_ones():
    assert "declined" in refused("list_facility_reservations", status="rejected")


def test_two_bookings_at_the_same_moment_do_not_both_succeed(pavilion):
    query, params = book(pavilion)
    error = while_uncommitted(
        "WITH held AS (SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE) "
        + query.replace("VALUES (%s, %s,", "SELECT %s, held.id,").replace("%s)", "%s FROM held"),
        (pavilion, params[0], *params[2:]),
        lambda: refused("create_facility_reservation", **DAY),
    )
    assert "Pavilion already has a conflicting reservation (RES-OTHER)" in error
    assert sql("SELECT reservation_number FROM facility_reservations") == [("RES-OTHER",)]


def test_a_decision_locks_the_facility_before_the_booking(pavilion):
    """Every booking step locks in this order, so two of them cannot wait for each other."""
    query, params = book(pavilion, "pending")
    sql(query, *params)
    rid = sql("SELECT id FROM facility_reservations")[0][0]
    free = []
    result = while_uncommitted(
        "SELECT 1 FROM reservable_facilities WHERE id = %s FOR UPDATE", (pavilion,),
        lambda: done("decide_facility_reservation", reservation_id=rid, status="approved"),
        meanwhile=lambda: free.append(sql(
            "SELECT status FROM facility_reservations WHERE id = %s FOR UPDATE SKIP LOCKED", rid)),
    )
    assert free == [[("pending",)]] and result["status"] == "approved"


def test_a_day_that_is_taken_cannot_be_approved_twice(pavilion):
    for status, number in (("approved", "RES-A"), ("pending", "RES-B")):
        query, params = book(pavilion, status, number)
        sql(query, *params)
    rid = sql("SELECT id FROM facility_reservations WHERE reservation_number = 'RES-B'")[0][0]
    assert "Cannot approve" in refused("decide_facility_reservation", reservation_id=rid, status="approved")


def test_program_registrations_get_a_number_nobody_can_guess(admin_client):
    program = admin_client.post("/api/calendar/programs", json={
        "title": "Clinic", "start_date": "2099-06-01", "capacity": 5, "is_public": True, "status": "open"}).json()["id"]
    numbers = []
    for name in ("Sam", "Lee"):
        res = admin_client.post(f"/api/calendar/programs/{program}/register", json={
            "participant_name": name, "guardian_name": "Pat", "contact_email": f"{name.lower()}@example.com"})
        assert res.status_code == 201, res.text
        numbers.append(res.json()["registration_number"])
    assert all(re.fullmatch(r"REG-\d{4}-\d{4,}-[0-9A-F]{8}", n) for n in numbers)
    assert numbers[0][-8:] != numbers[1][-8:]


def test_fees_typed_without_a_dollar_sign_are_told_as_amounts(pavilion):
    sql("UPDATE reservable_facilities SET daily_fee = '80', hourly_fee = '20', deposit_amount = '50' WHERE id = %s", pavilion)
    [facility] = done("list_facilities")["facilities"]
    assert [facility[fee] for fee in ("daily_fee", "hourly_fee", "deposit_amount")] == ["$80.00", "$20.00", "$50.00"]
    query, params = book(pavilion)
    sql(query, *params)
    sql("UPDATE facility_reservations SET fee_amount = '80 + 50 deposit'")
    [booked] = done("list_facility_reservations")["reservations"]
    assert booked["fee_amount"] == "$80.00 + $50.00 deposit"
