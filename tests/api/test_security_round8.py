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

"""Regression tests for Round 8 security hardening."""

import io
import uuid


def test_public_311_strips_staff_fields(admin_client, anon_client):
    wo_res = anon_client.post(
        "/api/complaints/work-orders/public",
        json={
            "category": "Pothole / Street",
            "location": "100 Main St",
            "description": "Large pothole near intersection",
            "priority": "emergency",
            "assigned_crew": "Water Crew",
            "estimated_cost": "$9999",
            "asset_id": "HYD-99",
            "asset_record_id": 1,
            "source_complaint_id": 1,
        },
    )
    assert wo_res.status_code == 201, wo_res.text
    wo = wo_res.json()
    try:
        assert wo["priority"] == "normal"
        assert wo["assigned_crew"] == ""
        assert wo["estimated_cost"] == ""
        assert wo["asset_id"] == ""
        assert wo["asset_record_id"] is None
        assert wo["source_complaint_id"] is None
    finally:
        admin_client.delete(f"/api/complaints/work-orders/{wo['id']}")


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


def test_global_nosniff_and_demo_mode_guards(admin_client, anon_client, monkeypatch):
    health = anon_client.get("/api/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"

    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.post("/api/backup/run-retention").status_code == 403
    assert admin_client.post("/api/backup/seed-demo").status_code == 403


def test_codification_url_discovery_uses_shared_opener(monkeypatch):
    from app import external_search
    from app.codification import url_discovery

    called = {}

    class FakeResp:
        def __init__(self, url: str, payload: bytes):
            self._url = url
            self._buf = io.BytesIO(payload)

        def geturl(self):
            return self._url

        def read(self, n: int = -1):
            return self._buf.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    def fake_urlopen(req, *, timeout=10, max_redirects=3, **_kw):
        url = getattr(req, "full_url", str(req))
        called["url"] = url
        called["max_redirects"] = max_redirects
        return FakeResp(url, b"ok")

    target = "https://city.dockethall.test/code.pdf"
    monkeypatch.setattr(external_search, "ssrf_safe_urlopen", fake_urlopen)
    monkeypatch.setattr(
        external_search,
        "_validate_and_resolve_public_url",
        lambda raw, *, resolve_dns=True: (raw, "93.184.216.34") if raw.startswith("https://") else (_ for _ in ()).throw(ValueError("bad")),
    )
    final_url, raw = url_discovery._open_public_url(target, max_bytes=1024, timeout=5)
    assert final_url == target
    assert raw == b"ok"
    assert called["url"] == target
    assert called["max_redirects"] == 3
    assert url_discovery._is_safe_public_http_url("ftp://city.dockethall.test/code.pdf") is False


def test_unconfigured_base_url_ignores_request_origin(admin_client, anon_client, monkeypatch):
    monkeypatch.delenv("APP_BASE_URL", raising=False)
    monkeypatch.delenv("CODIFICATION_ALLOWED_PDF_HOSTS", raising=False)

    ch = admin_client.post(
        "/api/codification/chapters",
        json={"code_prefix": f"SEC-{uuid.uuid4().hex[:6]}", "title": "Base URL Test", "is_published": True},
    )
    assert ch.status_code == 201, ch.text
    ch_id = ch.json()["id"]
    try:
        ext_host = "ext.dockethall.test"
        sec = admin_client.post(
            "/api/codification/sections",
            json={
                "chapter_id": ch_id,
                "section_number": "1.1",
                "title": "External Source",
                "body": "",
                "source_pdf_url": f"https://{ext_host}/code.pdf",
                "is_published": True,
            },
        )
        assert sec.status_code == 201, sec.text
        sec_id = sec.json()["id"]
        pdf_res = anon_client.get(
            f"/api/codification/sections/{sec_id}/pdf",
            headers={"Origin": f"https://{ext_host}"},
            follow_redirects=False,
        )
        assert pdf_res.status_code == 200
        assert pdf_res.headers.get("content-type", "").startswith("application/pdf")
    finally:
        admin_client.delete(f"/api/codification/chapters/{ch_id}")

    spoof_host = "spoof.dockethall.test"
    card_res = anon_client.get("/api/public/share-card?path=/", headers={"Origin": f"https://{spoof_host}"})
    assert card_res.status_code == 200
    assert spoof_host not in card_res.text

    rss_res = anon_client.get("/api/blog/rss.xml", headers={"Origin": f"https://{spoof_host}"})
    assert rss_res.status_code == 200
    assert spoof_host not in rss_res.text


def test_stripe_request_redacts_internal_exception(monkeypatch):
    import urllib.request
    import pytest
    from fastapi import HTTPException
    from app.payments import schema as pay_schema

    def boom(*_args, **_kwargs):
        raise RuntimeError("internal-socket-detail-secret")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(HTTPException) as exc_info:
        pay_schema._stripe_request("GET", "/v1/balance", "sk_test_dummy")
    assert exc_info.value.status_code == 502
    assert "internal-socket-detail-secret" not in str(exc_info.value.detail)

