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

"""Changing chapters and sections: numbers stay unique, links are real web addresses, and every change is logged."""

import io

import pytest
from PIL import Image

from tests.support.backup import make_chapter, make_section
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree

URL = "/api/codification"


def picture() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (8, 8)).save(out, format="PNG")
    return out.getvalue()


def test_a_chapter_cannot_take_the_number_of_another(admin_client):
    first, second = f"A{uid()}", f"B{uid()}"
    make_chapter(admin_client, code_prefix=first)
    chapter = make_chapter(admin_client, code_prefix=second)
    res = admin_client.patch(f"{URL}/chapters/{chapter}", json={"code_prefix": first})
    assert (res.status_code, res.json()["detail"]) == (409, "Chapter prefix already exists")
    assert sql("SELECT code_prefix FROM code_chapters WHERE id = %s", chapter) == (second,)


@pytest.mark.parametrize("link", [
    "javascript:alert(1)", "ftp://example.com/a.pdf", "https:///a.pdf", "https://example.com/a b.pdf",
    "https://example.com\\a.pdf", "https://example.com/%5Ca.pdf", "https://example.com/a\x01.pdf",
])
def test_a_link_to_the_original_must_be_a_web_address(admin_client, link):
    chapter = make_chapter(admin_client)
    section = make_section(admin_client, chapter, source_pdf_url="https://example.com/a.pdf")
    new = {"section_number": "2-2", "title": "Fences", "source_pdf_url": link}
    for res in (
        admin_client.post(f"{URL}/sections", json={"chapter_id": chapter, **new}),
        admin_client.patch(f"{URL}/sections/{section}", json={"source_pdf_url": link}),
        admin_client.post(f"{URL}/import-tree", json={"target_chapter_id": chapter, "chapters": [{"sections": [new]}]}),
    ):
        assert res.status_code == 400, res.text
        assert [problem["loc"][-1] for problem in res.json()["detail"]] == ["source_pdf_url"]
    assert sql("SELECT array_agg(source_pdf_url) FROM code_sections WHERE chapter_id = %s", chapter) == (["https://example.com/a.pdf"],)


def test_an_imported_link_has_at_most_2000_characters(admin_client):
    chapter = make_chapter(admin_client)
    link = "https://example.com/".ljust(2000, "a")
    for url, status in ((link + "a", 400), (link, 200)):
        section = {"section_number": "2-2", "title": "Fences", "source_pdf_url": url}
        res = agree(admin_client, "POST", f"{URL}/import-tree", json={"target_chapter_id": chapter, "chapters": [{"sections": [section]}]})
        assert res.status_code == status, res.text
    assert sql("SELECT array_agg(source_pdf_url) FROM code_sections WHERE chapter_id = %s", chapter) == ([link],)


def test_every_change_is_logged(admin_client):
    chapter = make_chapter(admin_client)
    ok(admin_client.patch(f"{URL}/chapters/{chapter}", json={"title": "New zoning"}))
    section = make_section(admin_client, chapter)
    ok(admin_client.patch(f"{URL}/sections/{section}", json={"body": "Ten feet."}))
    ok(admin_client.post(f"{URL}/sections/{section}/images", files={"file": ("map.png", picture(), "image/png")}))
    ok(admin_client.delete(f"{URL}/sections/{section}"))
    ok(admin_client.delete(f"{URL}/chapters/{chapter}"))
    logged = sql("SELECT array_agg(action || ' ' || target_id ORDER BY id) FROM core_audit_log "
                 "WHERE action LIKE 'codification.%%' AND actor_username = 'admin' AND summary <> ''")[0]
    assert logged == [
        f"codification.chapter_created {chapter}", f"codification.chapter_updated {chapter}",
        f"codification.section_created {section}", f"codification.section_updated {section}",
        f"codification.section_image_uploaded {section}", f"codification.section_deleted {section}",
        f"codification.chapter_deleted {chapter}",
    ]


def test_pictures_of_a_hidden_chapter_are_hidden(admin_client, anon_client):
    chapter = make_chapter(admin_client, is_published=False)
    section = make_section(admin_client, chapter)
    image = ok(admin_client.post(f"{URL}/sections/{section}/images", files={"file": ("map.png", picture(), "image/png")}))["url"]
    assert anon_client.get(image).status_code == 404
    ok(agree(admin_client, "PATCH", f"{URL}/chapters/{chapter}", json={"is_published": True}))
    assert anon_client.get(image).status_code == 200


def test_publishing_a_hidden_chapter_again_brings_back_just_what_was_public(admin_client, anon_client):
    """So hiding one asks nothing."""
    chapter = make_chapter(admin_client)
    shown = make_section(admin_client, chapter, "1", title="Fences")
    draft = make_section(admin_client, chapter, "2", title="Sheds", is_published=False)
    saved = "SELECT s::text FROM code_sections s WHERE id IN (%s, %s) ORDER BY id"
    before = sql(saved, shown, draft)

    def read():
        text = anon_client.get(f"{URL}/public").text
        return "Fences" in text, "Sheds" in text

    assert read() == (True, False)
    ok(admin_client.patch(f"{URL}/chapters/{chapter}", json={"is_published": False}))
    assert read() == (False, False)
    ok(agree(admin_client, "PATCH", f"{URL}/chapters/{chapter}", json={"is_published": True}))
    assert read() == (True, False)
    assert sql(saved, shown, draft) == before


def test_sections_nested_in_a_circle_do_not_repeat_endlessly(admin_client):
    from app.modules.codification.tree import descendants_in_reading_order
    from app.db import pool

    chapter = make_chapter(admin_client)
    outer = make_section(admin_client, chapter, "1")
    inner = make_section(admin_client, chapter, "1.1", parent_id=outer)
    sql("UPDATE code_sections SET parent_id = %s WHERE id = %s", inner, outer)
    with pool.connection() as conn:
        found = [row[0] for row in descendants_in_reading_order(conn, outer, True)]
    assert set(found) == {"1", "1.1"}
    assert len(found) < 5


def test_two_chapters_cannot_use_the_same_section_number(admin_client):
    prefix, number = f"A{uid()}", f"{uid()}-a"
    first, second = make_chapter(admin_client, code_prefix=prefix), make_chapter(admin_client)
    make_section(admin_client, first, number)
    new = {"chapter_id": second, "section_number": number.upper(), "title": "Fences"}
    res = admin_client.post(f"{URL}/sections", json=new)
    assert (res.status_code, res.json()["detail"]) == (
        409, f"Section number '{number.upper()}' already exists in chapter {prefix}. Give this section its own number.",
    )
    other = make_section(admin_client, second, uid())
    assert admin_client.patch(f"{URL}/sections/{other}", json={"section_number": number}).status_code == 409
    # An article may repeat a number, but cannot then be turned into a section.
    article = ok(agree(admin_client, "POST", f"{URL}/sections", json={**new, "node_type": "article"}), 201)["id"]
    assert admin_client.patch(f"{URL}/sections/{article}", json={"node_type": "section"}).status_code == 409


def test_sections_that_already_share_a_number_can_still_be_edited_and_renumbered(admin_client):
    number = f"{uid()}-a"
    first, second = make_chapter(admin_client), make_chapter(admin_client)
    make_section(admin_client, first, number)
    twin = make_section(admin_client, second, uid())
    sql("UPDATE code_sections SET section_number = %s WHERE id = %s", number, twin)
    ok(admin_client.patch(f"{URL}/sections/{twin}", json={"title": "Hedges", "section_number": number.upper()}))
    ok(admin_client.patch(f"{URL}/sections/{twin}", json={"section_number": uid()}))


def history(section):
    return sql(
        "SELECT array_agg(change_summary || '|' || (new_body <> '')::text ORDER BY id) FROM code_revisions WHERE section_id = %s",
        section,
    )[0]


def test_the_history_says_when_a_section_was_published_or_unpublished(admin_client):
    chapter = make_chapter(admin_client)
    section = make_section(admin_client, chapter, uid(), body="Text.", is_published=False)
    url = f"{URL}/sections/{section}"
    for change in (
        {"is_published": True}, {"is_published": False}, {"is_published": True, "body": "New."},
        {"is_published": False, "change_summary": "Withdrawn"},
    ):
        ok(agree(admin_client, "PATCH", url, json=change))
    bulk = {"section_ids": [section]}
    for action in ("publish", "publish", "unpublish"):
        ok(agree(admin_client, "POST", f"{URL}/sections/bulk-action", json={**bulk, "action": action}))
    assert history(section)[1:] == [
        "Published|false", "Unpublished|false", "Section updated — Published|true", "Withdrawn — Unpublished|true",
        "Published|false", "Unpublished|false",
    ]
