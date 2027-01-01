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

"""Gallery."""

from __future__ import annotations

import io
import uuid

# Minimal valid 1x1 PNG
_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_gallery_album_photo_lifecycle_and_public_slideshow(admin_client, anon_client):
    # 1. Create an album
    alb_res = admin_client.post(
        "/api/gallery/albums",
        json={"title": "Park Ribbon Cutting", "description": "Community celebration", "is_public": True, "allow_likes": True},
    )
    assert alb_res.status_code == 201, alb_res.text
    alb = alb_res.json()
    aid = alb["id"]

    # 2. Missing alt_text must be rejected for WCAG compliance
    bad_alt = admin_client.post(
        f"/api/gallery/albums/{aid}/photos",
        data={"title": "Missing Alt", "alt_text": ""},
        files={"file": ("park.png", _PNG_1X1, "image/png")},
    )
    assert bad_alt.status_code == 422

    # 3. Non-image (e.g. SVG/HTML) must be rejected
    bad_img = admin_client.post(
        f"/api/gallery/albums/{aid}/photos",
        data={"title": "Bad SVG", "alt_text": "Malicious svg"},
        files={"file": ("bad.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml")},
    )
    assert bad_img.status_code == 400

    # 4. Upload valid photo with alt text, caption, and credit
    up_res = admin_client.post(
        f"/api/gallery/albums/{aid}/photos",
        data={
            "title": "Pavilion Ribbon",
            "alt_text": "Mayor cutting a red ribbon at the new park pavilion",
            "caption": "Opening day at Oakridge Park",
            "credit": "City Communications",
            "set_as_cover": "true",
        },
        files={"file": ("pavilion.png", _PNG_1X1, "image/png")},
    )
    assert up_res.status_code == 201, up_res.text
    photo = up_res.json()
    pid = photo["id"]
    assert photo["alt_text"] == "Mayor cutting a red ribbon at the new park pavilion"

    # 5. Searchable photo picker endpoint works for blog/page authors
    pick_res = admin_client.get("/api/gallery/photos?q=Ribbon")
    assert pick_res.status_code == 200
    assert any(p["id"] == pid for p in pick_res.json())

    # 6. Public album list, album detail, image download, and thumbs-up like
    pub_list = anon_client.get("/api/gallery/public/albums")
    assert pub_list.status_code == 200
    assert any(a["id"] == aid and a["cover_photo_id"] == pid for a in pub_list.json())

    pub_alb = anon_client.get(f"/api/gallery/public/albums/{alb['slug']}")
    assert pub_alb.status_code == 200
    assert len(pub_alb.json()["photos"]) == 1

    img_res = anon_client.get(f"/api/gallery/public/photos/{pid}/image")
    assert img_res.status_code == 200
    assert img_res.headers.get("x-content-type-options") == "nosniff"
    assert img_res.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert img_res.content.endswith(b"IEND\xaeB`\x82")

    like_res = anon_client.post(f"/api/gallery/public/photos/{pid}/like")
    assert like_res.status_code == 200
    assert like_res.json()["likes_count"] == 1

    # 7. Expired stop-display date hides photo from public album
    patch_res = admin_client.patch(f"/api/gallery/photos/{pid}", json={"publish_at": "2019-12-01T12:00", "expires_at": "2020-01-01"})
    assert patch_res.status_code == 200
    pub_after = anon_client.get(f"/api/gallery/public/albums/{aid}")
    assert pub_after.status_code == 200
    assert pub_after.json()["photos"] == []

    # 8. Cleanup
    del_res = admin_client.delete(f"/api/gallery/albums/{aid}")
    assert del_res.status_code == 200


def test_private_gallery_photo_blocked_for_anon(admin_client, anon_client):
    alb = admin_client.post(
        "/api/gallery/albums",
        json={"title": f"Private Album {uuid.uuid4().hex[:6]}", "is_public": False},
    )
    assert alb.status_code == 201, alb.text
    album_id = alb.json()["id"]

    # Minimal 1x1 PNG
    png_1x1 = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d"
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    up = admin_client.post(
        f"/api/gallery/albums/{album_id}/photos",
        files={"file": ("secret.png", png_1x1, "image/png")},
        data={"caption": "Internal", "alt_text": "Internal photo", "is_published": "false"},
    )
    assert up.status_code == 201, up.text
    photo_id = up.json()["id"]

    assert anon_client.get(f"/api/gallery/public/photos/{photo_id}/image").status_code == 404
    assert admin_client.get(f"/api/gallery/public/photos/{photo_id}/image").status_code == 200


def test_gallery_mime_and_private_cache_control(admin_client, anon_client):
    from PIL import Image

    alb = admin_client.post(
        "/api/gallery/albums",
        json={"title": f"Private Album {uuid.uuid4().hex[:6]}", "is_public": False},
    )
    assert alb.status_code == 201, alb.text
    alb_id = alb.json()["id"]
    try:
        png_buf = io.BytesIO()
        Image.new("RGB", (2, 2), color=(10, 20, 30)).save(png_buf, format="PNG")
        up = admin_client.post(
            f"/api/gallery/albums/{alb_id}/photos",
            data={"title": "Draft Photo", "alt_text": "Draft alt text", "is_published": "false"},
            files={"file": ("draft.png", png_buf.getvalue(), "image/png")},
        )
        assert up.status_code == 201, up.text
        photo = up.json()
        assert photo["content_type"] == "image/png"

        assert anon_client.get(f"/api/gallery/public/photos/{photo['id']}/image").status_code == 404
        mgr_img = admin_client.get(f"/api/gallery/public/photos/{photo['id']}/image")
        assert mgr_img.status_code == 200
        assert mgr_img.headers.get("content-type", "").startswith("image/png")
        assert mgr_img.headers.get("cache-control") == "private, no-store"
        assert mgr_img.headers.get("x-content-type-options") == "nosniff"
    finally:
        admin_client.delete(f"/api/gallery/albums/{alb_id}")


def test_a_network_can_like_a_photo_once(api_app, admin_client, monkeypatch):
    from app.limits import rate_limit
    from fastapi.testclient import TestClient

    album = admin_client.post("/api/gallery/albums", json={"title": "Parks", "is_public": True, "allow_likes": True}).json()
    photo = admin_client.post(
        f"/api/gallery/albums/{album['id']}/photos",
        data={"title": "Pavilion", "alt_text": "The park pavilion"}, files={"file": ("a.png", _PNG_1X1, "image/png")},
    ).json()
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "1")
    rate_limit.rate_limiter.reset()

    def like(address):
        visitor = TestClient(api_app, headers={"X-Requested-With": "test"}, client=(address, 50000))
        res = visitor.post(f"/api/gallery/public/photos/{photo['id']}/like")
        assert res.status_code == 200, res.text
        return res.json()["likes_count"]

    assert [like("2001:db8:1:2::1"), like("2001:db8:1:2::2"), like("2001:db8:1:3::1")] == [1, 1, 2]
    rate_limit.rate_limiter.reset()
