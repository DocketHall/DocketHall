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

"""Records emails lead to the request or record they are about."""

import pytest

from tests.support.mail import SITE, collect, to
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree
from tests.support.website import subscribe


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.mark.parametrize("with_file", [True, False])
@pytest.mark.parametrize("status", ["in_review", "ready", "fulfilled"])
def test_the_requester_is_told_where_the_file_is(admin_client, anon_client, sent, status, with_file):
    number = ok(anon_client.post("/api/records/requests/public", json={
        "requester_name": "Noor", "requester_email": "noor@example.com", "subject": "Minutes"}), 201)["request_number"]
    if with_file:
        sql("UPDATE public_records_requests SET fulfillment_filename = 'packet.pdf' WHERE request_number = %s", number)
    sent.clear()
    request_id = sql("SELECT id FROM public_records_requests WHERE request_number = %s", number)[0]
    notes = {"response_notes": "Handed over at City Hall."} if status == "fulfilled" and not with_file else {}
    ok(admin_client.patch(f"/api/records/requests/{request_id}", json={"status": status, **notes}))
    if status == "in_review":  # only an answer is emailed
        assert to(sent, "noor@example.com") == []
        return
    (mail,) = to(sent, "noor@example.com")
    assert f"{SITE}/#records/{number}" in mail["body"]
    said = {"ready": "The city has finished your public records request", "fulfilled": "The city has answered your public records request"}
    assert said[status] in mail["body"] and "marked" not in mail["body"]
    assert ("contact City Hall" in mail["body"].replace("Contact", "contact")) != with_file
    assert ("A file is waiting for you" in mail["body"]) == with_file


@pytest.mark.parametrize("public_from_the_start", [True, False])
def test_a_published_record_is_linked(admin_client, sent, public_from_the_start):
    reader = subscribe("records")
    made = ok(agree(admin_client, "POST", "/api/records", json={"title": f"Budget {uid()}", "is_public": public_from_the_start}), 201)
    if not public_from_the_start:
        ok(agree(admin_client, "PATCH", f"/api/records/{made['id']}", json={"is_public": True}))
    (mail,) = to(sent, reader)
    assert f"{SITE}/#records/{made['doc_number']}" in mail["body"]


def ask(anon_client):
    """A new request with an email address: its id and number."""
    number = ok(anon_client.post("/api/records/requests/public", json={
        "requester_name": "Noor", "requester_email": "noor@example.com", "subject": "Minutes"}), 201)["request_number"]
    return sql("SELECT id FROM public_records_requests WHERE request_number = %s", number)[0], number


def test_without_a_site_address_the_email_says_how_else_to_get_the_file(admin_client, anon_client, sent, monkeypatch):
    from app.env import settings

    monkeypatch.setattr(settings, "app_base_url", "")
    monkeypatch.setattr("app.modules.records.requests.city_hall", lambda conn: "City Hall (5 Elm St, 555-0100)")
    request_id, number = ask(anon_client)
    sql("UPDATE public_records_requests SET fulfillment_filename = 'packet.pdf' WHERE id = %s", request_id)
    sent.clear()
    ok(admin_client.patch(f"/api/records/requests/{request_id}", json={"status": "ready"}))
    (mail,) = to(sent, "noor@example.com")
    assert "link below" not in mail["body"]
    assert f"Look up request {number} under Public Records" in mail["body"]
    assert "City Hall (5 Elm St, 555-0100)" in mail["body"]


@pytest.mark.parametrize(("notes", "said"), [
    ("Exempt under state law.", "The city's reason: Exempt under state law."),
    ("", "The city did not write down a reason. You can ask for one."),
])
def test_a_denial_gives_the_reason_and_whom_to_contact(admin_client, anon_client, sent, monkeypatch, notes, said):
    monkeypatch.setattr("app.modules.records.requests.city_hall", lambda conn: "City Hall (5 Elm St, 555-0100)")
    request_id, _ = ask(anon_client)
    sent.clear()
    ok(agree(admin_client, "PATCH", f"/api/records/requests/{request_id}", json={"status": "denied", "response_notes": notes}))
    (mail,) = to(sent, "noor@example.com")
    assert said in mail["body"]
    assert "Contact City Hall (5 Elm St, 555-0100) if you have questions about this decision." in mail["body"]


def test_a_denial_does_not_offer_a_file(admin_client, anon_client, sent):
    request_id, _ = ask(anon_client)
    sql("UPDATE public_records_requests SET fulfillment_filename = 'packet.pdf' WHERE id = %s", request_id)
    sent.clear()
    ok(agree(admin_client, "PATCH", f"/api/records/requests/{request_id}", json={"status": "denied"}))
    (mail,) = to(sent, "noor@example.com")
    assert "file is waiting" not in mail["body"]


def test_a_new_record_email_names_the_record_without_a_link(admin_client, sent, monkeypatch):
    from app.env import settings

    monkeypatch.setattr(settings, "app_base_url", "")
    reader = subscribe("records")
    made = ok(agree(admin_client, "POST", "/api/records", json={"title": "Budget", "is_public": True}), 201)
    (mail,) = to(sent, reader)
    assert "Budget has been published" in mail["body"] and made["doc_number"] in mail["body"]
