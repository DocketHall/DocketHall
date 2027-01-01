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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Staff edit photo albums and remove photos and the city logo."""

import pytest

from tests.support.payments import clerk, ok, sql
from tests.support.website import picture, stored


@pytest.fixture()
def album(admin_client):
    return ok(admin_client.post("/api/gallery/albums", json={"title": "Parks", "description": "Green"}), 201)["id"]


def _photo(admin, album):
    res = admin.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"}, files={"file": ("park.png", picture(), "image/png")})
    return ok(res, 201)["id"]


def _public(client, album):
    return next((a for a in client.get("/api/gallery/public/albums").json() if a["id"] == album), None)


def test_an_album_keeps_what_was_not_changed(admin_client, anon_client, album):
    other = ok(admin_client.post("/api/gallery/albums", json={"title": "Lakes"}), 201)["id"]
    _photo(admin_client, other)
    photo = _photo(admin_client, album)
    url = f"/api/gallery/albums/{album}"
    ok(admin_client.patch(url, json={"cover_photo_id": photo}))
    changed = ok(admin_client.patch(url, json={"title": " Trails ", "sort_order": 4}))
    assert (changed["title"], changed["description"], changed["sort_order"], changed["cover_photo_id"]) == ("Trails", "Green", 4, photo)
    assert changed["photo_count"] == 1
    assert ok(admin_client.patch(url, json={"cover_photo_id": None}))["cover_photo_id"] is None
    assert _public(anon_client, album)["title"] == "Trails"
    ok(admin_client.patch(url, json={"is_public": False}))
    assert _public(anon_client, album) is None


def test_residents_open_a_public_album_with_its_own_photos_and_no_private_one(admin_client, anon_client, album):
    other = ok(admin_client.post("/api/gallery/albums", json={"title": "Lakes"}), 201)["id"]
    photos = {each: _photo(admin_client, each) for each in (other, album)}
    for each, photo in photos.items():
        assert [p["id"] for p in ok(anon_client.get(f"/api/gallery/public/albums/{each}"))["photos"]] == [photo]
    ok(admin_client.patch(f"/api/gallery/albums/{album}", json={"is_public": False}))
    assert anon_client.get(f"/api/gallery/public/albums/{album}").status_code == 404


def test_a_cover_must_come_from_the_same_album(admin_client, album):
    other = ok(admin_client.post("/api/gallery/albums", json={"title": "Lakes"}), 201)["id"]
    res = admin_client.patch(f"/api/gallery/albums/{album}", json={"cover_photo_id": _photo(admin_client, other)})
    assert res.status_code == 400


def test_a_deleted_photo_is_gone_with_its_file(admin_client, anon_client, album):
    kept = _photo(admin_client, album)
    before = stored()
    photo = _photo(admin_client, album)
    ok(admin_client.patch(f"/api/gallery/albums/{album}", json={"cover_photo_id": photo}))
    assert ok(admin_client.delete(f"/api/gallery/photos/{photo}")) == {"deleted": True, "id": photo}
    assert stored() == before
    assert anon_client.get(f"/api/gallery/public/photos/{photo}/image").status_code == 404
    assert anon_client.get(f"/api/gallery/public/photos/{kept}/image").status_code == 200
    assert next(a for a in ok(admin_client.get("/api/gallery/albums")) if a["id"] == album)["cover_photo_id"] != photo


def test_the_city_logo_can_be_replaced_and_removed(admin_client, anon_client):
    public = "/api/branding/logo"
    assert anon_client.get(public).status_code == 404
    ok(admin_client.post("/api/branding/logo", files={"file": ("logo.png", picture(), "image/png")}))
    shown = anon_client.get(public)
    assert (shown.status_code, shown.headers["content-type"], shown.content[:4]) == (200, "image/png", b"\x89PNG")
    first = ok(anon_client.get("/api/branding"))["logo_version"]
    replaced = ok(admin_client.post("/api/branding/logo", files={"file": ("logo.png", picture(), "image/png")}))["logo_version"]
    assert "" not in {first, replaced} and first != replaced  # or a browser would go on showing the old one
    assert ok(admin_client.delete("/api/branding/logo"))["logo_version"] == ""
    assert anon_client.get(public).status_code == 404


@pytest.mark.parametrize(("permission", "status"), [("gallery.manage", 201), ("blog.manage", 403), ("pages.manage", 403)])
def test_only_gallery_staff_add_photos_to_an_album(album, permission, status):
    res = clerk(permission).post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"},
                                 files={"file": ("park.png", picture(), "image/png")})
    assert res.status_code == status


def test_a_cover_or_a_deletion_reaches_only_the_album_named(api_client):
    from app.db import pool
    from app.modules.gallery import queries

    other, named = (sql("INSERT INTO photo_albums (slug, title) VALUES (%s, %s) RETURNING id", name, name)[0] for name in ("lakes", "parks"))

    cover, another = (sql("INSERT INTO photo_items (album_id, title, alt_text, object_key) VALUES (%s, %s, %s, %s) RETURNING id", other, *[name] * 3)[0]
                      for name in ("lake", "pier"))

    def covers():
        return [sql("SELECT cover_photo_id FROM photo_albums WHERE id = %s", album)[0] for album in (other, named)]

    with pool.connection() as conn:
        queries.set_cover(conn, named, cover)
    assert covers() == [None, cover]
    sql("UPDATE photo_albums SET cover_photo_id = %s", cover)
    with pool.connection() as conn:
        queries.clear_cover(conn, named, another)  # not its cover
        assert conn.execute("SELECT count(cover_photo_id) FROM photo_albums").fetchone()[0] == 2
        queries.clear_cover(conn, named, cover)
    assert covers() == [cover, None]
    with pool.connection() as conn:
        assert queries.delete_album(conn, named)["title"] == "parks"
    assert sql("SELECT array_agg(id) FROM photo_albums")[0] == [other]
