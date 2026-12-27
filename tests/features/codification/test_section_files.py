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

"""Section files."""

from __future__ import annotations

import io

from PIL import Image

from tests.support.questions import agree


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), color=(30, 64, 175)).save(buf, format="PNG")
    return buf.getvalue()


def test_codification_section_image_upload_serve_and_pdf(admin_client, anon_client):
    ch = admin_client.post(
        "/api/codification/chapters",
        json={"code_prefix": "99", "title": "Zoning Diagrams", "is_published": True},
    )
    assert ch.status_code in (200, 201), ch.text
    chap_id = ch.json()["id"]

    sec = admin_client.post(
        "/api/codification/sections",
        json={
            "chapter_id": chap_id,
            "section_number": "99-1",
            "title": "Setback Figure",
            "body": "Initial text",
            "is_published": False,
        },
    )
    assert sec.status_code in (200, 201), sec.text
    sec_id = sec.json()["id"]

    # Reject non-image upload
    bad = admin_client.post(
        f"/api/codification/sections/{sec_id}/images",
        files={"file": ("not_image.txt", b"hello world", "text/plain")},
    )
    assert bad.status_code == 400

    # Upload valid PNG
    png_bytes = _make_png_bytes()
    up = admin_client.post(
        f"/api/codification/sections/{sec_id}/images",
        files={"file": ("setback.png", png_bytes, "image/png")},
    )
    assert up.status_code == 200, up.text
    img_url = up.json()["url"]
    assert img_url.startswith(f"/api/codification/images/{sec_id}/")

    # Unpublished section image is hidden from anonymous users, visible to managers
    assert anon_client.get(img_url).status_code == 404
    mgr_get = admin_client.get(img_url)
    assert mgr_get.status_code == 200
    assert mgr_get.headers["content-type"] == "image/png"

    # Publish section with embedded image markdown and export PDF
    upd = agree(
        admin_client, "PATCH", f"/api/codification/sections/{sec_id}",
        json={
            "body": f"1. SETBACK DIAGRAM:\n\n![Setback Diagram]({img_url})",
            "is_published": True,
        },
    )
    assert upd.status_code == 200, upd.text
    assert anon_client.get(img_url).status_code == 200

    pdf_res = anon_client.get(f"/api/codification/sections/{sec_id}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")
