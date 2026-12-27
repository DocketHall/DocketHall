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


"""Staff sign-in names stay off the blog, and the picture picker leaves out what is not published."""

import pytest
from tests.support.payments import clerk, ok, sql
from tests.support.questions import agree


@pytest.fixture()
def post(anon_client):
    """Publish a post as a member of staff, and return their sign-in name and the bylines residents see."""
    writer = clerk("blog.manage")
    category = ok(writer.post("/api/blog/categories", json={"name": "News"}), 201)["id"]

    def publish(byline):
        res = agree(writer, "POST", "/api/blog/posts", json={
            "title": "Hello", "body": "Text", "is_published": True, "category_id": category, "author_name": byline})
        assert res.status_code < 300, res.text
        return ok(writer.get("/api/me"))["username"]

    def bylines():
        feed = anon_client.get("/api/blog/rss.xml").text
        return [p["author_name"] for p in ok(anon_client.get("/api/blog/public"))["posts"]], feed

    return publish, bylines


def test_a_post_without_a_byline_is_from_city_staff(post):
    publish, bylines = post
    username = publish("")
    names, feed = bylines()
    assert names == ["City Staff"] and username not in feed


def test_a_sign_in_name_saved_on_an_older_post_is_not_shown(post):
    publish, bylines = post
    username = publish("Parks Department")
    assert bylines()[0] == ["Parks Department"]
    sql("UPDATE blog_posts SET author_name = %s", username)
    names, feed = bylines()
    assert names == ["City Staff"] and username not in feed


def test_the_picture_picker_offers_only_published_pictures(admin_client):
    shown = ok(admin_client.post("/api/gallery/albums", json={"title": "Parks", "is_public": True}), 201)["id"]
    hidden = ok(admin_client.post("/api/gallery/albums", json={"title": "Private", "is_public": False}), 201)["id"]
    for album, title, published in ((shown, "Lake", True), (shown, "Draft", False), (hidden, "Inside", True)):
        sql("INSERT INTO photo_items (album_id, title, alt_text, filename, object_key, content_type, size_bytes, is_published, uploaded_by) "
            "VALUES (%s, %s, '', 'x.jpg', %s, 'image/jpeg', 1, %s, 'admin')", album, title, title, published)

    def titles(client):
        found = ok(client.get("/api/gallery/photos"))
        return sorted(p["title"] for p in (found["items"] if isinstance(found, dict) else found))

    assert titles(clerk("blog.manage")) == ["Lake"]
    assert titles(clerk("gallery.manage")) == ["Draft", "Inside", "Lake"]


def test_a_blog_has_one_category_of_each_name(admin_client):
    url = "/api/blog/categories"
    first, other = (ok(admin_client.post(url, json={"name": name}), 201)["id"] for name in ("Road Work", "Parks"))
    for refused in (admin_client.post(url, json={"name": " road work "}), admin_client.patch(f"{url}/{other}", json={"name": "ROAD WORK"})):
        assert (refused.status_code, refused.json()["detail"]) == (409, "A category with that name already exists.")
    assert ok(admin_client.patch(f"{url}/{first}", json={"name": "Road work"}))["name"] == "Road work"
