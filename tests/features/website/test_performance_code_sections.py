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

from tests.support.payments import ok, sql, uid


@pytest.mark.parametrize("hidden", [None, "Article", "Part", "Zebrafish"])
def test_the_performance_page_names_only_sections_the_public_can_open(admin_client, anon_client, hidden):
    chapter = ok(admin_client.post("/api/codification/chapters", json={
        "code_prefix": uid(), "title": "Animals", "is_published": True}), 201)["id"]
    parent = None
    for number, title in (("77", "Article"), ("77.1", "Part"), ("77.1.5", "Zebrafish")):
        parent = ok(admin_client.post("/api/codification/sections", json={
            "chapter_id": chapter, "parent_id": parent, "section_number": number, "title": title, "is_published": True}), 201)["id"]
    ok(admin_client.post("/api/complaints", json={"conduct_description": "Too many fish", "ordinance_section": "77.1.5"}))
    if hidden:
        sql("UPDATE code_sections SET is_published = FALSE WHERE title = %s", hidden)
    page = anon_client.get("/api/public/performance")
    assert page.status_code == 200
    assert ("Zebrafish" in page.text) is (hidden is None)
