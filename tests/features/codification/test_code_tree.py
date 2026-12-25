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

"""The tree of chapters and sections: what a search keeps, which PDF a section falls back on, and where it may be moved."""

import pytest

from tests.support.backup import attach_pdf, make_chapter, make_section
from tests.support.payments import ok, sql, uid
from tests.support.platform import another_city
from tests.support.website import stored

URL = "/api/codification"


def tree(client, chapter, q="", side="public"):
    chapters = ok(client.get(f"{URL}/{side}", params={"q": q}))["chapters"]
    return next((c for c in chapters if c["id"] == chapter), None)


def outline(sections):
    return [(s["section_number"], s.get("matched"), outline(s["children"])) for s in sections]


def test_a_search_keeps_the_sections_above_a_match(admin_client, anon_client):
    word = f"heron{uid()}"
    chapter = make_chapter(admin_client, title=f"Birds {word}x")
    article = make_section(admin_client, chapter, "1")
    make_section(admin_client, chapter, "1.1", parent_id=article, body=f"No {word.upper()} may be fed.")
    make_section(admin_client, chapter, "1.2", parent_id=article)
    make_section(admin_client, chapter, "2")
    assert outline(tree(anon_client, chapter)["sections"]) == [("1", None, [("1.1", None, []), ("1.2", None, [])]), ("2", None, [])]
    assert outline(tree(anon_client, chapter, word)["sections"]) == [("1", False, [("1.1", True, [])])]
    # The chapter's own title matches, and none of its sections.
    assert tree(anon_client, chapter, f"{word}x")["sections"] == []
    assert tree(anon_client, chapter, uid()) is None


def test_sections_without_a_pdf_point_to_the_one_above(admin_client, anon_client):
    chapter = make_chapter(admin_client)
    top = make_section(admin_client, chapter, "1")
    middle = make_section(admin_client, chapter, "1.1", parent_id=top)
    make_section(admin_client, chapter, "1.1.1", parent_id=middle)
    attach_pdf(top)
    first = tree(anon_client, chapter)["sections"][0]
    second = first["children"][0]
    third = second["children"][0]
    assert [(s["has_uploaded_pdf"], s["parent_pdf_section_id"], s["descendant_count"]) for s in (first, second, third)] == [
        (True, None, 2), (False, top, 1), (False, top, 0)]


def test_only_staff_see_drafts_and_what_is_under_them(admin_client, anon_client):
    chapter = make_chapter(admin_client)
    draft = make_section(admin_client, chapter, "1", is_published=False)
    make_section(admin_client, chapter, "1.1", parent_id=draft)
    assert tree(anon_client, chapter)["sections"] == []
    assert outline(tree(admin_client, chapter, side="admin")["sections"]) == [("1", None, [("1.1", None, [])])]


def test_a_section_cannot_be_put_under_itself_or_in_another_chapter(admin_client):
    chapter = make_chapter(admin_client)
    top = make_section(admin_client, chapter, "1")
    below = make_section(admin_client, chapter, "1.1", parent_id=top)
    elsewhere = make_section(admin_client)
    for parent, status, reason in (
        (top, 400, "Section cannot be its own parent"),
        (below, 400, "Parent assignment would create a hierarchy cycle"),
        (elsewhere, 400, "Parent section must belong to the same chapter"),
        (999_999_999, 404, "Parent section not found"),
    ):
        res = admin_client.patch(f"{URL}/sections/{top}", json={"parent_id": parent})
        assert (res.status_code, res.json()["detail"]) == (status, reason)
    moved = ok(admin_client.patch(f"{URL}/sections/{below}", json={"parent_id": None, "title": None}))
    assert (moved["parent_id"], moved["title"], moved["changed_fields"]) == (None, "Setbacks", ["parent_id"])


@pytest.mark.parametrize("what", ["chapters", "sections"])
def test_deleting_removes_the_stored_files_of_every_section_inside(admin_client, what):
    chapter = make_chapter(admin_client)
    top = make_section(admin_client, chapter, "1")
    below = make_section(admin_client, chapter, "1.1", parent_id=top)
    keys = [attach_pdf(top), attach_pdf(below)]
    assert set(keys) <= stored()
    ok(admin_client.delete(f"{URL}/{what}/{chapter if what == 'chapters' else top}"))
    assert sql("SELECT count(*) FROM code_sections WHERE id = ANY(%s)", [top, below]) == (0,)
    assert not stored() & set(keys)


def test_a_missing_chapter_or_section_is_not_found(admin_client):
    for path in ("chapters", "sections"):
        for res in (admin_client.patch(f"{URL}/{path}/999999999", json={"title": "New"}), admin_client.delete(f"{URL}/{path}/999999999")):
            assert res.status_code == 404


# ------------------------------------------------------------------ the public copy


@pytest.fixture()
def loads(monkeypatch):
    """The city each time that the whole code is read for the public page."""
    from app.modules.codification import public_copy

    seen, load = [], public_copy.load_tree
    monkeypatch.setattr(public_copy, "load_tree", lambda *a, **k: seen.append(public_copy.get_current_tenant_slug()) or load(*a, **k))
    monkeypatch.setattr(public_copy, "_kept", {})
    return seen


def test_the_public_code_is_read_again_only_after_a_change(admin_client, anon_client, loads):
    chapter = make_chapter(admin_client)
    section = make_section(admin_client, chapter, "1", title="Fences", body="Four feet.")
    make_section(admin_client, chapter, "2")
    first = anon_client.get(f"{URL}/public")
    assert first.headers["content-type"] == "application/json"
    assert tree(anon_client, chapter)["sections"][0]["body"] == "Four feet."
    assert len(loads) == 1
    changes = [
        lambda: admin_client.patch(f"{URL}/sections/{section}", json={"title": "Walls"}),
        lambda: admin_client.patch(f"{URL}/sections/{section}", json={"is_published": False}),
        lambda: admin_client.patch(f"{URL}/chapters/{chapter}", json={"title": "Yards"}),
        lambda: admin_client.delete(f"{URL}/sections/{section}"),
        lambda: admin_client.patch(f"{URL}/chapters/{chapter}", json={"is_published": False}),
    ]
    seen = []
    for number, change in enumerate(changes, 2):
        ok(change())
        found = tree(anon_client, chapter)
        assert len(loads) == number
        seen.append(found and (found["title"], [s["title"] for s in found["sections"]]))
    assert seen == [("Zoning", ["Walls", "Setbacks"]), ("Zoning", ["Setbacks"]), ("Yards", ["Setbacks"]), ("Yards", ["Setbacks"]), None]


def test_each_city_gets_its_own_code(admin_client, anon_client, loads, monkeypatch):
    make_chapter(admin_client, title="Only in the first city")
    with another_city(monkeypatch) as (slug, _):
        for _ in range(2):
            first = anon_client.get(f"{URL}/public", headers={"X-Tenant-Slug": "default"})
            assert "Only in the first city" in first.text
            other = anon_client.get(f"{URL}/public", headers={"X-Tenant-Slug": slug})
            assert other.status_code == 200 and "Only in the first city" not in other.text
    assert sorted(loads) == sorted(["default", slug])


def test_the_oldest_copy_is_dropped_when_there_is_no_room(anon_client, loads, monkeypatch):
    from app.modules.codification import public_copy

    size = len(anon_client.get(f"{URL}/public").content)
    public_copy._kept["elm"] = public_copy._kept["oak"] = ("1", b"x" * 10)
    monkeypatch.setattr(public_copy, "_MOST_KEPT_BYTES", size + 10)
    public_copy._kept["default"] = ("an earlier version", b"")
    anon_client.get(f"{URL}/public")
    assert list(public_copy._kept) == ["oak", "default"]
