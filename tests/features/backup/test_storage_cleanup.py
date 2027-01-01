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

"""Storage cleanup."""

from __future__ import annotations

import io
import os
import time

from app.storage import document_bucket, document_storage
from PIL import Image
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (24, 24), color=(15, 118, 110)).save(buf, format="PNG")
    return buf.getvalue()


def test_admin_storage_list_delete_and_purge(admin_client, applicant_client, anon_client, test_storage_dir):
    # Non-admin users without settings.manage should be denied
    assert anon_client.get("/api/backup/storage").status_code == 401
    assert applicant_client.get("/api/backup/storage").status_code == 403

    # Upload an inline codification image and reference it in section body
    ch = admin_client.post(
        "/api/codification/chapters",
        json={"code_prefix": "88", "title": "Storage Audit Chapter", "is_published": True},
    )
    assert ch.status_code in (200, 201), ch.text
    chap_id = ch.json()["id"]

    sec = agree(
        admin_client, "POST", "/api/codification/sections",
        json={
            "chapter_id": chap_id,
            "section_number": "88-1",
            "title": "Inline Image Section",
            "body": "Text",
            "is_published": True,
        },
    )
    assert sec.status_code in (200, 201), sec.text
    sec_id = sec.json()["id"]

    up = admin_client.post(
        f"/api/codification/sections/{sec_id}/images",
        files={"file": ("diagram.png", _make_png_bytes(), "image/png")},
    )
    assert up.status_code == 200, up.text
    img_url = up.json()["url"]
    img_fname = up.json()["filename"]
    img_key = f"codification/images/{sec_id}/{img_fname}"

    upd = admin_client.patch(
        f"/api/codification/sections/{sec_id}",
        json={"body": f"![Diagram]({img_url})"},
    )
    assert upd.status_code == 200, upd.text

    # Seed an unreferenced orphan object directly in storage
    orphan_key = "agendas/9999/orphan_test_file.txt"
    document_storage().put_object(document_bucket(), orphan_key, io.BytesIO(b"orphan"), length=6, content_type="text/plain")
    # On another date the clock of the files stays as it is, so say that this one was made now.
    path, = test_storage_dir.rglob("orphan_test_file.txt")
    os.utime(path, (time.time(),) * 2)

    # With grace_hours=24, newly created orphan shows as "recent"
    res_recent = admin_client.get("/api/backup/storage?grace_hours=24")
    assert res_recent.status_code == 200, res_recent.text
    by_key = {it["key"]: it for it in res_recent.json()["items"]}
    assert by_key[img_key]["status"] == "referenced"
    assert any("88-1" in r for r in by_key[img_key]["references"])
    assert by_key[orphan_key]["status"] == "recent"

    # With grace_hours=0, orphan shows as "orphaned"
    res_orphan = admin_client.get("/api/backup/storage?grace_hours=0&status=orphaned")
    assert res_orphan.status_code == 200, res_orphan.text
    orphan_keys = [it["key"] for it in res_orphan.json()["items"]]
    assert orphan_key in orphan_keys
    assert img_key not in orphan_keys

    # Deleting a file that is in use needs a reason, which is logged
    asked = admin_client.delete(f"/api/backup/storage/object?key={img_key}")
    assert asked.status_code == 409 and asked.json()["question"]["reason"]

    # No grace period is refused, to protect uploads that are not saved yet
    purge_zero = admin_client.post("/api/backup/storage/purge-orphans", json={"grace_hours": 0})
    assert purge_zero.status_code == 422, purge_zero.text

    # Explicit delete removes the orphan
    del_orphan = agree(admin_client, "DELETE", f"/api/backup/storage/object?key={orphan_key}")
    assert del_orphan.status_code == 200, del_orphan.text

    after = admin_client.get("/api/backup/storage?grace_hours=0")
    assert orphan_key not in {it["key"] for it in after.json()["items"]}

    # Deleting the codification section cleans up its inline image too
    del_sec = admin_client.delete(f"/api/codification/sections/{sec_id}")
    assert del_sec.status_code == 200, del_sec.text
    after_sec = admin_client.get("/api/backup/storage?grace_hours=0")
    assert img_key not in {it["key"] for it in after_sec.json()["items"]}

    admin_client.delete(f"/api/codification/chapters/{chap_id}")


def test_contractor_delete_cleans_documents(admin_client):
    lic = admin_client.post(
        "/api/permits/contractors",
        json={
            "license_number": "LIC-CLEAN-01",
            "business_name": "Cleanup Electric LLC",
            "trade_type": "Electrical",
            "status": "Active",
        },
    )
    assert lic.status_code in (200, 201), lic.text
    cid = lic.json()["id"]

    up = admin_client.post(
        f"/api/permits/contractors/{cid}/documents",
        data={"doc_category": "coi"},
        files={"file": ("coi.pdf", small_pdf("test"), "application/pdf")},
    )
    assert up.status_code in (200, 201), up.text

    before = admin_client.get("/api/backup/storage?grace_hours=0")
    assert before.status_code == 200
    contractor_keys = [
        it["key"] for it in before.json()["items"] if f"contractors/{cid}/" in it["key"]
    ]
    assert len(contractor_keys) == 1

    del_res = agree(admin_client, "DELETE", f"/api/permits/contractors/{cid}")
    assert del_res.status_code == 200, del_res.text

    after = admin_client.get("/api/backup/storage?grace_hours=0")
    remaining = [it["key"] for it in after.json()["items"] if f"contractors/{cid}/" in it["key"]]
    assert remaining == []
