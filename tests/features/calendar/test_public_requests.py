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


"""What people get back when they reserve a facility or join a program: numbers, mail and places in line."""

import re
from datetime import date, timedelta

import pytest

from tests.support.complaints import limit_rates
from tests.support.payments import ok, sql

URL = "/api/calendar"


@pytest.fixture()
def mail(monkeypatch):
    from app.city_calendar import programs as calendar_programs, routes as calendar_routes

    sent = []

    def send(to_emails, subject, body, **_):
        sent.append((to_emails[0], subject, body))
        return 1

    monkeypatch.setattr(calendar_routes, "send_direct_email", send)
    monkeypatch.setattr(calendar_programs, "send_direct_email", send)
    return sent


@pytest.fixture()
def program(admin_client):
    return ok(admin_client.post(f"{URL}/programs", json={"title": "Camp", "start_date": "2099-06-01", "capacity": 20}), 201)["id"]


def join(client, program, name="Sam", email="", phone="555-0100"):
    return client.post(f"{URL}/programs/{program}/register", json={"participant_name": name, "contact_email": email, "contact_phone": phone})


def reserve(client, email="", days=30):
    hall = sql("INSERT INTO reservable_facilities (name) VALUES ('Hall ' || gen_random_uuid()) RETURNING id")[0]
    return client.post(f"{URL}/reservations/public", json={
        "facility_id": hall, "event_date": (date.today() + timedelta(days=days)).isoformat(), "requester_name": "Sam",
        "requester_email": email, "requester_phone": "555-0100"})


def test_numbers_cannot_be_guessed(anon_client, program):
    reservations = [ok(reserve(anon_client), 201) for _ in range(2)]
    registrations = [ok(join(anon_client, program, name), 201) for name in ("Sam", "Lee")]
    for made, field, prefix in ((reservations, "reservation_number", "RES"), (registrations, "registration_number", "REG")):
        parts = [re.fullmatch(prefix + r"-\d{4}-(\d{4,})-([0-9A-F]{8})", m[field]).groups() for m in made]
        assert [int(number) for number, _ in parts] == [m["id"] for m in made]
        assert parts[0][1] != parts[1][1]


def test_looking_up_a_reservation_does_not_show_staff_notes(admin_client, anon_client):
    made = ok(reserve(anon_client), 201)
    ok(admin_client.patch(f"{URL}/reservations/{made['id']}", json={"staff_notes": "Broke a window"}))
    found = anon_client.get(f"{URL}/reservations/public-lookup", params={"reservation_number": made["reservation_number"].lower()})
    assert ok(found)["id"] == made["id"]
    assert "window" not in found.text


def test_registration_mail_does_not_repeat_what_was_typed(anon_client, program, mail):
    ok(join(anon_client, program, "Win a prize at spam.example.com", "kim@example.com"), 201)
    ((to, subject, body),) = mail
    assert to == "kim@example.com"
    assert "prize" not in subject + body


def test_one_address_gets_three_registration_mails_an_hour(anon_client, program, mail, monkeypatch):
    limit_rates(monkeypatch)
    for name in ("One", "Two", "Three", "Four"):
        ok(join(anon_client, program, name, "kim@example.com"), 201)
    ok(join(anon_client, program, "Five", "lee@example.com"), 201)
    assert [to for to, *_ in mail] == ["kim@example.com"] * 3 + ["lee@example.com"]


def test_one_address_gets_three_reservation_mails_an_hour(anon_client, admin_client, mail, monkeypatch):
    from app.city_calendar import routes as calendar_routes

    limit_rates(monkeypatch)
    monkeypatch.setattr(calendar_routes, "_get_smtp_config", lambda conn: ("smtp.example.com",))
    monkeypatch.setenv("APP_BASE_URL", "https://city.example.com")
    assert [reserve(anon_client, "kim@example.com").status_code for _ in range(4)] == [201, 201, 201, 429]
    assert len(mail) == 3
    ok(reserve(admin_client, "kim@example.com"), 201)
    assert len(mail) == 3


@pytest.mark.parametrize(("capacity", "places"), [(1, 50), (30, 60)])
def test_a_waiting_list_can_fill_up(anon_client, program, capacity, places):
    sql("UPDATE recreation_programs SET capacity = %s WHERE id = %s", capacity, program)
    sql("INSERT INTO program_registrations (program_id, registration_number, participant_name, status) "
        "SELECT %s, 'REG-' || n, 'Child ' || n, CASE WHEN n <= %s THEN 'confirmed' ELSE 'waitlisted' END FROM generate_series(1, %s) n",
        program, capacity, capacity + places - 1)
    assert ok(join(anon_client, program), 201)["status"] == "waitlisted"
    full = join(anon_client, program, "Lee")
    assert (full.status_code, full.json()["detail"]) == (409, "Program waitlist is full")
