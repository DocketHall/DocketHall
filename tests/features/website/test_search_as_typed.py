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

from tests.support.payments import ok

NOTICE, POST, CONTACT, FAQ, PAGE = "/api/notices", "/api/blog/posts", "/api/directory/contacts", "/api/directory/faqs", "/api/pages"


@pytest.fixture
def content(admin_client):
    category = ok(admin_client.post("/api/blog/categories", json={"name": "News"}), 201)["id"]
    for path, first, second in (
        (NOTICE, "title", "body"), (CONTACT, "name", "department"), (FAQ, "question", "answer"), (PAGE, "title", "body"),
        (POST, "title", "body"),
    ):
        for start, end in (("Hearing on zoning_map", "Save 100% here"), ("Hearing on zoningXmap", "Save 100 here")):
            extra = {"category_id": category, "is_published": True} if path == POST else {"is_public": True}
            ok(admin_client.post(path, json={first: start, second: end, **({} if path == NOTICE else extra)}), 201)
    return admin_client


@pytest.mark.parametrize(("path", "part", "field"), [
    ("/api/notices", "", "title"), ("/api/blog/public", "posts", "title"), ("/api/directory/public", "contacts", "name"),
    ("/api/directory/public", "faqs", "question"), ("/api/pages/public", "pages", "title"),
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
