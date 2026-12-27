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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Staff edit and remove what the public directory shows."""

import pytest

from tests.support.payments import ok
from tests.support.questions import agree, question
from tests.support.website import audits

CONTACT = {"name": "Pat Clerk", "title_role": "Clerk", "department": "Office", "email": "pat@example.com", "phone": "555-0100",
           "office_hours": "9-5", "notes": "Ring twice", "is_elected": True, "sort_order": 3, "is_public": True}
FAQ = {"question": "When is pickup?", "answer": "Monday", "category": "Trash", "sort_order": 3, "is_public": True}
RESOURCE = {"name": "Elm Reading Room", "category": "Civic", "description": "Books", "address": "1 Main St", "phone": "555-0101",
            "email": "books@example.com", "website_url": "https://example.com/", "hours": "9-5", "is_featured": True,
            "sort_order": 3, "is_public": True}
SEAT = {"board_name": "Planning", "seat_name": "Seat 1", "member_name": "Sam", "email": "sam@example.com", "term_start": "2026-01-01",
        "term_end": "2030-01-01", "is_vacant": False, "is_public": True, "sort_order": 3, "notes": "Chair"}
KINDS = {"contacts": CONTACT, "faqs": FAQ, "resources": RESOURCE, "boards": SEAT}


@pytest.fixture(params=KINDS)
def entry(request, admin_client):
    url, body = f"/api/directory/{request.param}", KINDS[request.param]
    made = ok(agree(admin_client, "POST", url, json=body), 201)
    return f"{url}/{made['id']}", url, made, body


def _other(value):
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    if "@" in value:
        return "new@example.com"
    return "https://example.org/" if value.startswith("https") else "2029-02-02" if value[:2] == "20" else f"New {value}"


def test_each_field_can_be_changed_without_touching_the_others(admin_client, entry):
    url, _, now, body = entry
    for field in body:
        now = {**now, field: _other(body[field])}
        changed = ok(admin_client.patch(url, json={field: now[field]}))
        assert {**changed, "updated_at": ""} == {**now, "updated_at": ""}, field


def test_a_name_cannot_be_emptied(admin_client, entry):
    url, _, _, body = entry
    assert admin_client.patch(url, json={next(iter(body)): "  "}).status_code == 422


def test_a_hidden_or_deleted_entry_is_not_shown_to_the_public(admin_client, anon_client, entry):
    url, collection, made, body = entry
    name = str(body.get("member_name") or next(iter(body.values())))

    def public():
        return name in anon_client.get("/api/directory/public").text

    assert public()
    ok(admin_client.patch(url, json={"is_public": False}))
    assert not public()
    ok(agree(admin_client, "PATCH", url, json={"is_public": True}))
    assert public()
    assert ok(agree(admin_client, "DELETE", url)) == {"deleted": True, "id": made["id"]}
    assert not public()
    assert made["id"] not in [e["id"] for e in ok(admin_client.get(collection))]
    assert admin_client.delete(url).status_code == admin_client.patch(url, json={"sort_order": 1}).status_code == 404
    assert audits("directory.")[-1][1].endswith("_delete")


@pytest.mark.parametrize("kind", ["contacts", "resources", "locations"])
def test_a_listed_phone_number_has_digits_to_dial(admin_client, kind):
    url = f"/api/directory/{kind}"
    for phone in ("abc", "call 12"):
        assert admin_client.post(url, json={"name": "Desk", "phone": phone}).status_code == 422, phone
    made = [ok(admin_client.post(url, json={"name": "Desk", "phone": phone}), 201) for phone in ("", "911", "555-FOR-HELP")]
    assert [m["phone"] for m in made] == ["", "911", "555-FOR-HELP"]
    assert admin_client.patch(f"{url}/{made[1]['id']}", json={"phone": "abc"}).status_code == 422


def test_a_question_without_an_answer_is_not_shown_to_residents(admin_client):
    url, message = "/api/directory/faqs", "Write an answer, or uncheck Visible on Public Portal"
    res = admin_client.post(url, json={"question": "When?", "answer": "  "})
    assert (res.status_code, res.json()["detail"]) == (400, message)
    draft = ok(admin_client.post(url, json={"question": "When?", "is_public": False}), 201)["id"]
    res = admin_client.patch(f"{url}/{draft}", json={"is_public": True})
    assert (res.status_code, res.json()["detail"]) == (400, message)
    assert [f["is_public"] for f in ok(admin_client.get(url)) if f["id"] == draft] == [False]
    ok(agree(admin_client, "PATCH", f"{url}/{draft}", json={"is_public": True, "answer": "Monday"}))


@pytest.mark.parametrize(("url", "body", "title"), [
    ("/api/pages", {"title": "Parks", "body": "Open at dawn"}, "Publish the page “Parks”?"),
    ("/api/directory/faqs", {"question": "Dogs", "answer": "On a leash"}, "Publish the question “Dogs”?"),
    ("/api/forms", {"title": "Survey", "fields": [{"label": "Note"}]}, "Publish the form “Survey”?"),
])
def test_a_page_question_or_form_becomes_public_only_after_a_question(admin_client, url, body, title):
    def asked(res):
        said = question(res)
        return said["title"], said["because"], said["button"]

    def shown(number):
        return {row["id"]: row["is_public"] for row in ok(admin_client.get(url))}[number]

    publish = (title, ["Anyone can then read it on the city's website."], "Publish")
    ok(agree(admin_client, "POST", url, json=body), 201)  # another one, public already
    before = len(ok(admin_client.get(url)))
    assert asked(admin_client.post(url, json={**body, "is_public": True})) == publish
    assert len(ok(admin_client.get(url))) == before
    draft = ok(admin_client.post(url, json={**body, "is_public": False}), 201)["id"]
    ok(admin_client.patch(f"{url}/{draft}", json={"sort_order": 2}))
    assert asked(admin_client.patch(f"{url}/{draft}", json={"is_public": True})) == publish
    assert shown(draft) is False
    ok(agree(admin_client, "PATCH", f"{url}/{draft}", json={"is_public": True}))
    assert shown(draft) is True
    # It is public already, so nothing new is asked, and hiding it can be undone.
    ok(admin_client.patch(f"{url}/{draft}", json={"is_public": True, "sort_order": 3}))
    ok(admin_client.patch(f"{url}/{draft}", json={"is_public": False}))


def test_a_location_is_not_called_accessible_unless_someone_says_so(admin_client):
    assert ok(admin_client.post("/api/directory/locations", json={"name": "Old mill"}), 201)["ada_accessible"] is False
