# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""API tests for the Photo Gallery module."""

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
    assert bad_alt.status_code == 400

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
    patch_res = admin_client.patch(f"/api/gallery/photos/{pid}", json={"expires_at": "2020-01-01"})
    assert patch_res.status_code == 200
    pub_after = anon_client.get(f"/api/gallery/public/albums/{aid}")
    assert pub_after.status_code == 200
    assert pub_after.json()["photos"] == []

    # 8. Cleanup
    del_res = admin_client.delete(f"/api/gallery/albums/{aid}")
    assert del_res.status_code == 200
