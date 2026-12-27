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
from tests.support.questions import agree, question, yes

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
    res = during(APPROVE, pair, approve)[0]
    assert res.status_code == 409 and "Cannot approve" in res.json()["detail"], res.text
    assert sql("SELECT status FROM facility_reservations WHERE id = %s", pair["second"]) == ("pending",)


def test_a_day_cannot_be_requested_while_it_is_given_to_someone_else(anon_client, pair):
    sql("DELETE FROM facility_reservations WHERE id = %s", pair["second"])
    ask = lambda: anon_client.post(f"{URL}/reservations/public", json={  # noqa: E731
        "facility_id": pair["hall"], "event_date": date.today().isoformat(), "requester_name": "Sam", "requester_phone": "555-0100"})
    assert during(APPROVE, pair, ask)[0].status_code == 409
    assert sql("SELECT count(*) FROM facility_reservations") == (1,)


def test_a_reservation_paid_after_the_question_is_not_deleted(admin_client):
    made = make_reservation()
    url = f"{URL}/reservations/{made['id']}"
    answer = yes(question(admin_client.delete(url)))
    pay = "UPDATE facility_reservations SET payment_status = 'paid' WHERE id = %s"
    res = during(pay, (made["id"],), lambda: admin_client.delete(url, headers=answer))[0]
    assert res.json() == {"detail": "Cannot delete a paid reservation"}
    assert sql("SELECT payment_status FROM facility_reservations WHERE id = %s", made["id"]) == ("paid",)


@pytest.mark.parametrize("kind", ["facility", "program"])
def test_a_facility_or_program_paid_for_after_the_question_is_not_deleted(admin_client, kind):
    if kind == "facility":
        parent = sql("INSERT INTO reservable_facilities (name) VALUES ('Hall') RETURNING id")[0]
        pay = ("INSERT INTO facility_reservations (facility_id, reservation_number, facility_name, event_date, requester_name, payment_status) "
               "VALUES (%s, 'RES-1', 'Hall', CURRENT_DATE, 'Pat', 'paid')")
        url, children = f"{URL}/facilities/{parent}", "facility_reservations"
    else:
        parent = sql("INSERT INTO recreation_programs (title, start_date) VALUES ('Camp', '2099-06-01') RETURNING id")[0]
        pay = "INSERT INTO program_registrations (program_id, registration_number, participant_name, payment_status) VALUES (%s, 'REG-1', 'Sam', 'paid')"
        url, children = f"{URL}/programs/{parent}", "program_registrations"
    answer = yes(question(admin_client.delete(url)))
    res = during(pay, (parent,), lambda: admin_client.delete(url, headers=answer))[0]
    assert res.status_code == 409 and "paid" in res.json()["detail"] and "question" not in res.json(), res.text
    assert sql(f"SELECT count(*) FROM {children}") == (1,)


@pytest.mark.parametrize("action", ["approve a reservation", "change a registration"])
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
    asked = admin_client.patch(url, json={"status": status}) if status == "cancelled" else None
    answer = yes(question(asked)) if asked else {}
    call = lambda: admin_client.patch(url, json={"status": status}, headers=answer)  # noqa: E731
    lock = f"SELECT 1 FROM {parent} WHERE id = (SELECT {column} FROM {child} WHERE id = %s) FOR UPDATE"
    ok(during(lock, (made["id"],), call, meanwhile=child_is_free)[0])


@pytest.mark.parametrize("kind", ["reservation", "registration"])
def test_one_that_is_paid_after_the_question_is_asked_about_again(admin_client, anon_client, kind):
    """The yes was to cancelling something unpaid, so it does not count once a fee would have to be given back."""
    if kind == "reservation":
        made, table = make_reservation(), "facility_reservations"
        url = f"{URL}/reservations/{made['id']}"
    else:
        made, table = make_registration(admin_client, anon_client), "program_registrations"
        url = f"{URL}/programs/registrations/{made['id']}"
    cancel = {"status": "cancelled"}
    asked = question(admin_client.patch(url, json=cancel))
    assert not any("marked paid" in line for line in asked["because"])
    pay = f"UPDATE {table} SET payment_status = 'paid' WHERE id = %s"
    res = during(pay, (made["id"],), lambda: admin_client.patch(url, json=cancel, headers=yes(asked)))[0]
    assert any("marked paid" in line for line in question(res)["because"])
    assert sql(f"SELECT status FROM {table} WHERE id = %s", made["id"]) != ("cancelled",)
    ok(agree(admin_client, "PATCH", url, json=cancel))
    assert sql(f"SELECT status, payment_status FROM {table} WHERE id = %s", made["id"]) == ("cancelled", "paid")
