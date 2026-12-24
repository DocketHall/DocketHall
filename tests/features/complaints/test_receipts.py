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

"""Whoever sends in a complaint or a request with an email address is sent its number, and nothing they typed."""
import json

import pytest

from tests.support.outbox import mail_settings
from tests.support.payments import ok, uid


@pytest.fixture()
def sent(monkeypatch):
    """Working mail. Returns a reader of the (subject, body) of what waits to be sent to an address."""
    from app.crypto import decrypt_secret
    from app.db import pool

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    mail_settings()

    def waiting(address):
        with pool.connection() as conn:
            found = conn.execute("SELECT payload FROM core_outbox WHERE kind = 'email' ORDER BY id").fetchall()
        mails = (json.loads(decrypt_secret(r["payload"])) for r in found)
        return [(m["subject"], m["body"]) for m in mails if m["to"] == [address]]

    return waiting


def test_a_complaint_and_a_service_request_are_confirmed_by_email(anon_client, sent):
    email = f"{uid().lower()}@example.com"
    complaint = ok(anon_client.post("/api/complaints/public", json={
        "conduct_description": "Grass is two feet tall", "complainant_email": email}))
    order = ok(anon_client.post("/api/complaints/work-orders/public", json={
        "description": "Streetlight is out", "location": "12 Elm St", "reporter_email": email}), 201)

    (first, second) = sent(email)
    assert complaint["complaint_number"] in first[0] and complaint["complaint_number"] in first[1]
    assert order["work_order_number"] in second[0] and order["work_order_number"] in second[1]
    assert "Grass" not in first[1] and "Streetlight" not in second[1]


def test_an_anonymous_complaint_is_not_confirmed(anon_client, sent):
    email = f"{uid().lower()}@example.com"
    ok(anon_client.post("/api/complaints/public", json={
        "conduct_description": "Noise", "complainant_email": email, "is_anonymous": True}))
    assert sent(email) == []
