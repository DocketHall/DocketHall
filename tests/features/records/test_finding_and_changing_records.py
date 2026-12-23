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

"""Files attached to notices and records: what is refused, what is removed, and what is cleaned up."""
"""Finding records in the lists, changing one and deleting one."""

from datetime import date, timedelta

import pytest

from tests.support.payments import ok, sql
from tests.support.website import audits, stored


def make(admin, title, **over) -> int:
    return ok(admin.post("/api/records", json={"title": title, **over}), 201)["id"]


@pytest.fixture()
def shelf(admin_client):
    """Two public records and a private one, unlike in every field that a list can be narrowed by."""
    make(admin_client, "Lease", category="Contract", counterparty="Acme", effective_date="2024-05-01", is_public=True)
    make(admin_client, "Fees", category="Policy", tags="water", effective_date="2025-05-01", is_public=True, status="archived")
    make(admin_client, "Easement", category="Contract", doc_number="E-7")


@pytest.mark.parametrize(("asked", "found"), [
    ({}, ["Easement", "Fees", "Lease"]),
    ({"category": " Contract "}, ["Easement", "Lease"]),
    ({"status": "archived"}, ["Fees"]),
    ({"status": "active", "q": "acme"}, ["Lease"]),
    ({"q": "WATER"}, ["Fees"]),
    ({"q": "e-7"}, ["Easement"]),
    ({"category": "Policy", "q": "acme"}, []),
])
def test_staff_narrow_the_list(admin_client, shelf, asked, found):
    assert sorted(r["title"] for r in ok(admin_client.get("/api/records", params=asked))["items"]) == found


@pytest.mark.parametrize(("asked", "found"), [
    ({}, ["Fees", "Lease"]),
    ({"category": " Contract "}, ["Lease"]),
    ({"year": "2025"}, ["Fees"]),
    ({"year": "2024", "q": "acme"}, ["Lease"]),
    ({"year": "2024", "category": "Policy"}, []),
])
def test_residents_narrow_the_public_list(anon_client, shelf, asked, found):
    assert [r["title"] for r in ok(anon_client.get("/api/records/public", params=asked))] == found


def test_the_public_list_uses_the_day_added_when_a_record_has_no_date(admin_client, anon_client):
    record = make(admin_client, "Undated", is_public=True)
    sql("UPDATE repository_documents SET created_at = '2019-07-01T12:00:00Z' WHERE id = %s", record)

    def titles(year):
        return [r["title"] for r in ok(anon_client.get("/api/records/public", params={"year": year}))]

    assert (titles("2019"), titles("2020")) == (["Undated"], [])


def test_the_number_of_expiring_records_does_not_depend_on_the_filters(admin_client):
    make(admin_client, "Soon", expiration_date=(date.today() + timedelta(days=5)).isoformat())
    make(admin_client, "Later", expiration_date=(date.today() + timedelta(days=500)).isoformat())
    assert ok(admin_client.get("/api/records", params={"q": "Later"}))["expiring_count"] == 1
    answer = ok(admin_client.get("/api/records", params={"expiring_only": True}))
    assert ([r["title"] for r in answer["items"]], answer["expiring_count"]) == (["Soon"], 1)


def test_requests_are_found_by_status_and_words(admin_client, anon_client):
    for name, subject in (("Pat", "Budget"), ("Sam", "Minutes")):
        ok(anon_client.post("/api/records/requests/public", json={"requester_name": name, "subject": subject}), 201)
    sql("UPDATE public_records_requests SET status = 'denied' WHERE subject = 'Budget'")

    def subjects(**asked):
        return [r["subject"] for r in ok(admin_client.get("/api/records/requests", params=asked))]

    assert subjects() == ["Minutes", "Budget"]
    assert subjects(status=" DENIED ") == ["Budget"]
    assert subjects(q="sam") == ["Minutes"]
    assert subjects(status="denied", q="sam") == []


def test_an_edit_changes_only_what_was_sent(admin_client):
    record = make(admin_client, "Lease", counterparty="Acme", tags="land", renewal_notice_days=60, is_public=True)
    before = ok(admin_client.get(f"/api/records/{record}"))
    # A number, category or title cannot be emptied; the other texts can.
    sent = {"title": " ", "category": "", "doc_number": "", "counterparty": " ", "is_public": False, "renewal_notice_days": 0}
    after = ok(admin_client.patch(f"/api/records/{record}", json=sent))
    changed = {name for name in before if before[name] != after[name]}
    assert changed == {"counterparty", "is_public", "renewal_notice_days", "updated_at"}
    assert (after["counterparty"], after["is_public"], after["renewal_notice_days"]) == ("", False, 0)
    assert admin_client.patch("/api/records/99999999", json=sent).status_code == 404


def test_a_deleted_record_takes_its_files_with_it(admin_client):
    record, before = make(admin_client, "Lease"), stored()
    ok(admin_client.post(f"/api/records/{record}/files", files={"file": ("p.txt", b"text", "text/plain")}), 201)
    assert len(stored() - before) == 1
    assert ok(admin_client.delete(f"/api/records/{record}")) == {"deleted": True, "id": record}
    assert stored() == before
    assert audits("records.deleted") == [("admin", "records.deleted", "repository_documents", str(record))]
    assert admin_client.delete(f"/api/records/{record}").status_code == 404


def test_a_deleted_request_takes_its_packet_with_it(admin_client, anon_client):
    ok(anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "Budget"}), 201)
    number, before = ok(admin_client.get("/api/records/requests"))[0]["id"], stored()
    url = f"/api/records/requests/{number}"
    for name in ("one.txt", "two.txt"):  # the second replaces the first
        ok(admin_client.post(f"{url}/fulfillment-file", files={"file": (name, b"text", "text/plain")}))
        assert len(stored() - before) == 1
    assert ok(admin_client.delete(url)) == {"deleted": True, "id": number}
    assert stored() == before
    assert admin_client.delete(url).status_code == 404


def search(*terms, internal=False):
    from app.db import pool
    from app.records.documents import search_records

    with pool.connection() as conn:
        return search_records(conn, list(terms), include_internal=internal)


def test_the_assistant_searches_what_the_reader_may_see(admin_client):
    make(admin_client, "Shown", is_public=True, notes="secret plan", tags="zebra")
    make(admin_client, "Hidden", notes="zebra")
    expired = make(admin_client, "Expired", is_public=True, auto_unpublish_on_expire=True, expiration_date="2020-01-01", doc_number="Zebra-1")
    unreadable = make(admin_client, "Unreadable", is_public=True, auto_unpublish_on_expire=True, tags="zebra")
    sql("UPDATE repository_documents SET expiration_date = 'when it ends' WHERE id = %s", unreadable)  # from an old import
    ok(admin_client.post(f"/api/records/{expired}/files", files={"file": ("map.txt", b"text", "text/plain")}), 201)

    def titles(*terms, internal=False):
        return [r["title"] for r in search(*terms, internal=internal)]

    assert titles("ZEBRA") == titles() == ["Shown"]
    assert titles("zebra", internal=True) == titles(internal=True) == ["Unreadable", "Expired", "Hidden", "Shown"]
    assert titles("secret") == titles("map") == []
    assert titles("secret", "map", internal=True) == ["Expired", "Shown"]
    assert search("zebra")[0]["notes"] == ""


@pytest.mark.parametrize(("over", "public"), [
    ({"is_public": True}, True),
    ({}, False),
    ({"is_public": True, "auto_unpublish_on_expire": True, "expiration_date": "2020-01-01"}, False),
])
def test_a_file_is_readable_while_its_record_is(admin_client, over, public):
    from app.db import pool
    from app.records.documents import readable_file

    record = make(admin_client, "Lease", **over)
    number = ok(admin_client.post(f"/api/records/{record}/files", files={"file": ("p.txt", b"text", "text/plain")}), 201)["files"][0]["id"]
    with pool.connection() as conn:
        assert readable_file(conn, number, include_internal=True)["filename"] == "p.txt"
        assert (readable_file(conn, number, include_internal=False) is not None) == public
        assert readable_file(conn, 99999999, include_internal=True) is None
