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

"""Finding records in the lists, changing one and deleting one."""

from datetime import date, timedelta

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree, question
from tests.support.website import audits, read_stored, stored


def make(admin, title, **over) -> int:
    return ok(agree(admin, "POST", "/api/records", json={"title": title, **over}), 201)["id"]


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


def test_a_record_with_no_date_is_listed_as_undated_and_under_no_year(admin_client, anon_client):
    record = make(admin_client, "Old minutes", is_public=True)
    make(admin_client, "Lease", effective_date="2019-05-01", is_public=True)
    sql("UPDATE repository_documents SET created_at = '2019-07-01T12:00:00Z' WHERE id = %s", record)

    def titles(year):
        return [r["title"] for r in ok(anon_client.get("/api/records/public", params={"year": year}))]

    assert (titles("2019"), titles("undated"), titles("Undated")) == (["Lease"], ["Old minutes"], ["Old minutes"])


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
    # A title cannot be emptied, and saying so is better than keeping the old one without a word.
    res = admin_client.patch(f"/api/records/{record}", json={"title": " ", "counterparty": "Other"})
    assert (res.status_code, res.json()["detail"][0]["loc"]) == (422, ["body", "title"])
    assert ok(admin_client.get(f"/api/records/{record}")) == before
    # Nor can a number or a category; the other texts can.
    sent = {"category": "", "doc_number": "", "counterparty": " ", "is_public": False, "renewal_notice_days": 0}
    after = ok(admin_client.patch(f"/api/records/{record}", json=sent))
    changed = {name for name in before if before[name] != after[name]}
    assert changed == {"counterparty", "is_public", "renewal_notice_days", "updated_at"}
    assert (after["counterparty"], after["is_public"], after["renewal_notice_days"]) == ("", False, 0)
    assert admin_client.patch("/api/records/99999999", json=sent).status_code == 404


def test_a_deleted_record_takes_its_files_with_it(admin_client):
    record, before = make(admin_client, "Lease"), stored()
    ok(admin_client.post(f"/api/records/{record}/files", files={"file": ("p.txt", b"text", "text/plain")}), 201)
    assert len(stored() - before) == 1
    for number, title in ((make(admin_client, "Deed"), "Deed"), (record, "Lease")):
        assert title in question(admin_client.delete(f"/api/records/{number}"))["title"]
    assert ok(agree(admin_client, "DELETE", f"/api/records/{record}")) == {"deleted": True, "id": record}
    assert stored() == before
    assert audits("records.deleted") == [("admin", "records.deleted", "repository_documents", str(record))]
    assert admin_client.delete(f"/api/records/{record}").status_code == 404


def test_a_deleted_request_takes_its_packet_with_it(admin_client, anon_client):
    ok(anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "Budget"}), 201)
    number, before = ok(admin_client.get("/api/records/requests"))[0]["id"], stored()
    url = f"/api/records/requests/{number}"
    for name in ("one.txt", "two.txt"):  # the second replaces the first
        ok(agree(admin_client, "POST", f"{url}/fulfillment-file", files={"file": (name, b"text", "text/plain")}))
        assert len(stored() - before) == 1
    ok(anon_client.post("/api/records/requests/public", json={"requester_name": "Kim", "subject": "Minutes"}), 201)
    other = f"/api/records/requests/{ok(admin_client.get('/api/records/requests'))[0]['id']}/fulfillment-file"
    ok(admin_client.post(other, files={"file": ("other.txt", b"text", "text/plain")}))  # a first file replaces nothing
    for address, name in ((other, "other.txt"), (f"{url}/fulfillment-file", "two.txt")):
        again = admin_client.post(address, files={"file": ("new.txt", b"text", "text/plain")})
        assert question(again)["title"] == f"Replace {name} with new.txt?"
    ok(agree(admin_client, "DELETE", other.removesuffix("/fulfillment-file")))
    assert ok(agree(admin_client, "DELETE", url)) == {"deleted": True, "id": number}
    assert stored() == before
    assert admin_client.delete(url).status_code == 404


def search(*terms, internal=False):
    from app.db import pool
    from app.modules.records.documents import search_records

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
    from app.modules.records.documents import readable_file

    record = make(admin_client, "Lease", **over)
    number = ok(admin_client.post(f"/api/records/{record}/files", files={"file": ("p.txt", b"text", "text/plain")}), 201)["files"][0]["id"]
    with pool.connection() as conn:
        assert readable_file(conn, number, include_internal=True)["filename"] == "p.txt"
        assert (readable_file(conn, number, include_internal=False) is not None) == public
        assert readable_file(conn, 99999999, include_internal=True) is None


def attach(admin, record, text) -> int:
    """Add a file holding this text. Returns the file's number."""
    res = admin.post(f"/api/records/{record}/files", files={"file": (f"{text}.txt", text.encode(), "text/plain")})
    return ok(res, 201)["files"][-1]["id"]


def files_of(admin, record) -> list[int]:
    return [f["id"] for f in ok(admin.get(f"/api/records/{record}"))["files"]]


def test_each_record_and_its_files_stand_alone(admin_client):
    lease, deed = make(admin_client, "Lease"), make(admin_client, "Deed")
    lease_file, deed_file = attach(admin_client, lease, "lease"), attach(admin_client, deed, "deed")
    second = attach(admin_client, deed, "survey")
    assert ok(admin_client.get(f"/api/records/{deed}"))["title"] == "Deed"

    assert admin_client.delete(f"/api/records/{lease}/files/{deed_file}").status_code == 404
    ok(agree(admin_client, "DELETE", f"/api/records/{deed}/files/{deed_file}"))
    assert files_of(admin_client, deed) == [second]

    ok(agree(admin_client, "DELETE", f"/api/records/{deed}"))
    assert files_of(admin_client, lease) == [lease_file]
    assert [read_stored(key) for key in stored()] == [b"lease"]


def test_residents_get_the_file_they_asked_for(admin_client, anon_client):
    from app.db import pool
    from app.modules.records.documents import is_file_public

    public = [attach(admin_client, make(admin_client, name, is_public=True), name) for name in ("first", "second")]
    private = attach(admin_client, make(admin_client, "private"), "private")
    url = "/api/records/public/files"
    assert anon_client.get(f"{url}/{public[1]}/download").content == b"second"
    assert anon_client.get(f"{url}/{private}/download").status_code == 404
    with pool.connection() as conn:
        assert [is_file_public(conn, number) for number in (*public, private)] == [True, True, False]


def test_work_on_one_request_leaves_the_others_alone(admin_client, anon_client):
    url = "/api/records/requests"
    made = {}
    for name in ("first", "second"):
        number = ok(anon_client.post(f"{url}/public", json={"requester_name": "Pat", "subject": name}), 201)["request_number"]
        made[name] = (sql("SELECT id FROM public_records_requests WHERE subject = %s", name)[0], number)

    def upload(name, text):
        ok(agree(admin_client, "POST", f"{url}/{made[name][0]}/fulfillment-file", files={"file": ("p.txt", text, "text/plain")}))

    def packet(name):
        return admin_client.get(f"{url}/{made[name][0]}/fulfillment-file").content

    upload("first", b"first")
    upload("second", b"second")
    assert packet("second") == b"second"
    found = ok(anon_client.get(f"{url}/public-lookup", params={"request_number": made["second"][1]}))
    assert found["subject"] == "second"

    upload("second", b"replacement")
    assert (packet("first"), packet("second")) == (b"first", b"replacement")

    ok(agree(admin_client, "DELETE", f"{url}/{made['second'][0]}"))
    assert [r["subject"] for r in ok(admin_client.get(url))] == ["first"]
    assert packet("first") == b"first"


def test_the_staff_list_names_every_category_in_use(admin_client, shelf):
    make(admin_client, "Spring", category="newsletter")
    make(admin_client, "Hearing", category="Public Notice")
    in_use = ok(admin_client.get("/api/records", params={"category": "Policy"}))["categories"]
    assert in_use == ["Contract", "newsletter", "Policy", "Public Notice"]


@pytest.mark.parametrize(("files", "public", "said"), [
    (0, False, []), (1, False, ["Its file is deleted too."]),
    (2, True, ["Its 2 files are deleted too.", "It is public now, and links to it stop working."])])
def test_deleting_a_record_says_what_goes_with_it(admin_client, files, public, said):
    record = make(admin_client, "Lease")
    for n in range(files):
        ok(admin_client.post(f"/api/records/{record}/files", files={"file": (f"{n}.txt", b"text", "text/plain")}), 201)
    sql("UPDATE repository_documents SET is_public = %s WHERE id = %s", public, record)
    asked = question(admin_client.delete(f"/api/records/{record}"))
    assert (asked["title"], asked["because"]) == ("Delete the record “Lease”?", [*said, "This cannot be undone."])
