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

"""Nobody can use the city's calendar to flood someone else's inbox: one address gets three messages an hour."""

from datetime import date, timedelta

import pytest

from tests.support.integrations import staff
from tests.support.payments import ok, sql, uid


@pytest.fixture()
def mail(monkeypatch):
    """Working mail and rate limits. Returns the address of each message."""
    from app.limits import rate_limit
    from app.modules.reservations import program_mail, reservation_mail, reservation_requests

    sent = []

    def send(to_emails, *_, **__):
        sent.extend(to_emails)
        return len(to_emails)

    for module in (reservation_mail, program_mail):
        monkeypatch.setattr(module, "send_direct_email", send)
    monkeypatch.setattr(reservation_requests, "get_smtp_config", lambda conn: ("smtp.example.com", 587, "city@example.com", "pw", ""))
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    yield sent
    rate_limit.rate_limiter.reset()


def book(client, address, day):
    hall = sql("INSERT INTO reservable_facilities (name) VALUES (%s) RETURNING id", f"Hall {uid()}")[0]
    return client.post("/api/calendar/reservations/public", json={
        "facility_id": hall, "event_date": (date.today() + timedelta(days=day)).isoformat(), "requester_name": "Pat", "requester_email": address})


def test_a_visitor_reserving_a_room(anon_client, mail):
    for day in range(1, 4):
        ok(book(anon_client, "pat@example.com", day), 201)
    refused = book(anon_client, "pat@example.com", 4)
    assert refused.status_code == 429 and "several confirmation emails" in refused.json()["detail"]
    ok(book(anon_client, "sam@example.com", 5), 201)
    assert mail == ["pat@example.com"] * 3 + ["sam@example.com"]


def test_a_signed_in_resident_reserving_a_room(api_client, mail):
    resident = staff(role="applicant")
    sql("UPDATE users SET email_verified = TRUE WHERE id = %s", resident.user_id)
    for day in range(1, 5):
        ok(book(resident, resident.email, day), 201)
        sql("UPDATE facility_reservations SET status = 'approved'")  # only so many may wait for an answer
    assert mail == [resident.email] * 3


def test_a_program_registration(admin_client, anon_client, mail):
    program = ok(admin_client.post("/api/calendar/programs", json={
        "title": "Camp", "start_date": "2099-06-01", "capacity": 9, "fee_amount": "$5.00"}), 201)["id"]
    for n in range(4):
        ok(anon_client.post(f"/api/calendar/programs/{program}/register", json={
            "participant_name": f"Kid {n}", "contact_email": "pat@example.com"}), 201)
    assert mail == ["pat@example.com"] * 3


def test_plus_addresses_share_one_mailboxs_limit(monkeypatch):
    from app.limits import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    try:
        asked = [rate_limit.check_public_confirm_email_rate_limit(a, "program") for a in ("pat@example.com", "pat+1@example.com", "Pat+2@example.com", "pat+3@example.com")]
        assert asked == [True, True, True, False]
        assert rate_limit.check_public_confirm_email_rate_limit("sam@example.com", "program")
    finally:
        rate_limit.rate_limiter.reset()
