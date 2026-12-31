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

"""Two people saving the same name at the same moment, and an upload whose save fails."""

import pytest

from tests.support.payments import ok, uid
from tests.support.website import at_the_same_moment, picture, stored

GUIDE = ("INSERT INTO core_help_guides (slug, title) VALUES ('parking', 'Parking')",)


def test_albums_with_the_same_title_get_their_own_addresses(admin_client):
    hold = ("INSERT INTO photo_albums (slug, title) VALUES ('summer-fair', 'Summer Fair')",)
    res = at_the_same_moment(hold, lambda: admin_client.post("/api/gallery/albums", json={"title": "Summer Fair"}))[0]
    slug = ok(res, 201)["slug"]
    assert slug.startswith("summer-fair-")


def test_a_guide_cannot_take_an_address_someone_else_just_took(admin_client):
    body = {"title": "Parking", "slug": "parking", "body": "Text"}
    made = at_the_same_moment(GUIDE, lambda: admin_client.post("/api/docs", json=body))[0]
    assert made.status_code == 409, made.text


def test_a_guide_cannot_move_to_an_address_someone_else_just_took(admin_client):
    guide = ok(admin_client.post("/api/docs", json={"title": "Permits", "slug": f"g-{uid().lower()}", "body": "Text"}), 201)
    body = {"title": "Permits", "slug": "parking", "body": "Text"}
    moved = at_the_same_moment(GUIDE, lambda: admin_client.put(f"/api/docs/{guide['slug']}", json=body))[0]
    assert moved.status_code == 409, moved.text


def test_a_photo_that_cannot_be_saved_leaves_no_file_behind(admin_client, monkeypatch):
    from app.modules.gallery import queries

    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parks"}), 201)["id"]
    before = stored()
    monkeypatch.setattr(queries, "PHOTO_COLS", "1 / 0")
    with pytest.raises(Exception, match="division by zero"):
        admin_client.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"},
                          files={"file": ("p.png", picture(), "image/png")})
    assert stored() == before
