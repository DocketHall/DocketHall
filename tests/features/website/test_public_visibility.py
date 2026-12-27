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

"""Hidden, scheduled and expired content stays out of public search, link previews, counts and the assistant."""

import pytest

from tests.support.payments import ok, sql, uid
from tests.support.questions import agree

WORD = "Zebrafish"


def make_notice(admin):
    return f"/notices/{ok(agree(admin, "POST", '/api/notices', json={'title': WORD, 'category': 'bid'}), 201)['id']}"


def make_post(admin):
    category = ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)["id"]
    post = ok(agree(admin, "POST", "/api/blog/posts", json={
        "category_id": category, "title": WORD, "body": "Text", "is_published": True}), 201)
    return f"/blog/{post['slug']}"


def make_page(admin):
    return f"/pages/{ok(agree(admin, "POST", '/api/pages', json={'title': WORD, 'body': 'Text'}), 201)['slug']}"


def make_form(admin):
    return f"/forms/{ok(agree(admin, "POST", '/api/forms', json={'title': WORD, 'fields': [{'label': 'Note'}]}), 201)['id']}"


def make_record(admin):
    ok(agree(admin, "POST", "/api/records", json={"title": WORD, "is_public": True}), 201)


def make_code(admin):
    chapter = ok(admin.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Animals", "is_published": True}), 201)["id"]
    parent = None
    for title in ("Article", "Part", WORD):
        parent = ok(agree(admin, "POST", "/api/codification/sections", json={
            "chapter_id": chapter, "parent_id": parent, "section_number": uid(), "title": title, "body": "Text", "is_published": True}), 201)["id"]


FAR_PAST = "2020-01-01"
HIDDEN = [
    (make_notice, "UPDATE city_notices SET is_published = FALSE"),
    (make_notice, "UPDATE city_notices SET publish_at = now() + interval '1 day'"),
    (make_notice, f"UPDATE city_notices SET expires_at = '{FAR_PAST}'"),
    (make_post, "UPDATE blog_posts SET is_published = FALSE"),
    (make_post, "UPDATE blog_posts SET publish_at = now() + interval '1 day'"),
    (make_post, f"UPDATE blog_posts SET expires_at = '{FAR_PAST}'"),
    (make_post, "UPDATE blog_categories SET is_public = FALSE"),
    (make_page, "UPDATE city_pages SET is_public = FALSE"),
    (make_form, "UPDATE city_forms SET is_public = FALSE"),
    (make_form, f"UPDATE city_forms SET closes_at = '{FAR_PAST}'"),
    (make_record, "UPDATE repository_documents SET is_public = FALSE"),
    (make_record, f"UPDATE repository_documents SET auto_unpublish_on_expire = TRUE, expiration_date = '{FAR_PAST}'"),
    (make_code, "UPDATE code_chapters SET is_published = FALSE"),
    (make_code, f"UPDATE code_sections SET is_published = FALSE WHERE title = '{WORD}'"),
    (make_code, "UPDATE code_sections SET is_published = FALSE WHERE title = 'Part'"),
    (make_code, "UPDATE code_sections SET is_published = FALSE WHERE title = 'Article'"),
]


@pytest.mark.parametrize(("make", "hide"), HIDDEN)
def test_hidden_content_is_not_found_or_previewed(admin_client, anon_client, make, hide):
    link = make(admin_client)

    def seen():
        found = [r["title"] for r in ok(anon_client.get("/api/public/search", params={"q": WORD}))["results"]]
        preview = anon_client.get("/api/public/share-card", params={"path": link}).text if link else WORD * bool(found)
        return any(WORD in t for t in found), WORD in preview

    assert seen() == (True, True)
    sql(hide)
    assert seen() == (False, False)


def test_a_search_result_opens_the_part_it_was_found_in(admin_client, anon_client):
    make_record(admin_client)
    ok(agree(admin_client, "POST", "/api/directory/faqs", json={"question": f"{WORD}?", "answer": "Yes"}), 201)
    ok(admin_client.post("/api/directory/contacts", json={"name": f"{WORD} Keeper"}), 201)
    number = sql("SELECT doc_number FROM repository_documents WHERE title = %s", WORD)[0]
    found = {r["title"]: r["slug"] for r in ok(anon_client.get("/api/public/search", params={"q": WORD}))["results"]}
    assert found == {WORD: number, f"{WORD}?": "faqs", f"{WORD} Keeper": "contacts"}


@pytest.mark.parametrize(("make", "table"), [
    (make_notice, "city_notices"), (make_post, "blog_posts"), (make_page, "city_pages"), (make_form, "city_forms"),
])
def test_a_preview_is_of_the_one_in_the_link(admin_client, anon_client, make, table):
    first = make(admin_client)
    sql(f"UPDATE {table} SET title = 'Okapi' WHERE title = %s", WORD)
    second = make(admin_client)
    for link, title, other in ((first, "Okapi", WORD), (second, WORD, "Okapi")):
        page = anon_client.get("/api/public/share-card", params={"path": link}).text
        assert title in page and other not in page


@pytest.mark.parametrize(("make", "hide", "label"), [
    (make, hide, "Open RFPs / Bids & Jobs" if make is make_notice else "Published Public Records")
    for make, hide in HIDDEN if make in (make_notice, make_record)
])
def test_hidden_content_is_not_counted(admin_client, anon_client, make, hide, label):
    def count():
        return next(m["value"] for m in ok(anon_client.get("/api/public/transparency"))["metrics"] if m["label"] == label)

    before = count()
    make(admin_client)
    assert count() == before + 1
    sql(hide)
    assert count() <= before


@pytest.mark.parametrize("hide", [h for m, h in HIDDEN if m is make_form])
def test_the_assistant_lists_hidden_forms_only_to_form_staff(admin_client, hide):
    from app.ai_assistant import execute_tool

    make_form(admin_client)

    def listed(user):
        out, _ = execute_tool("list_forms", {"query": WORD}, user)
        assert out["ok"], out
        return len(out["forms"])

    resident = {"id": 2, "username": "pat", "role": "applicant", "permissions": []}
    staff = {"id": 3, "username": "clerk", "role": "admin_staff", "permissions": ["forms.manage"]}
    assert (listed(resident), listed(staff)) == (1, 1)
    sql(hide)
    assert (listed(resident), listed(staff)) == (0, 1)
