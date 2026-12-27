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


"""A code section that only links to a PDF sends readers there, if the city trusts that site."""

import pytest

from tests.support.payments import ok, sql, uid
from tests.support.questions import agree


@pytest.mark.parametrize(("link", "followed"), [
    ("https://city.example.com/code.pdf", True), ("https://files.example.com/code.pdf", True),
    ("https://evil.example/code.pdf", False), ("https://files.example.com.evil.example/code.pdf", False),
])
def test_readers_are_sent_only_to_sites_the_city_trusts(admin_client, anon_client, monkeypatch, link, followed):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example.com")
    monkeypatch.setenv("CODIFICATION_ALLOWED_PDF_HOSTS", "files.example.com, other.example.com")
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Zoning", "is_published": True}), 201)["id"]
    section = ok(agree(admin_client, "POST", "/api/codification/sections", json={
        "chapter_id": chapter, "section_number": "1-1", "title": "Setbacks"}), 201)["id"]
    sql("UPDATE code_sections SET source_pdf_url = %s, is_published = TRUE WHERE id = %s", link, section)
    res = anon_client.get(f"/api/codification/sections/{section}/pdf", follow_redirects=False)
    assert (res.status_code, res.headers.get("location")) == ((302, link) if followed else (200, None))
