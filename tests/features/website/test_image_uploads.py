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

"""Pictures uploaded for the website: what is refused, and what is removed before one is stored."""

import io

import pytest

from tests.support.payments import ok, uid
from tests.support.questions import agree
from tests.support.website import SECRET, picture, png_claiming, read_stored, stored


def _category(admin):
    return ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)["id"]


def _blog_category(admin):
    return f"/api/blog/categories/{_category(admin)}/image", {}


def _blog_post(admin):
    post = ok(agree(admin, "POST", "/api/blog/posts", json={"category_id": _category(admin), "title": "Post", "body": "Text"}), 201)
    return f"/api/blog/posts/{post['id']}/image", {}


def _gallery(admin):
    album = ok(admin.post("/api/gallery/albums", json={"title": f"Album {uid()}"}), 201)
    return f"/api/gallery/albums/{album['id']}/photos", {"alt_text": "A park"}


def _city_code(admin):
    chapter = ok(admin.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Zoning"}), 201)
    section = ok(agree(admin, "POST", "/api/codification/sections", json={
        "chapter_id": chapter["id"], "section_number": uid(), "title": "Setbacks"}), 201)
    return f"/api/codification/sections/{section['id']}/images", {}


def _logo(admin):
    return "/api/branding/logo", {}


def _hero(admin):
    return "/api/branding/hero", {}


@pytest.fixture(params=[_blog_category, _blog_post, _gallery, _city_code, _logo, _hero], ids=lambda p: p.__name__.strip("_"))
def upload(request, admin_client):
    """Sends a picture to one of the places that take them. Returns the answer and what was stored."""
    url, data = request.param(admin_client)

    def send(raw):
        before = stored()
        res = admin_client.post(url, data=data, files={"file": ("photo.bin", raw, "application/octet-stream")})
        return res, [read_stored(k) for k in stored() - before]

    return send


def refused(answer, words=""):
    res, files = answer
    assert res.status_code == 400, res.text
    assert words in res.json()["detail"]
    assert files == []


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP", "GIF"])
def test_private_details_are_removed_from_a_picture(upload, fmt):
    raw = picture(fmt, private=True)
    assert SECRET in raw
    res, files = upload(raw)
    assert res.status_code in (200, 201), res.text
    assert len(files) == 1
    assert SECRET not in files[0]


def test_a_see_through_picture_stays_see_through(upload):
    from PIL import Image

    raw = io.BytesIO()
    Image.new("RGBA", (8, 8), (10, 20, 30, 0)).save(raw, "PNG")
    _, [kept] = upload(raw.getvalue())
    assert Image.open(io.BytesIO(kept)).convert("RGBA").getpixel((0, 0))[3] == 0


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_a_picture_that_cannot_be_cleaned_is_not_stored(upload, monkeypatch, fmt):
    import subprocess

    from app.processes import picture_process

    monkeypatch.setattr(picture_process, "run_limited", lambda *_, **__: subprocess.CompletedProcess([], 1, b"", b"broken data stream"))
    refused(upload(picture(fmt, private=True)), "Invalid or unsupported")


@pytest.mark.parametrize("fmt", ["GIF", "WEBP", "PNG"])
def test_moving_pictures_are_refused(upload, fmt):
    refused(upload(picture(fmt, frames=3)), "Animated")


@pytest.mark.parametrize("fmt", ["PNG", "GIF"])
@pytest.mark.parametrize("size", [(10_001, 1), (1, 10_001), (5_001, 5_000)])
def test_very_large_pictures_are_refused(upload, fmt, size):
    refused(upload(picture(fmt, size)), "dimensions exceed")


def test_size_is_judged_before_the_picture_is_unpacked(upload):
    # Unpacking this one would fail, so the size message shows that nothing tried.
    refused(upload(png_claiming(6_000, 6_000)), "dimensions exceed")
