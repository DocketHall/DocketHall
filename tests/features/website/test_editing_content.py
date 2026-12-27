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

"""Staff change a blog, a notice, a city page or a quick link one field at a time, and clear what can be cleared."""

import pytest

from tests.support.payments import ok, uid
from tests.support.questions import agree
from tests.support.website import picture

CATEGORY = {"name": "Parks", "description": "Trails", "header_text": "Hello", "comment_policy": "open", "allow_subscriptions": True,
            "rss_policy": "include", "show_on_home": True, "sort_order": 3, "is_public": True}
POST = {"title": "Spring", "lead_in": "Soon", "body": "Text", "tags": ["trees"], "author_name": "Pat", "is_featured": True,
        "is_published": True, "include_in_rss": True, "comment_policy_override": "open", "image_alt": "A tree"}
NOTICE = {"title": "Paving", "category": "bid", "summary": "Soon", "body": "Text", "department": "Streets", "contact_info": "Pat",
          "attachment_url": "https://example.com/a", "attachment_alt": "A road", "is_pinned": True, "is_published": True,
          "expires_at": "2098-01-01", "deadline_at": "2097-01-01"}
PAGE = {"title": "Trash", "summary": "Weekly", "body": "Text", "category": "Services", "sort_order": 3, "is_public": True}
LINK = {"label": "Pay", "description": "Bills", "url": "https://example.com/pay", "sort_order": 3, "is_public": True}
CHOICES = {"comment_policy": "disabled", "rss_policy": "exclude", "comment_policy_override": "disabled", "category": "job",
           "tags": ["grass"], "expires_at": "2096-01-01", "deadline_at": "2095-01-01"}


def _blog_category(admin, **fields):
    return ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}", **fields}), 201)["id"]


def _other(field, value):
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    return CHOICES.get(field) or (f"{value}/new" if value.startswith("https") else f"New {value}")


@pytest.mark.parametrize(("path", "body"), [
    ("blog/categories", CATEGORY), ("blog/posts", POST), ("notices", NOTICE), ("pages", PAGE), ("pages/quick-links", LINK),
])
def test_each_field_can_be_changed_without_touching_the_others(admin_client, path, body):
    more = {"category_id": _blog_category(admin_client)} if path == "blog/posts" else {}
    made = ok(agree(admin_client, "POST", f"/api/{path}", json={**body, **more}), 201)
    url, now = f"/api/{path}/{made['id']}", {field: made[field] for field in body}
    assert now == body
    for field in body:
        now[field] = _other(field, body[field])
        changed = ok(admin_client.patch(url, json={field: now[field]}))
        assert {name: changed[name] for name in body} == now, field
    assert admin_client.patch(f"/api/{path}/999999", json={}).status_code == 404
    assert ok(agree(admin_client, "DELETE", url)) == {"deleted": True, "id": made["id"]}
    assert admin_client.delete(url).status_code == 404


def test_notice_dates_are_cleared_by_blank_text_only(admin_client):
    url = f"/api/notices/{ok(agree(admin_client, "POST", '/api/notices', json=NOTICE), 201)['id']}"
    for field in ("expires_at", "deadline_at"):
        assert ok(admin_client.patch(url, json={field: None}))[field] == NOTICE[field]
        assert ok(admin_client.patch(url, json={field: " "}))[field] is None


@pytest.mark.parametrize("blank", ["", "  "])
def test_a_notice_keeps_its_title_when_a_blank_one_is_sent(admin_client, blank):
    url = f"/api/notices/{ok(agree(admin_client, "POST", '/api/notices', json=NOTICE), 201)['id']}"
    refused = admin_client.patch(url, json={"title": blank, "summary": "Later"})
    assert (refused.status_code, refused.json()["detail"][0]["loc"]) == (422, ["body", "title"])
    kept = ok(admin_client.get(url))
    assert (kept["title"], kept["summary"]) == (NOTICE["title"], NOTICE["summary"])


def test_a_blog_category_can_decide_what_is_in_the_feed(admin_client):
    ask, include, exclude = [_blog_category(admin_client, rss_policy=p) for p in ("always_ask", "include", "exclude")]

    def add(category, wanted):
        return ok(agree(admin_client, "POST", "/api/blog/posts", json={"category_id": category, "title": "Post", "include_in_rss": wanted}), 201)

    assert [add(c, w)["include_in_rss"] for c in (ask, include, exclude) for w in (True, False)] == [True, False, True, True, False, False]
    url = f"/api/blog/posts/{add(ask, False)['id']}"
    for change, listed in [({"include_in_rss": True}, True), ({"category_id": exclude}, False), ({"category_id": ask}, False),
                           ({"category_id": include}, True), ({"category_id": ask}, True)]:
        assert ok(admin_client.patch(url, json=change))["include_in_rss"] is listed, change
    assert admin_client.patch(url, json={"category_id": 999999}).status_code == 404
    assert admin_client.post("/api/blog/posts", json={"category_id": 999999, "title": "Post"}).status_code == 404


def test_comments_are_listed_and_counted_for_staff(admin_client, anon_client):
    category = _blog_category(admin_client)
    post = ok(agree(admin_client, "POST", "/api/blog/posts", json={"category_id": category, "title": "Post", "is_published": True}), 201)
    for body in ("First", "Second"):
        ok(anon_client.post(f"/api/blog/public/posts/{post['id']}/comments", json={"author_name": "Sam", "body": body}), 201)
    waiting = ok(admin_client.get("/api/blog/comments"))["items"]
    assert [(c["body"], c["post_slug"]) for c in waiting] == [("Second", post["slug"]), ("First", post["slug"])]
    changed = ok(admin_client.patch(f"/api/blog/comments/{waiting[0]['id']}", json={"status": "approved"}))
    assert (changed["status"], changed["moderated_by"]) == ("approved", "admin")
    now = ok(admin_client.get("/api/blog/comments", params={"status": "", "post_id": post["id"], "limit": 1}))
    assert (now["counts"], len(now["items"])) == ({"pending": 1, "approved": 1, "rejected": 0}, 1)
    assert ok(admin_client.get("/api/blog/comments", params={"post_id": 999999}))["items"] == []


def test_a_picture_description_goes_with_its_picture(admin_client):
    post = {**POST, "category_id": _blog_category(admin_client)}
    url = f"/api/blog/posts/{ok(agree(admin_client, "POST", '/api/blog/posts', json=post), 201)['id']}/image"

    def upload(**data):
        saved = ok(agree(admin_client, "POST", url, files={"file": ("p.png", picture(), "image/png")}, data=data))
        return saved["image_alt"], saved["image_decorative"]

    assert upload() == ("A tree", False)  # what was typed before the first picture is about that picture
    assert upload() == ("", False)
    assert upload(image_alt=" A hill ") == ("A hill", False)
    assert upload(image_decorative="true") == ("", True)
    removed = ok(agree(admin_client, "DELETE", url))
    assert (removed["has_image"], removed["image_decorative"]) == (False, False)
