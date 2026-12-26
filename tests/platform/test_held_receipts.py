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

"""When the limit for one address holds a receipt back, the answer says so, so the screen can."""

import importlib
from datetime import timedelta

import pytest

from app.civic_time import city_today
from tests.support.agendas import COMING, finalize, make_agenda
from tests.support.mail import collect, to
from tests.support.payments import make_bill, make_registration, ok, sql, uid
from tests.support.permits import sign_up

ADDRESS = "pat@example.com"


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def limit(monkeypatch, module, allowed) -> list[str]:
    """Answer this module's limit, and keep the kinds of receipt it asked about."""
    asked: list[str] = []

    def check(_email, purpose, **_):
        asked.append(purpose)
        return allowed

    monkeypatch.setattr(importlib.import_module(f"app.modules.{module}"), "check_public_confirm_email_rate_limit", check)
    return asked


def complaint(admin, anon, email):
    return ok(anon.post("/api/complaints/public", json={"conduct_description": "Loud", "complainant_email": email}))


def service_request(admin, anon, email):
    return ok(anon.post("/api/complaints/work-orders/public", json={
        "category": "Pothole / Street", "location": "1 Elm", "description": "Deep", "reporter_email": email}), 201)


def records_request(admin, anon, email):
    return ok(anon.post("/api/records/requests/public", json={"subject": "Budget", "requester_email": email, "requester_phone": "555-0100"}), 201)


def form_answer(admin, anon, email):
    form = ok(admin.post("/api/forms", json={"title": "Survey", "fields": [{"label": "Note"}]}), 201)["id"]
    return ok(anon.post(f"/api/forms/public/{form}/submit", json={"responses": {}, "submitter_email": email}), 201)


def speaker(admin, anon, email):
    agenda = finalize(admin, make_agenda(admin, meeting_date=COMING)["id"])["id"]
    return ok(anon.post(f"/api/agendas/public/{agenda}/speakers", json={"speaker_name": "Ann", "email": email, "phone": "555-0100"}), 201)


def registration(admin, anon, email):
    program = ok(admin.post("/api/calendar/programs", json={"title": "Swim", "start_date": "2099-06-01", "capacity": 9}), 201)["id"]
    return ok(anon.post(f"/api/calendar/programs/{program}/register", json={
        "participant_name": "Sam", "contact_email": email, "contact_phone": "555-0100"}), 201)


KINDS = [
    (complaint, "complaints.messages", "complaint"),
    (service_request, "complaints.messages", "service_request"),
    (records_request, "records.requests", "records_request"),
    (form_answer, "communications.forms.answering", "form"),
    (speaker, "agendas.live_meeting", "speaker"),
    (registration, "reservations.program_mail", "program"),
]


@pytest.mark.parametrize(("send", "module", "purpose"), KINDS, ids=[k[2] for k in KINDS])
@pytest.mark.parametrize("allowed", [True, False])
def test_a_receipt_held_back_is_said(admin_client, anon_client, sent, monkeypatch, send, module, purpose, allowed):
    asked = limit(monkeypatch, module, allowed)
    answer = send(admin_client, anon_client, ADDRESS)
    assert answer.get("receipt_held_back", False) is (not allowed)
    assert asked == [purpose]
    assert len(to(sent, ADDRESS)) == int(allowed)


@pytest.mark.parametrize(("send", "module", "purpose"), KINDS, ids=[k[2] for k in KINDS])
def test_without_an_address_nothing_is_held_back(admin_client, anon_client, sent, monkeypatch, send, module, purpose):
    asked = limit(monkeypatch, module, False)
    assert not send(admin_client, anon_client, "").get("receipt_held_back")
    assert asked == []


@pytest.mark.parametrize("allowed", [True, False])
def test_a_signed_in_persons_hall_request_says_so(api_app, sent, monkeypatch, allowed):
    person = sign_up(api_app)
    hall = sql("INSERT INTO reservable_facilities (name) VALUES (%s) RETURNING id", f"Hall {uid()}")[0]
    asked = limit(monkeypatch, "reservations.reservation_requests", allowed)
    answer = ok(person.post("/api/calendar/reservations/public", json={
        "facility_id": hall, "event_date": str(city_today() + timedelta(days=30)), "event_title": "Party", "requester_name": "Pat",
        "requester_email": person.user["email"]}), 201)
    assert answer.get("receipt_held_back", False) is (not allowed)
    assert asked == ["reservation"]
    assert any("Reservation" in m["subject"] for m in to(sent, person.user["email"])) is allowed


@pytest.mark.parametrize(("email", "allowed", "held"), [(ADDRESS, True, False), (ADDRESS, False, True), ("", False, False)])
def test_a_contest_says_so(admin_client, anon_client, sent, monkeypatch, email, allowed, held):
    bill = make_bill(admin_client, amount_due="$65.00")
    limit(monkeypatch, "citations.routes", allowed)
    answer = ok(anon_client.post("/api/payments/public/bills/contest", json={
        "reference_number": bill["reference_number"], "verify": "payer", "reason": "Not my car",
        "contact_email": email, "contact_phone": "555-0100"}))
    assert answer.get("receipt_held_back", False) is held
    assert len(to(sent, ADDRESS)) == int(bool(email) and allowed)


def test_a_visitor_nobody_can_email_is_told_of_no_held_receipt(anon_client, monkeypatch):
    hall = sql("INSERT INTO reservable_facilities (name) VALUES (%s) RETURNING id", f"Hall {uid()}")[0]
    asked = limit(monkeypatch, "reservations.reservation_requests", False)
    answer = ok(anon_client.post("/api/calendar/reservations/public", json={
        "facility_id": hall, "event_date": str(city_today() + timedelta(days=30)), "event_title": "Party",
        "requester_name": "Pat", "requester_email": ADDRESS}), 201)
    assert not answer.get("receipt_held_back") and asked == []


def test_only_categories_that_were_typed_are_listed(api_client):
    from app.db import pool
    from app.modules.records.queries import record_categories

    sql("INSERT INTO repository_documents (title, category) VALUES ('Lease', 'Leases'), ('Loose', '')")
    with pool.connection() as conn:
        assert record_categories(conn) == ["Leases"]


def test_a_registration_is_paid_only_by_its_own_payment(admin_client, anon_client):
    from app.db import pool
    from app.modules.reservations.program_queries import registration_is_paid

    owed, paid = (make_registration(admin_client, anon_client, payment_status=status) for status in ("unpaid", "paid"))
    with pool.connection() as conn:
        assert (registration_is_paid(conn, owed["id"]), registration_is_paid(conn, paid["id"])) == (False, True)
