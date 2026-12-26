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
from tests.support.payments import ok, sql, uid
from tests.support.website import from_address, limit_visitors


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
    assert f"https://city.example/#complaints/{order['work_order_number']}" in second[1]


def test_emails_about_a_service_request_open_that_request(admin_client, anon_client, sent, monkeypatch):
    links = []
    monkeypatch.setattr("app.modules.complaints.work_orders.send_notification_email", lambda *a, **k: links.append(k["link_path"]))
    email = f"{uid().lower()}@example.com"
    order = ok(anon_client.post("/api/complaints/work-orders/public", json={
        "description": "Streetlight is out", "location": "12 Elm St", "reporter_email": email}), 201)
    number = order["work_order_number"]
    order_id = sql("SELECT id FROM public_works_orders WHERE work_order_number = %s", number)[0]
    assert links == [f"/app#complaints-manage/work_orders?edit=order-{order_id}"]
    ok(admin_client.patch(f"/api/complaints/work-orders/{order_id}", json={"status": "completed"}))
    assert f"https://city.example/#complaints/{number}" in sent(email)[-1][1]


def test_an_anonymous_complaint_is_not_confirmed(anon_client, sent):
    email = f"{uid().lower()}@example.com"
    ok(anon_client.post("/api/complaints/public", json={
        "conduct_description": "Noise", "complainant_email": email, "is_anonymous": True}))
    assert sent(email) == []


def send_filing(client, kind):
    if kind == "complaints_submitted":
        return client.post("/api/complaints/public", json={"conduct_description": "Tall grass"}).status_code
    if kind == "complaints_work_order":
        return client.post("/api/complaints/work-orders/public", json={"description": "Pothole", "location": "12 Elm St"}).status_code
    return client.post("/api/records/requests/public", json={"subject": "Budget"}).status_code


FILINGS = {
    "complaints_submitted": ("complaints", "app.modules.complaints.filing"),
    "complaints_work_order": ("public_works_orders", "app.modules.complaints.work_orders"),
    "records_foia": ("public_records_requests", "app.mail"),
}


@pytest.mark.parametrize("kind", FILINGS)
def test_a_flood_of_filings_is_kept_but_does_not_flood_the_staff_with_email(admin_client, anon_client, monkeypatch, kind):
    table, module = FILINGS[kind]
    told = []
    monkeypatch.setattr(f"{module}.send_notification_email", lambda event, *a, **kw: told.append(event))
    monkeypatch.setattr("app.public_limits._STAFF_MAILS_PER_KIND", 7)
    limit_visitors(monkeypatch)
    before = sql(f"SELECT count(*) FROM {table}")[0]
    counts = []
    for address, times in (("198.51.100.7", 6), ("198.51.100.8", 1), ("198.51.100.9", 1), ("198.51.100.10", 1)):
        from_address(monkeypatch, address)
        for _ in range(times):
            assert send_filing(anon_client, kind) in (200, 201)
        counts.append(len(told))
    assert counts == [5, 6, 7, 7]
    assert set(told) == {kind}
    assert sql(f"SELECT count(*) FROM {table}")[0] == before + 9


@pytest.mark.parametrize(("kind", "limit"), [
    ("complaints_submitted", "app.modules.complaints.public._MAX_FILINGS_PER_VISITOR"),
    ("complaints_work_order", "app.modules.complaints.public._MAX_FILINGS_PER_VISITOR"),
    ("records_foia", "app.modules.records.request_routes._MAX_REQUESTS_PER_VISITOR"),
])
def test_one_internet_address_files_only_so_much_in_a_day(admin_client, anon_client, monkeypatch, kind, limit):
    monkeypatch.setattr(limit, 2)
    limit_visitors(monkeypatch)
    from_address(monkeypatch, "198.51.100.7")
    codes = [send_filing(anon_client, kind) for _ in range(3)]
    assert 429 not in codes[:2] and codes[2] == 429
    from_address(monkeypatch, "198.51.100.8")
    assert send_filing(anon_client, kind) in (200, 201)


def test_a_signed_in_resident_has_the_same_daily_share_and_staff_have_none(admin_client, applicant_client, monkeypatch):
    monkeypatch.setattr("app.modules.complaints.public._MAX_FILINGS_PER_VISITOR", 2)
    limit_visitors(monkeypatch)

    def file(client):
        return client.post("/api/complaints", json={"conduct_description": "Tall grass"}).status_code

    assert [file(admin_client) for _ in range(3)] == [200] * 3
    assert [file(applicant_client) for _ in range(3)] == [200, 200, 429]
    assert file(admin_client) == 200


def test_staff_are_told_of_every_complaint_that_staff_enter(admin_client, monkeypatch):
    told = []
    monkeypatch.setattr("app.modules.complaints.filing.send_notification_email", lambda event, *a, **kw: told.append(event))
    limit_visitors(monkeypatch)
    for _ in range(6):
        ok(admin_client.post("/api/complaints", json={"conduct_description": "Tall grass"}))
    assert len(told) == 6
