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

"""Every search finds each typed word, in any order, and takes % and _ as they are typed."""

import pytest

from app.db import pool
from app.modules.communications.blog import queries as blog
from app.modules.communications.directory import queries as directory
from app.modules.communications.forms import queries as forms
from app.modules.communications.notices import queries as notices
from app.modules.communications.pages import queries as pages
from tests.support.payments import ok
from tests.support.permits import make_contractor
from tests.support.questions import agree

NOTICE, POST, CONTACT, FAQ, PAGE = "/api/notices", "/api/blog/posts", "/api/directory/contacts", "/api/directory/faqs", "/api/pages"
FORM = "/api/forms"
PLACE, SEAT, HELP = "/api/directory/locations", "/api/directory/boards", "/api/directory/resources"


@pytest.fixture
def content(admin_client):
    category = ok(admin_client.post("/api/blog/categories", json={"name": "News"}), 201)["id"]
    for path, first, second, more in (
        (NOTICE, "title", "body", {}), (CONTACT, "name", "department", {}), (FAQ, "question", "answer", {}), (PAGE, "title", "body", {}),
        (POST, "title", "body", {"category_id": category, "is_published": True}), (FORM, "title", "description", {"is_public": False}),
        (PLACE, "name", "description", {}), (SEAT, "board_name", "seat_name", {"is_vacant": True}), (HELP, "name", "description", {}),
    ):
        for start, end in (("Hearing on zoning_map", "Save 100% here"), ("Hearing on zoningXmap", "Save 100 here")):
            ok(agree(admin_client, "POST", path, json={first: start, second: end, **more}), 201)
    return admin_client


@pytest.mark.parametrize(("path", "part", "field"), [
    ("/api/notices", "", "title"), ("/api/blog/public", "posts", "title"), ("/api/directory/public", "contacts", "name"),
    ("/api/directory/public", "faqs", "question"), ("/api/pages/public", "pages", "title"),
    ("/api/directory/public", "locations", "name"), ("/api/directory/public", "boards", "board_name"),
    ("/api/directory/public", "resources", "name"),
])
def test_website_lists(content, path, part, field):
    def found(typed):
        answer = ok(content.get(path, params={"q": typed}))
        return sorted(row[field] for row in (answer[part] if part else answer))

    assert found("save hearing") == found("hearings") == ["Hearing on zoningXmap", "Hearing on zoning_map"]
    assert found("zoning_map") == found("100% zoning") == ["Hearing on zoning_map"]


def test_parcels_by_words_of_several_columns(admin_client, applicant_client):
    ok(admin_client.post("/api/permits/parcels", json={"parcel_id": "P-1", "address": "5 Oak Street", "owner_name": "Pat Doe"}), 201)

    def found(client, typed):
        return [row["parcel_id"] for row in ok(client.get("/api/permits/parcels", params={"q": typed}))]

    assert found(admin_client, "doe oak p-1") == found(admin_client, "") == ["P-1"]
    assert found(admin_client, "%") == found(admin_client, "P_1") == []
    assert found(applicant_client, "street p-1") == ["P-1"]
    assert found(applicant_client, "doe") == []  # the owner's name is only for staff


@pytest.mark.parametrize("path", [PLACE, SEAT, HELP, CONTACT, FAQ])
def test_what_is_not_public_is_not_found(admin_client, path):
    name = {FAQ: "question", SEAT: "board_name"}.get(path, "name")
    rest = {FAQ: {"answer": "Monday"}, SEAT: {"seat_name": "Chair", "is_vacant": True}}.get(path, {})
    for text, is_public in (("Shown maple", True), ("Hidden maple", False)):
        ok(agree(admin_client, "POST", path, json={name: text, "is_public": is_public, **rest}), 201)
    found = ok(admin_client.get("/api/directory/public", params={"q": "maple"}))[path.rsplit("/", 1)[1]]
    assert [row[name] for row in found] == ["Shown maple"]


ANYONE = {"public_only": False, "limit": 9}


@pytest.mark.parametrize("find", [
    lambda conn, word: blog.latest_posts(conn, search=word, **ANYONE), lambda conn, word: blog.posts_mentioning(conn, [word], **ANYONE),
    lambda conn, word: pages.latest_pages(conn, search=word, **ANYONE), lambda conn, word: pages.pages_mentioning(conn, [word], **ANYONE),
    lambda conn, word: notices.notices_mentioning(conn, [word], **ANYONE), lambda conn, word: directory.faqs_mentioning(conn, [word], **ANYONE),
    lambda conn, word: directory.find_contacts(conn, word, **ANYONE), lambda conn, word: forms.find_forms(conn, word, open_on=None, limit=9),
], ids=["posts", "posts with a word", "pages", "pages with a word", "notices", "FAQs", "contacts", "forms"])
def test_what_the_assistant_looks_up(content, find):
    with pool.connection() as conn:
        rows = [dict(row) for row in find(conn, "zoning_map")]
    assert [row.get("title") or row.get("question") or row.get("name") for row in rows] == ["Hearing on zoning_map"]


def test_contractors_for_staff_and_for_an_application(admin_client, applicant_client):
    for number, name in (("LIC-1", "Acme Fences"), ("LIC-2", "Birch Roofing")):
        make_contractor(admin_client, license_number=number, business_name=name, status="active")
    for client, path in ((admin_client, "/api/permits/contractors"), (applicant_client, "/api/permits/contractors/registered")):
        assert [row["license_number"] for row in ok(client.get(path, params={"q": "roofing lic-2"}))] == ["LIC-2"]
        assert len(ok(client.get(path))) == 2
