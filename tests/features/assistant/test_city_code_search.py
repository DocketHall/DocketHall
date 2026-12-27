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

import pytest

from tests.support.payments import ok, uid
from tests.support.questions import agree

ADMIN = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
CODE_STAFF = {"id": 1, "username": "clerk", "role": "non_admin_staff", "permissions": ["codification.manage"]}
OTHER_STAFF = {**CODE_STAFF, "permissions": ["calendar.manage"]}


@pytest.mark.parametrize("query", ["zebrafish", ""])
@pytest.mark.parametrize(("user", "expected"), [
    (ADMIN, {"Zebrafish keeping", "Zebrafish draft"}),
    (CODE_STAFF, {"Zebrafish keeping", "Zebrafish draft"}),
    (OTHER_STAFF, {"Zebrafish keeping"}),
])
def test_only_people_who_manage_the_code_find_drafts(admin_client, user, expected, query):
    from app import ai_assistant

    chapter = ok(admin_client.post("/api/codification/chapters", json={
        "code_prefix": uid(), "title": "Animals", "is_published": True}), 201)["id"]
    for title, published in (("Zebrafish keeping", True), ("Zebrafish draft", False)):
        ok(agree(admin_client, "POST", "/api/codification/sections", json={
            "chapter_id": chapter, "section_number": uid(), "title": title, "body": "Text", "is_published": published}), 201)
    found = ai_assistant.execute_tool("search_city_code", {"query": query}, user)[0]
    assert found["ok"], found
    assert {s["title"] for s in found["sections"] if "Zebrafish" in s["title"]} == expected
