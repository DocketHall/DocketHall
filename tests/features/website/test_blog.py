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

"""Blog."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, UTC
from unittest.mock import patch

import pytest
from app.modules.communications.blog import helpers as blog_helpers
from app.modules.communications.blog import posts as blog_posts, routes as blog_routes
from app.refusals import NotAllowed, Refusal
from tests.support.payments import ok, uid
from tests.support.questions import agree
from tests.support.rows import row
from tests.support.website import picture


@pytest.mark.parametrize("url", ["/api/blog/public/posts/²", "/api/gallery/public/albums/²"])
def test_a_digit_that_is_no_number_in_an_address_finds_nothing(anon_client, url):
    assert anon_client.get(url).status_code == 404


def _category(client):
    res = client.post("/api/blog/categories", json={"name": "Review News", "is_public": True})
    if res.status_code == 201:
        return res.json()["id"]
    rows = client.get("/api/blog/categories").json()
    return next(c["id"] for c in rows if c["name"] == "Review News")

def _post(client, title, **over):
    body = {"category_id": _category(client), "title": title, "body": "Text", "is_published": True}
    body.update(over)
    res = agree(client, "POST", "/api/blog/posts", json=body)
    assert res.status_code == 201, res.text
    return res.json()

def _in(**delta):
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()

def _make_due(post_id):
    from app.db import pool
    from app.tenancy import tenant_context

    with tenant_context("default", "public"), pool.connection() as conn:
        conn.execute("UPDATE blog_posts SET publish_at = now() - interval '1 minute' WHERE id = %s", (post_id,))

def _run_job():
    from app.modules.communications import blog
    from app.tenancy import tenant_context

    with tenant_context("default", "public"):
        return blog.run_scheduled_publishing()


def test_long_tag_text_is_accepted(admin_client):
    tags = "parks, recreation, summer programs, volunteers, community garden, youth"
    assert len(tags) > 50
    post = _post(admin_client, "Tagged", tags=tags)
    assert len(post["tags"]) == 6
    assert post["notify_on_publish"] is False, "It is out now, so nothing is left to announce"
    res = admin_client.patch(f"/api/blog/posts/{post['id']}", json={"tags": tags + ", seniors"})
    assert res.status_code == 200, res.text
    assert "seniors" in res.json()["tags"]
    assert admin_client.patch(f"/api/blog/posts/{post['id']}", json={"tags": ["x"] * 51}).status_code == 422


def test_status_filter_and_paging(admin_client):
    made = [_post(admin_client, f"Draft {n}", is_published=False)["id"] for n in range(3)]
    first = admin_client.get("/api/blog/posts", params={"status": "draft", "limit": 2}).json()
    rest = admin_client.get("/api/blog/posts", params={"status": "draft", "limit": 500, "offset": 2}).json()
    assert len(first) == 2
    seen = [p["id"] for p in first + rest]
    assert len(seen) == len(set(seen))
    assert set(made) <= set(seen)
    assert {p["computed_status"] for p in first + rest} == {"draft"}


def test_public_tag_filter_reports_more_pages(admin_client, anon_client):
    for n in range(3):
        _post(admin_client, f"Tag page {n}", tags=["pagingtag"])
    page = anon_client.get("/api/blog/public", params={"tag": "pagingtag", "limit": 2}).json()
    assert len(page["posts"]) == 2
    assert page["has_more"] is True
    last = anon_client.get("/api/blog/public", params={"tag": "pagingtag", "limit": 2, "offset": 2}).json()
    assert len(last["posts"]) == 1
    assert last["has_more"] is False


def test_each_category_counts_and_each_post_shows_its_own(admin_client, anon_client):
    names = [f"News {uid()}", f"Parks {uid()}"]
    news, _ = (ok(admin_client.post("/api/blog/categories", json={"name": name}), 201)["id"] for name in names)
    posts = []
    for size in (8, 9):
        post = ok(agree(admin_client, "POST", "/api/blog/posts", json={
            "category_id": news, "title": f"Post {uid()}", "body": "Text", "is_published": True}), 201)["id"]
        ok(admin_client.post(f"/api/blog/posts/{post}/image", files={"file": ("p.png", picture(size=(size, size)), "image/png")}))
        posts.append(post)
    counted = {c["name"]: c["post_count"] for c in ok(anon_client.get("/api/blog/public"))["categories"]}
    assert [counted[name] for name in names] == [2, 0]
    assert len({anon_client.get(f"/api/blog/public/posts/{post}/image").content for post in posts}) == 2


@pytest.mark.parametrize("cleared", [None, ""])
def test_dates_are_cleared_only_when_sent(admin_client, cleared):
    post = _post(admin_client, "Dated", publish_at=_in(days=30), expires_at="2099-01-01")
    kept = admin_client.patch(f"/api/blog/posts/{post['id']}", json={"title": "Dated 2"}).json()
    assert kept["publish_at"] == post["publish_at"]
    assert kept["expires_at"] == "2099-01-01"
    out = agree(admin_client, "PATCH", f"/api/blog/posts/{post['id']}", json={"publish_at": cleared, "expires_at": cleared}).json()
    assert out["expires_at"] is None
    assert out["computed_status"] == "published"


def test_scheduled_post_is_announced_once_when_it_goes_live(admin_client):
    with patch("app.subscriptions.announcements.notify_topic_subscribers") as subs, patch("app.modules.communications.blog.publishing.send_notification_email") as staff:
        post = _post(admin_client, "Later", publish_at=_in(days=1), notify_subscribers=True)
        assert post["notify_on_publish"] is True
        _run_job()
        subs.assert_not_called()
        _make_due(post["id"])
        assert _run_job() == 1
        assert _run_job() == 0
        assert subs.call_count == 1
        assert staff.call_count == 1


def test_unscheduled_post_is_not_announced_by_the_job(admin_client):
    with patch("app.subscriptions.announcements.notify_topic_subscribers") as subs, patch("app.modules.communications.blog.publishing.send_notification_email"):
        post = _post(admin_client, "Withdrawn", publish_at=_in(days=1), notify_subscribers=True)
        res = admin_client.patch(f"/api/blog/posts/{post['id']}", json={"is_published": False})
        assert res.status_code == 200, res.text
        _make_due(post["id"])
        assert _run_job() == 0
        subs.assert_not_called()


def test_publishing_a_scheduled_post_early_announces_it_once(admin_client):
    with patch("app.subscriptions.announcements.notify_topic_subscribers") as subs, patch("app.modules.communications.blog.publishing.send_notification_email"):
        post = _post(admin_client, "Early", publish_at=_in(days=1), notify_subscribers=True)
        out = agree(admin_client, "PATCH", f"/api/blog/posts/{post['id']}", json={"publish_at": _in(minutes=-1)}).json()
        assert out["computed_status"] == "published"
        assert subs.call_count == 1
        assert _run_job() == 0
        assert subs.call_count == 1


def test_post_stays_up_through_its_last_day_in_the_city(admin_client, anon_client):
    """A stop date is a city calendar day, whatever the server's own date is."""
    import datetime as dt
    import uuid

    from app.db import pool

    cat = admin_client.post("/api/blog/categories", json={"name": f"City day {uuid.uuid4().hex[:6]}"}).json()
    with pool.connection() as conn:
        conn.execute("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        conn.execute("UPDATE site_settings SET city_timezone = 'Pacific/Pago_Pago' WHERE id = 1")
        today = conn.execute("SELECT (now() AT TIME ZONE 'Pacific/Pago_Pago')::date").fetchone()[0]
    try:
        for last_day, status in ((today, 200), (today - dt.timedelta(days=1), 404)):
            res = agree(admin_client, "POST", "/api/blog/posts", json={
                "category_id": cat["id"], "title": f"Post {uuid.uuid4().hex[:6]}", "body": "Text",
                "is_published": True, "publish_at": "2020-01-01T00:00:00Z", "expires_at": last_day.isoformat(),
            })
            assert res.status_code == 201, res.text
            post = res.json()
            assert post["computed_status"] == ("published" if status == 200 else "expired")
            assert anon_client.get(f"/api/blog/public/posts/{post['id']}").status_code == status
            listed = [p["id"] for p in anon_client.get("/api/blog/public").json()["posts"]]
            assert (post["id"] in listed) is (status == 200)
    finally:
        with pool.connection() as conn:
            conn.execute("UPDATE site_settings SET city_timezone = '' WHERE id = 1")


class BlogTests(unittest.TestCase):
    def test_row_to_post_public_omits_created_by_and_pending_comment_count(self):
        now = datetime.now(UTC)
        post_row = row(
            id=1, category_id=2, slug="post-slug", title="Title", lead_in="Lead", body="Body", tags=["news"],
            author_name="City Comms", image_key=False, image_filename="", is_featured=False, is_published=True,
            publish_at=now, expires_at=None, include_in_rss=True, comment_policy_override="",
            created_by="staff_user_1", created_at=now, updated_at=now, category_slug="general",
            category_name="General", comment_policy="moderated", rss_policy="always", allow_subscriptions=True,
            is_public=True, approved_count=3, pending_count=7, pending_announcement="", city_today=None,
            image_alt="", image_decorative=False,
        )
        staff_post = blog_helpers.row_to_post(post_row)
        self.assertEqual(staff_post["created_by"], "staff_user_1")
        self.assertEqual(staff_post["pending_comment_count"], 7)

        pub_post = blog_helpers.row_to_post(post_row, public=True)
        self.assertNotIn("created_by", pub_post)
        self.assertNotIn("pending_comment_count", pub_post)
        self.assertEqual(pub_post["approved_comment_count"], 3)

    def test_blog_write_endpoints_enforce_demo_mode(self):
        user = {"username": "demo"}
        demo = NotAllowed("demo")
        with (
            patch.object(blog_routes, "require_not_demo_mode", side_effect=demo),
            patch.object(blog_posts, "require_not_demo_mode", side_effect=demo),
        ):
            with self.assertRaises(Refusal) as c1:
                blog_routes.create_category(blog_routes.CategoryIn(name="News"), user)
            self.assertEqual(c1.exception.status_code, 403)
            with self.assertRaises(Refusal) as c2:
                blog_routes.update_category(1, blog_routes.CategoryPatch(name="News"), user)
            self.assertEqual(c2.exception.status_code, 403)
            with self.assertRaises(Refusal) as c3:
                blog_routes.create_post(blog_routes.PostIn(category_id=1, title="Hello"), user)
            self.assertEqual(c3.exception.status_code, 403)
            with self.assertRaises(Refusal) as c4:
                blog_routes.update_post(1, blog_routes.PostPatch(title="Hello"), user)
            self.assertEqual(c4.exception.status_code, 403)
            with self.assertRaises(Refusal) as c5:
                blog_routes.moderate_comment(1, blog_routes.CommentModerateIn(status="approved"), user)
            self.assertEqual(c5.exception.status_code, 403)
