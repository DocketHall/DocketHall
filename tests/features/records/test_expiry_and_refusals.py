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

"""When a record stops being public, what is refused, and who is told of a change."""

from datetime import timedelta

import pytest

from tests.support.payments import ok, sql, uid
from tests.support.questions import agree


def make(admin, title, **over) -> int:
    return ok(agree(admin, "POST", "/api/records", json={"title": title, **over}), 201)["id"]


def on_the_day(conn_call):
    from app.db import pool

    with pool.connection() as conn:
        return conn_call(conn)


@pytest.mark.parametrize(("ago", "public"), [(1, False), (0, True)])
def test_a_record_is_public_through_the_day_it_expires(admin_client, ago, public):
    from app.civic_time import city_today
    from app.modules.records import pages
    from app.modules.records.documents import is_file_public

    expires = (on_the_day(city_today) - timedelta(days=ago)).isoformat()
    record = make(admin_client, "Zebra lease", is_public=True, auto_unpublish_on_expire=True, expiration_date=expires)
    res = admin_client.post(f"/api/records/{record}/files", files={"file": ("p.txt", b"text", "text/plain")})
    file_id = ok(res, 201)["files"][0]["id"]
    assert on_the_day(lambda conn: is_file_public(conn, file_id)) is public
    assert [r["title"] for r in on_the_day(lambda conn: pages.search(conn, "zebra"))] == (["Zebra lease"] if public else [])


def test_search_finds_an_older_record_behind_many_expired_ones(admin_client, anon_client):
    word = f"zoning{uid()}"
    make(admin_client, f"{word} in force", is_public=True, auto_unpublish_on_expire=True)
    for n in range(12):
        make(admin_client, f"{word} {n}", is_public=True, auto_unpublish_on_expire=True, expiration_date="2020-01-01")
    listed = ok(anon_client.get(f"/api/records/public?q={word}"))
    found = ok(anon_client.get(f"/api/public/search?q={word}"))["results"]
    assert [r["title"] for r in listed] == [r["title"] for r in found] == [f"{word} in force"]


def test_a_record_with_an_expiry_date_nobody_can_read_stays_off_the_site(admin_client, anon_client):
    record = make(admin_client, "Old lease", is_public=True, auto_unpublish_on_expire=True)
    for text, shown in (("soon", []), ("2099-1-1", []), ("2099-01-01", ["Old lease"])):
        sql("UPDATE repository_documents SET expiration_date = %s WHERE id = %s", text, record)
        assert [r["title"] for r in ok(anon_client.get("/api/records/public"))] == shown
        assert ok(admin_client.get(f"/api/records/{record}"))["hidden_as_expired"] is (shown == [])


def test_a_record_without_an_expiry_date_is_counted_as_public(admin_client):
    from app.modules.records import pages

    make(admin_client, "Charter", is_public=True, auto_unpublish_on_expire=True)
    assert on_the_day(pages.public_figures)[0]["value"] == 1


def test_a_record_needs_a_title_and_a_known_status(admin_client):
    assert admin_client.post("/api/records", json={"title": "  "}).status_code == 422
    record = make(admin_client, "Lease")
    assert admin_client.patch(f"/api/records/{record}", json={"status": "lost"}).status_code == 400
    assert ok(admin_client.patch(f"/api/records/{record}", json={"status": "archived"}))["status"] == "archived"


def test_subscribers_hear_of_a_record_only_when_it_becomes_public(admin_client, monkeypatch):
    told = []
    monkeypatch.setattr("app.announcements.notify_topic_subscribers", lambda topic, subject, *a, **kw: told.append(subject))
    shown = make(admin_client, "Shown", is_public=True)
    hidden = make(admin_client, "Hidden")
    told.clear()
    ok(admin_client.patch(f"/api/records/{shown}", json={"tags": "land"}))
    ok(admin_client.patch(f"/api/records/{hidden}", json={"tags": "land"}))
    assert told == []
    ok(agree(admin_client, "PATCH", f"/api/records/{hidden}", json={"is_public": True}))
    assert told == ["[DocketHall] New Public Record Published: Hidden"]


def test_an_empty_file_is_refused(admin_client):
    record = make(admin_client, "Lease")
    res = admin_client.post(f"/api/records/{record}/files", files={"file": ("p.txt", b"", "text/plain")})
    assert (res.status_code, res.json()["detail"]) == (400, "Uploaded file is empty")


def ask(anon_client) -> str:
    asked = {"requester_name": "Pat", "requester_email": "pat@example.com", "subject": "Budget"}
    return ok(anon_client.post("/api/records/requests/public", json=asked), 201)["request_number"]


def test_an_unknown_request_number_finds_nothing(anon_client):
    res = anon_client.get("/api/records/requests/public-lookup", params={"request_number": "FOIA-1999-9999"})
    assert res.status_code == 404


def test_the_requester_is_told_as_soon_as_the_first_packet_is_ready(admin_client, anon_client, monkeypatch):
    sent = []
    ask(anon_client)
    number = sql("SELECT id FROM public_records_requests")[0]
    monkeypatch.setattr("app.mail.send_direct_email", lambda to, subject, *a, **kw: sent.append(to))
    url = f"/api/records/requests/{number}/fulfillment-file"
    ok(admin_client.post(url, files={"file": ("packet.txt", b"records", "text/plain")}))
    assert sent == [["pat@example.com"]]


def test_a_packet_of_exactly_the_largest_size_is_taken(admin_client, anon_client, monkeypatch):
    ask(anon_client)
    url = f"/api/records/requests/{sql('SELECT id FROM public_records_requests')[0]}/fulfillment-file"
    monkeypatch.setattr("app.modules.records.request_routes.MAX_REPO_FILE_BYTES", 7)
    assert admin_client.post(url, files={"file": ("packet.txt", b"recordsx", "text/plain")}).status_code == 400
    ok(admin_client.post(url, files={"file": ("packet.txt", b"records", "text/plain")}))
