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

"""Dates on public records, and how often one visitor may download."""

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree


@pytest.mark.parametrize("field", ["effective_date", "expiration_date"])
@pytest.mark.parametrize("value", ["13/01/2025", "2025-13-01", "soon"])
def test_a_date_that_cannot_be_read_is_refused(admin_client, field, value):
    assert admin_client.post("/api/records", json={"title": "Lease", field: value}).status_code == 400
    record = ok(agree(admin_client, "POST", "/api/records", json={"title": "Lease", field: "2025-12-01"}), 201)
    assert admin_client.patch(f"/api/records/{record['id']}", json={field: value}).status_code == 400
    assert ok(admin_client.get(f"/api/records/{record['id']}"))[field] == "2025-12-01"


def test_a_record_with_an_unreadable_expiry_date_is_hidden(admin_client, anon_client):
    record = ok(agree(admin_client, "POST", "/api/records", json={
        "title": "Zebrafish", "is_public": True, "auto_unpublish_on_expire": True, "expiration_date": "2099-01-01"}), 201)["id"]
    file_id = ok(admin_client.post(f"/api/records/{record}/files", files={"file": ("p.txt", b"text", "text/plain")}), 201)["files"][0]["id"]

    def seen():
        return (len(ok(anon_client.get("/api/records/public", params={"q": "Zebrafish"}))),
                len(ok(anon_client.get("/api/public/search", params={"q": "Zebrafish"}))["results"]),
                anon_client.get(f"/api/records/public/files/{file_id}/download").status_code)

    assert seen() == (1, 1, 200)
    sql("UPDATE repository_documents SET expiration_date = 'when it ends' WHERE id = %s", record)  # from an old import
    assert seen() == (0, 0, 404)


def test_public_downloads_are_limited_to_thirty_a_minute(anon_client, monkeypatch):
    from app import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    try:
        # Different files count together.
        answers = [anon_client.get(f"/api/records/public/files/{n}/download").status_code for n in range(1, 32)]
    finally:
        rate_limit.rate_limiter.reset()
    assert answers == [404] * 30 + [429]


def test_a_record_cannot_expire_before_it_takes_effect(admin_client):
    bad = {"title": "Lease", "effective_date": "2027-05-01", "expiration_date": "2027-04-30"}
    res = agree(admin_client, "POST", "/api/records", json=bad)
    assert (res.status_code, res.json()["detail"][0]["loc"]) == (400, ["body", "expiration_date"])
    made = agree(admin_client, "POST", "/api/records", json={**bad, "expiration_date": "2027-05-01"})
    assert made.status_code == 201, made.text
    url = f"/api/records/{made.json()['id']}"
    for change in ({"expiration_date": "2027-04-30"}, {"effective_date": "2027-05-02"}):
        assert admin_client.patch(url, json=change).status_code == 400
    record = admin_client.get(url).json()
    assert (record["effective_date"], record["expiration_date"]) == ("2027-05-01", "2027-05-01")
    assert admin_client.patch(url, json={"expiration_date": ""}).status_code == 200


def test_two_records_cannot_have_the_same_number(admin_client):
    def add(number, title="Lease"):
        return agree(admin_client, "POST", "/api/records", json={"title": title, "doc_number": number})

    first, other = add("C-100"), add("C-101")
    assert (first.status_code, other.status_code) == (201, 201)
    res = add(" c-100 ")
    assert (res.status_code, res.json()["detail"]) == (409, "Another record already has the number c-100.")
    url = f"/api/records/{other.json()['id']}"
    assert admin_client.patch(url, json={"doc_number": "C-100"}).status_code == 409
    assert admin_client.patch(url, json={"doc_number": "c-101", "title": "Renamed"}).status_code == 200


def test_an_expired_record_that_is_hidden_does_not_read_as_public(admin_client):
    def add(**fields):
        res = agree(admin_client, "POST", "/api/records", json={"title": "Permit", "expiration_date": "2020-01-01", **fields})
        assert res.status_code == 201, res.text
        return res.json()["hidden_as_expired"]

    assert add(is_public=True, auto_unpublish_on_expire=True) is True
    assert add(is_public=True) is False
    assert add(auto_unpublish_on_expire=True) is False


@pytest.mark.parametrize("field", ["effective_date", "expiration_date"])
def test_a_date_that_does_not_exist_is_marked(admin_client, field):
    made = ok(admin_client.post("/api/records", json={"title": "Lease"}), 201)["id"]
    for res in (admin_client.post("/api/records", json={"title": "Deed", field: "2025-13-01"}),
                admin_client.patch(f"/api/records/{made}", json={field: "2025-13-01"})):
        assert (res.status_code, res.json()["detail"][0]["loc"], res.json()["detail"][0]["msg"]) == (
            400, ["body", field], "Enter the date as YYYY-MM-DD")
