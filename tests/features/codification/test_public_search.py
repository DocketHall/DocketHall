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
"""The public search finds words in the text of published city code sections."""

import pytest

from tests.support.backup import download_archive, make_chapter, make_section, restore
from tests.support.payments import ok, sql


def _found(client, words):
    results = ok(client.get("/api/public/search", params={"q": words}))["results"]
    return [r["slug"] for r in results if r["module_id"] == "codification"]


def test_a_section_is_found_by_its_number_title_or_words(admin_client, anon_client):
    chapter = make_chapter(admin_client)
    make_section(admin_client, chapter, "9-77", title="Keeping chickens", body="No rooster may crow. See section 10.05.")
    for words in ("9-7", "chick", "rooster", "roost", "roosters", "crow rooster", "10.05", '"no rooster"'):
        assert _found(anon_client, words) == ["9-77"], words
    assert _found(anon_client, "rooster duck") == []
    sql("UPDATE code_sections SET body = 'Ducks only.'")
    assert (_found(anon_client, "rooster"), _found(anon_client, "duck")) == ([], ["9-77"])


@pytest.mark.parametrize("words", ["setbacks accessory", "feet building 12-4", "BUILDINGS feet"])
def test_the_code_page_and_the_staff_list_find_each_word_in_any_order(admin_client, anon_client, words):
    chapter = make_chapter(admin_client)
    make_section(admin_client, chapter, "12-4", title="Accessory building setbacks", body="Five feet.")
    make_section(admin_client, chapter, "12-5", title="Accessory uses", body="Six feet.")
    for client, url in ((anon_client, "/api/codification/public"), (admin_client, "/api/codification/admin")):
        chapters = ok(client.get(url, params={"q": words}))["chapters"]
        assert [s["section_number"] for c in chapters for s in c["sections"]] == ["12-4"]
    assert ok(anon_client.get("/api/codification/public", params={"q": "fence setbacks"}))["chapters"] == []


def test_drafts_and_what_is_under_them_are_not_found(admin_client, anon_client):
    chapter = make_chapter(admin_client)
    draft = make_section(admin_client, chapter, "1", body="rooster", is_published=False)
    make_section(admin_client, chapter, "1.1", body="rooster", parent_id=draft)
    make_section(admin_client, make_chapter(admin_client, is_published=False), "2", body="rooster")
    assert _found(anon_client, "rooster") == []


@pytest.mark.parametrize("words", ["&&", "the", "o'neil", "_ _", "!!", "elm:*", "100%", "\\\\"])
def test_any_text_can_be_searched_for(anon_client, words):
    ok(anon_client.get("/api/public/search", params={"q": words}))


def test_the_text_is_searched_with_an_index(api_app):
    from app.db import pool
    from app.modules.codification.parts import _TEXT_MATCHES

    with pool.connection() as conn, conn.transaction(force_rollback=True):
        # Among few sections, reading them all is as quick as using the index.
        conn.execute("INSERT INTO code_chapters (code_prefix, title) VALUES ('Z', 'Zoning')")
        conn.execute("INSERT INTO code_sections (chapter_id, section_number, title, body) "
                     "SELECT id, n, 'Section', repeat('budget ', 200) FROM code_chapters, generate_series(1, 3000) n WHERE code_prefix = 'Z'")
        conn.execute("ANALYZE code_sections")
        plan = conn.execute(f"EXPLAIN SELECT 1 FROM code_sections WHERE {_TEXT_MATCHES}", {"query": "culvert", "starts": "culvert:*"}).fetchall()
    assert any("code_sections_public_search_idx" in row["QUERY PLAN"] for row in plan), plan


def test_a_text_with_too_many_words_for_the_index_can_be_saved(admin_client, anon_client):
    """An index entry holds a megabyte, and this text has more than that in different words."""
    section = make_section(admin_client, number="1")
    words = "SELECT string_agg(md5(n::text) || md5((n + 1000000)::text), ' ') FROM generate_series(1, 20000) n"
    sql(f"UPDATE code_sections SET body = 'rooster ' || ({words}) WHERE id = %s", section)
    assert _found(anon_client, "rooster") == ["1"]


def test_a_restored_code_can_be_searched(admin_client, anon_client):
    make_section(admin_client, number="1", body="rooster")
    archive = download_archive(admin_client)
    sql("DELETE FROM code_chapters")
    ok(restore(admin_client, archive))
    assert _found(anon_client, "rooster") == ["1"]
