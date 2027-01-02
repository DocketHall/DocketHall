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

"""What cannot be brought back asks first, and says what goes with it."""

import pytest

from tests.support.payments import ok, sql, uid
from tests.support.questions import agree, question
from tests.support.website import picture

FINAL = "This cannot be undone."
PUBLIC = "It is public now, and links to it stop working."


def _insert(table, **values):
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    return sql(f"INSERT INTO {table} ({names}) VALUES ({marks}) RETURNING id", *values.values())[0]


@pytest.mark.parametrize(("path", "body", "title"), [
    ("directory/contacts", {"name": "Pat Clerk"}, "Delete the contact “Pat Clerk”?"),
    ("directory/faqs", {"question": "When?", "answer": "Now"}, "Delete the question “When?”?"),
    ("directory/resources", {"name": "Food bank"}, "Delete the resource “Food bank”?"),
    ("directory/boards", {"board_name": "Parks", "seat_name": "Chair", "member_name": "Lee"}, "Delete Lee from Parks?"),
    ("directory/boards", {"board_name": "Parks", "seat_name": "Chair", "is_vacant": True}, "Delete Chair from Parks?"),
    ("directory/locations", {"name": "Hall"}, "Delete the location “Hall”?"),
    ("fees", {"name": "Copies", "fee": "$0.25"}, "Delete the fee “Copies”?"),
    ("pages/quick-links", {"label": "Pay", "url": "https://example.com/pay"}, "Delete the quick link “Pay”?"),
    ("calendar/events", {"title": "Parade", "event_date": "2099-07-04"}, "Delete “Parade” from the calendar?"),
])
def test_the_question_names_what_is_deleted(admin_client, path, body, title):
    made, other = (ok(agree(admin_client, "POST", f"/api/{path}", json=body), 201) for _ in range(2))
    url = f"/api/{path}/{made['id']}"
    asked = question(admin_client.delete(url))
    assert (asked["title"], asked["because"]) == (title, [FINAL])
    assert ok(agree(admin_client, "DELETE", url)) == {"deleted": True, "id": made["id"]}
    assert admin_client.delete(url).status_code == 404
    assert question(admin_client.delete(f"/api/{path}/{other['id']}"))["title"] == title  # still there


@pytest.mark.parametrize("shown", [True, False])
def test_the_question_says_when_residents_can_read_it(admin_client, shown):
    page = ok(agree(admin_client, "POST", "/api/pages", json={"title": "Trash", "body": "Text", "is_public": shown}), 201)["id"]
    notice = _insert("city_notices", title="Paving", category="news", is_published=shown)
    category = _insert("blog_categories", slug=uid(), name="Parks")
    post = _insert("blog_posts", category_id=category, slug=uid(), title="Spring", is_published=shown)
    for url in (f"/api/pages/{page}", f"/api/notices/{notice}", f"/api/blog/posts/{post}"):
        assert question(admin_client.delete(url))["because"] == ([PUBLIC] if shown else []) + [FINAL], url


def test_deleting_one_leaves_the_others(admin_client):
    category = _insert("blog_categories", slug=uid(), name="Parks")
    for path, table, values in (
        ("pages", "city_pages", lambda: {"slug": uid().lower()}),
        ("notices", "city_notices", lambda: {"category": "news"}),
        ("blog/posts", "blog_posts", lambda: {"category_id": category, "slug": uid()}),
    ):
        first, second = (_insert(table, title="Spring", **values()) for _ in range(2))
        ok(agree(admin_client, "DELETE", f"/api/{path}/{first}"))
        assert sql(f"SELECT array_agg(id) FROM {table} WHERE id IN (%s, %s)", first, second) == ([second],), path


@pytest.mark.parametrize("kind", ["categories", "posts"])
def test_the_question_about_a_picture_names_the_one_that_goes(admin_client, kind):
    ids = [_insert("blog_categories", slug=uid(), name=name) for name in ("Parks", "Roads")]
    if kind == "posts":
        ids = [_insert("blog_posts", category_id=ids[0], slug=uid(), title=title) for title in ("Spring", "Salt")]
    urls = [f"/api/blog/{kind}/{number}/image" for number in ids]
    for n, url in enumerate(urls):  # the first picture of each replaces nothing
        ok(admin_client.post(url, files={"file": (f"{n}.png", picture(), "image/png")}))
    for n, url in enumerate(urls):
        assert question(admin_client.delete(url))["title"] == f"Delete the picture {n}.png?"


def test_whether_a_post_is_public_depends_on_its_own_category(admin_client):
    for shown in (True, False, True):
        category = _insert("blog_categories", slug=uid(), name=uid(), is_public=shown)
        post = _insert("blog_posts", category_id=category, slug=uid(), title="Spring", is_published=True)
        assert question(admin_client.delete(f"/api/blog/posts/{post}"))["because"] == [PUBLIC] * shown + [FINAL]


@pytest.mark.parametrize(("sent", "said"), [(0, []), (1, ["Deleted with it: 1 submission."]), (2, ["Deleted with it: 2 submissions."])])
def test_a_form_says_how_many_answers_go_with_it(admin_client, sent, said):
    form = _insert("city_forms", slug=uid(), title="Pool pass")
    for _ in range(sent):
        sql("INSERT INTO city_form_submissions (form_id) VALUES (%s)", form)
    asked = question(admin_client.delete(f"/api/forms/{form}"))
    assert asked["because"] == [*said, FINAL]
    assert sql("SELECT count(*) FROM city_forms WHERE id = %s", form) == (1,)


def test_a_notice_says_how_many_responses_go_with_it(admin_client):
    notice = _insert("city_notices", title="Clerk", category="job", is_published=False)
    sql("INSERT INTO city_notice_responses (notice_id, applicant_name) VALUES (%s, 'Sam Roe')", notice)
    asked = question(admin_client.delete(f"/api/notices/{notice}"))
    assert asked["because"] == ["Deleted with it: 1 response.", FINAL]


def test_a_blog_category_says_what_goes_with_it(admin_client):
    category = _insert("blog_categories", slug=uid(), name="Parks")
    url = f"/api/blog/categories/{category}"
    assert question(admin_client.delete(url))["because"] == [FINAL]
    first, _ = (_insert("blog_posts", category_id=category, slug=uid(), title="Spring", is_published=False) for _ in range(2))
    _insert("blog_comments", author_name="Kim", body="Hi", post_id=_insert(
        "blog_posts", category_id=_insert("blog_categories", slug=uid(), name="Roads"), slug=uid(), title="Salt"))
    comments = [_insert("blog_comments", post_id=first, author_name=name, body="Hi") for name in ("Pat", "Lee")]
    assert question(admin_client.delete(url))["because"] == ["Deleted with it: 2 posts and 2 comments.", FINAL]
    assert question(admin_client.delete(f"/api/blog/posts/{first}"))["because"] == ["Deleted with it: 2 comments.", FINAL]
    assert question(admin_client.delete(f"/api/blog/comments/{comments[0]}"))["title"] == "Delete the comment by Pat?"
    ok(agree(admin_client, "DELETE", f"/api/blog/comments/{comments[0]}"))
    assert question(admin_client.delete(f"/api/blog/posts/{first}"))["because"] == ["Deleted with it: 1 comment.", FINAL]


def test_a_file_is_replaced_or_removed_only_after_a_question(admin_client):
    category = _insert("blog_categories", slug=uid(), name="Parks")
    post = _insert("blog_posts", category_id=category, slug=uid(), title="Spring", is_published=False)
    notice = _insert("city_notices", title="Paving", category="news", is_published=False)
    for url in (f"/api/blog/categories/{category}/image", f"/api/blog/posts/{post}/image", f"/api/notices/{notice}/attachment"):
        def send(name, by=admin_client.post, url=url):
            return by(url, files={"file": (name, picture(), "image/png")}, data={"alt_text": "A road"})

        ok(send("old.png"))  # there is nothing to lose yet
        assert question(send("new.png"))["title"] == "Replace old.png with new.png?"
        ok(send("new.png", lambda url, **sent: agree(admin_client, "POST", url, **sent)))
        if url.endswith("image"):
            assert question(admin_client.delete(url))["title"] == "Delete the picture new.png?"
            ok(agree(admin_client, "DELETE", url))
            ok(admin_client.delete(url))  # none is left to ask about


def test_dropping_the_file_of_a_notice_asks(admin_client):
    notice = _insert("city_notices", title="Paving", category="news", is_published=False)
    ok(admin_client.post(f"/api/notices/{notice}/attachment", files={"file": ("terms.txt", b"Bids are open.", "text/plain")}))
    change = {"json": {"attachment_url": "https://example.com/terms"}}
    asked = question(admin_client.patch(f"/api/notices/{notice}", **change))
    assert (asked["title"], asked["because"]) == ("Delete the file terms.txt?", [FINAL])
    ok(agree(admin_client, "PATCH", f"/api/notices/{notice}", **change))
