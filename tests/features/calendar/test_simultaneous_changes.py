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


"""Bookings, payments and deletions of the same facility or program that happen at the same moment."""

from datetime import date

import pytest

from tests.support.complaints import during, waiting
from tests.support.payments import make_registration, make_reservation, ok, sql

URL = "/api/calendar"


@pytest.fixture()
def pair():
    """Two reservations for the same place and day: one cancelled, one still waiting for a decision."""
    first, second = make_reservation(status="cancelled"), make_reservation(status="pending")
    hall = sql("SELECT facility_id FROM facility_reservations WHERE id = %s", first["id"])[0]
    sql("UPDATE facility_reservations SET facility_id = %s WHERE id = %s", hall, second["id"])
    return {"first": first["id"], "second": second["id"], "hall": hall}


# Approves a booking the way the app does, with its facility locked.
APPROVE = ("WITH hall AS (SELECT id FROM reservable_facilities WHERE id = %(hall)s FOR UPDATE) "
           "UPDATE facility_reservations r SET status = 'approved' FROM hall WHERE r.id = %(first)s")


def test_a_day_is_not_approved_for_two_people(admin_client, pair):
    approve = lambda: admin_client.patch(f"{URL}/reservations/{pair['second']}", json={"status": "approved"})  # noqa: E731
    assert during(APPROVE, pair, approve)[0].status_code == 409
    assert sql("SELECT status FROM facility_reservations WHERE id = %s", pair["second"]) == ("pending",)


def test_a_day_cannot_be_requested_while_it_is_given_to_someone_else(anon_client, pair):
    sql("DELETE FROM facility_reservations WHERE id = %s", pair["second"])
    ask = lambda: anon_client.post(f"{URL}/reservations/public", json={  # noqa: E731
        "facility_id": pair["hall"], "event_date": date.today().isoformat(), "requester_name": "Sam", "requester_phone": "555-0100"})
    assert during(APPROVE, pair, ask)[0].status_code == 409
    assert sql("SELECT count(*) FROM facility_reservations") == (1,)


def test_a_reservation_paid_meanwhile_is_not_deleted(admin_client):
    made = make_reservation()
    pay = "UPDATE facility_reservations SET payment_status = 'paid' WHERE id = %s"
    assert during(pay, (made["id"],), lambda: admin_client.delete(f"{URL}/reservations/{made['id']}"))[0].status_code == 409
    assert sql("SELECT payment_status FROM facility_reservations WHERE id = %s", made["id"]) == ("paid",)


@pytest.mark.parametrize("kind", ["facility", "program"])
def test_a_facility_or_program_someone_just_paid_for_is_not_deleted(admin_client, kind):
    if kind == "facility":
        parent = sql("INSERT INTO reservable_facilities (name) VALUES ('Hall') RETURNING id")[0]
        pay = ("INSERT INTO facility_reservations (facility_id, reservation_number, facility_name, event_date, requester_name, payment_status) "
               "VALUES (%s, 'RES-1', 'Hall', CURRENT_DATE, 'Pat', 'Paid')")
        url, children = f"{URL}/facilities/{parent}", "facility_reservations"
    else:
        parent = sql("INSERT INTO recreation_programs (title, start_date) VALUES ('Camp', '2099-06-01') RETURNING id")[0]
        pay = "INSERT INTO program_registrations (program_id, registration_number, participant_name, payment_status) VALUES (%s, 'REG-1', 'Sam', 'Paid')"
        url, children = f"{URL}/programs/{parent}", "program_registrations"
    assert during(pay, (parent,), lambda: admin_client.delete(url))[0].status_code == 409
    assert sql(f"SELECT count(*) FROM {children}") == (1,)


@pytest.mark.parametrize("action", ["approve a reservation", "change a registration", "delete a registration"])
def test_the_facility_or_program_is_locked_first(admin_client, anon_client, action):
    """Every request locks in this order, so two of them cannot wait for each other."""
    if action == "approve a reservation":
        made = make_reservation(status="pending")
        child, parent, column, url = "facility_reservations", "reservable_facilities", "facility_id", f"{URL}/reservations/{made['id']}"
    else:
        made = make_registration(admin_client, anon_client)
        child, parent, column, url = "program_registrations", "recreation_programs", "program_id", f"{URL}/programs/registrations/{made['id']}"

    def child_is_free(conn):
        assert waiting() == 1
        conn.execute(f"SELECT 1 FROM {child} WHERE id = %s FOR UPDATE NOWAIT", (made["id"],))

    status = "approved" if child == "facility_reservations" else "cancelled"
    call = lambda: admin_client.delete(url) if action.startswith("delete") else admin_client.patch(url, json={"status": status})  # noqa: E731
    lock = f"SELECT 1 FROM {parent} WHERE id = (SELECT {column} FROM {child} WHERE id = %s) FOR UPDATE"
    ok(during(lock, (made["id"],), call, meanwhile=child_is_free)[0])
