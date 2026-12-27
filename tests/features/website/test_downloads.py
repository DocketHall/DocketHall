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

"""Files and feeds the public site serves: a browser must never run a stored file as a page."""

import pytest

from tests.support.payments import ok, uid
from tests.support.questions import agree
from tests.support.website import overwrite_stored, picture, stored

PAGE = b"<html><script>alert(1)</script></html>"


@pytest.fixture()
def category(admin_client):
    return ok(admin_client.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)["id"]


def _gallery_photo(admin, category):
    album = ok(admin.post("/api/gallery/albums", json={"title": f"Album {uid()}"}), 201)["id"]
    photo = ok(admin.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"},
                          files={"file": ("p.png", picture(), "image/png")}), 201)
    return f"/api/gallery/public/photos/{photo['id']}/image"


def _blog_image(admin, category):
    ok(admin.post(f"/api/blog/categories/{category}/image", files={"file": ("p.png", picture(), "image/png")}))
    return f"/api/blog/public/categories/{category}/image"


@pytest.mark.parametrize("make", [_gallery_photo, _blog_image])
def test_a_stored_file_that_is_no_picture_is_downloaded_not_shown(admin_client, anon_client, category, make):
    before = stored()
    url = make(admin_client, category)
    shown = anon_client.get(url)
    assert shown.headers["content-type"] == "image/png"
    assert shown.headers["content-disposition"].startswith("inline")
    overwrite_stored((stored() - before).pop(), PAGE)
    res = anon_client.get(url)
    assert res.content == PAGE
    assert res.headers["content-type"] == "application/octet-stream"
    assert res.headers["content-disposition"].startswith("attachment")


@pytest.mark.parametrize("url", [
    "/api/blog/rss.xml", "/api/public/performance?download=1", "/api/public/performance.csv", "/api/public/share-card",
    "/api/subscriptions/confirm?token=no-such-token", "/api/subscriptions/unsubscribe?token=no-such-token",
])
def test_browsers_are_told_not_to_guess_the_file_type(anon_client, url):
    assert anon_client.get(url).headers["x-content-type-options"] == "nosniff"


def test_the_blog_disappears_when_its_card_is_hidden(admin_client, anon_client, category, monkeypatch):
    from app import registry

    post = ok(agree(admin_client, "POST", "/api/blog/posts", json={
        "category_id": category, "title": "Parks", "body": "Text", "is_published": True}), 201)["id"]
    ok(admin_client.post(f"/api/blog/posts/{post}/image", files={"file": ("p.png", picture(), "image/png")}))
    ok(admin_client.post(f"/api/blog/categories/{category}/image", files={"file": ("p.png", picture(), "image/png")}))
    pages = ["/api/blog/public", f"/api/blog/public/posts/{post}", f"/api/blog/public/posts/{post}/image",
             f"/api/blog/public/categories/{category}/image", "/api/blog/rss.xml"]
    comment = {"author_name": "Sam", "body": "Good news"}
    assert [anon_client.get(p).status_code for p in pages] == [200] * 5
    assert anon_client.post(f"/api/blog/public/posts/{post}/comments", json=comment).status_code == 201
    monkeypatch.setattr(registry, "get_hidden_home_cards", lambda: {"blog"})
    assert [anon_client.get(p).status_code for p in pages] == [404] * 5
    assert anon_client.post(f"/api/blog/public/posts/{post}/comments", json=comment).status_code == 404
