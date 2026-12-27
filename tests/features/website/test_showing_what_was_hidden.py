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


"""Making a hidden blog category or photo album public asks first, and says how much becomes public."""

import pytest

from tests.support.assistant import sql
from tests.support.mail import collect, to
from tests.support.payments import ok
from tests.support.questions import agree, question
from tests.support.website import subscribe

NOT_EMAILED = "Subscribers are not emailed about what becomes public."


def _category(client, name, public):
    return ok(client.post("/api/blog/categories", json={"name": name, "is_public": public}), 201)["id"]


def _posts(category, *states):
    """Posts of a category: "published", "draft", "scheduled" or "expired"."""
    days = {"scheduled": ("now() + interval '3 days'", "NULL"), "expired": ("now() - interval '9 days'", "current_date - 3")}
    for state in states:
        starts, ends = days.get(state, ("now()", "NULL"))
        sql(
            "INSERT INTO blog_posts (title, slug, body, category_id, is_published, publish_at, expires_at, pending_announcement) "
            f"VALUES (%s, %s || nextval('blog_posts_id_seq'), 'Text', %s, %s, {starts}, {ends}, %s)",
            state, state, category, state != "draft", "subscribers" if state == "scheduled" else "",
        )


@pytest.fixture()
def hidden(admin_client):
    """A hidden category, next to a public one with posts that must not be counted."""
    _posts(_category(admin_client, "News", True), "published", "scheduled")
    return _category(admin_client, "Archive", False)


@pytest.mark.parametrize(("states", "told"), [
    (["published", "published", "draft", "expired"], ["2 posts in it become public.", NOT_EMAILED]),
    (["published", "scheduled"], [
        "1 post in it becomes public.", NOT_EMAILED, "1 scheduled post will come out as planned, with any email that was chosen.",
    ]),
    (["scheduled", "scheduled"], ["2 scheduled posts will come out as planned, with any email that was chosen."]),
])
def test_showing_a_category_says_which_posts_come_out(admin_client, hidden, states, told):
    _posts(hidden, *states)
    url = f"/api/blog/categories/{hidden}"
    asked = question(admin_client.patch(url, json={"is_public": True}))
    assert asked["title"] == "Show the category “Archive”?"
    assert asked["because"] == told
    assert sql("SELECT is_public FROM blog_categories WHERE id = %s", hidden) == [(False,)]
    ok(agree(admin_client, "PATCH", url, json={"is_public": True}))
    assert sql("SELECT is_public FROM blog_categories WHERE id = %s", hidden) == [(True,)]


def test_a_category_with_nothing_to_show_and_other_changes_do_not_ask(admin_client, hidden):
    url = f"/api/blog/categories/{hidden}"
    _posts(hidden, "draft", "expired")
    ok(admin_client.patch(url, json={"is_public": True}))
    _posts(hidden, "published")
    ok(admin_client.patch(url, json={"is_public": True, "name": "Old news"}))
    ok(admin_client.patch(url, json={"is_public": False}))
    ok(admin_client.patch(url, json={"name": "Older news"}))
    assert admin_client.patch("/api/blog/categories/999999", json={"is_public": True}).status_code == 404


def test_posts_that_came_out_with_their_category_are_never_emailed_later(admin_client, monkeypatch, hidden):
    sent, reader = collect(monkeypatch), subscribe("blog")
    _posts(hidden, "published", "draft")
    ok(agree(admin_client, "PATCH", f"/api/blog/categories/{hidden}", json={"is_public": True}))
    posts = dict(sql("SELECT title, id FROM blog_posts WHERE category_id = %s", hidden))
    assert sql("SELECT topic, item_id FROM first_publications") == [("blog", posts["published"])]
    url = f"/api/blog/posts/{posts['published']}"
    ok(admin_client.patch(url, json={"is_published": False}))
    ok(agree(admin_client, "PATCH", url, json={"is_published": True, "notify_subscribers": True}))
    assert to(sent, reader) == []


def test_moving_a_post_out_of_a_hidden_category_asks_and_emails_nobody_unasked(admin_client, monkeypatch, hidden):
    sent, reader = collect(monkeypatch), subscribe("blog")
    public = sql("SELECT id FROM blog_categories WHERE name = 'News'")[0][0]
    also_hidden = _category(admin_client, "Attic", False)
    _posts(hidden, "published", "draft")
    posts = dict(sql("SELECT title, id FROM blog_posts WHERE category_id = %s", hidden))
    url = f"/api/blog/posts/{posts['published']}"
    ok(admin_client.patch(url, json={"category_id": also_hidden}))
    asked = question(admin_client.patch(url, json={"category_id": public}))
    assert "Subscribers are not emailed." in asked["because"]
    assert sql("SELECT category_id FROM blog_posts WHERE id = %s", posts["published"]) == [(also_hidden,)]
    ok(agree(admin_client, "PATCH", url, json={"category_id": public}))
    assert to(sent, reader) == []
    ok(admin_client.patch(f"/api/blog/posts/{posts['draft']}", json={"category_id": public}))
    ok(admin_client.patch(url, json={"title": "New words"}))


def test_moving_a_scheduled_post_out_of_a_hidden_category_asks(admin_client, hidden):
    public = sql("SELECT id FROM blog_categories WHERE name = 'News'")[0][0]
    _posts(hidden, "scheduled")
    post = sql("SELECT id FROM blog_posts WHERE category_id = %s", hidden)[0][0]
    assert question(admin_client.patch(f"/api/blog/posts/{post}", json={"category_id": public}))


def test_showing_an_album_counts_the_photos_that_become_public(admin_client):
    albums = [ok(admin_client.post("/api/gallery/albums", json={"title": t, "is_public": False}), 201)["id"] for t in ("Parade", "Fair")]
    for album, shown, ends in ((0, True, None), (0, True, None), (0, False, None), (0, True, "2020-01-01"), (1, True, None)):
        sql(
            "INSERT INTO photo_items (album_id, title, alt_text, object_key, is_published, expires_at) VALUES (%s, 'x', 'x', 'x', %s, %s)",
            albums[album], shown, ends,
        )
    url = f"/api/gallery/albums/{albums[0]}"
    ok(admin_client.patch(url, json={"title": "Big parade"}))
    asked = question(admin_client.patch(url, json={"is_public": True}))
    assert (asked["title"], asked["because"]) == ("Show the album “Big parade”?", ["2 photos in it become public."])
    assert sql("SELECT is_public FROM photo_albums WHERE id = %s", albums[0]) == [(False,)]
    ok(agree(admin_client, "PATCH", url, json={"is_public": True}))
    ok(admin_client.patch(url, json={"is_public": True}))
    empty = ok(admin_client.post("/api/gallery/albums", json={"title": "Empty", "is_public": False}), 201)["id"]
    ok(admin_client.patch(f"/api/gallery/albums/{empty}", json={"is_public": True}))
