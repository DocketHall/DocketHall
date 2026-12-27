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

"""Backup archives, stored files and city code sections."""

import hashlib
import io
import json
import zipfile

from tests.support.payments import ok, sql, uid
from tests.support.questions import agree


def download_archive(admin, include_users=True) -> bytes:
    res = admin.get("/api/backup/export", params={"include_users": include_users})
    assert res.status_code == 200, res.text
    return res.content


def restore(admin, archive: bytes):
    return agree(admin, "POST", "/api/backup/import", files={"file": ("backup.zip", archive, "application/zip")})


def rebuild(archive: bytes, *, tables=None, files=None, manifest=lambda m: None) -> bytes:
    """A copy with these tables and files put in, checksums and all; `manifest` may then change the manifest."""
    with zipfile.ZipFile(io.BytesIO(archive)) as old:
        parts = {name: old.read(name) for name in old.namelist()}
    listing = json.loads(parts.pop("manifest.json"))
    for name, rows in (tables or {}).items():
        path = f"data/{name}.json"
        parts[path] = json.dumps(rows).encode()
        listing["table_checksums"][path] = hashlib.sha256(parts[path]).hexdigest()
    for key, data in (files or {}).items():
        parts[f"files/{key}"] = data
        listing["file_checksums"][f"files/{key}"] = hashlib.sha256(data).hexdigest()
    manifest(listing)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as new:
        for name, data in {**parts, "manifest.json": json.dumps(listing).encode()}.items():
            new.writestr(name, data)
    return out.getvalue()


def rows(archive: bytes, table) -> list[dict]:
    with zipfile.ZipFile(io.BytesIO(archive)) as saved:
        return json.loads(saved.read(f"data/{table}.json"))


def store(key, data: bytes) -> str:
    from app.storage import document_bucket, document_storage

    document_storage().put_object(document_bucket(), key, io.BytesIO(data), length=len(data))
    return key


def make_chapter(admin, **fields) -> int:
    body = {"code_prefix": uid(), "title": "Zoning", "is_published": True, **fields}
    return ok(admin.post("/api/codification/chapters", json=body), 201)["id"]


def make_section(admin, chapter=None, number="1-1", **fields) -> int:
    body = {"chapter_id": chapter or make_chapter(admin), "section_number": number, "title": "Setbacks", "is_published": True, **fields}
    # Staff cannot publish a section with nothing to read, but a city may have some from before.
    empty = body["is_published"] and not (body.get("body") or body.get("source_pdf_url"))
    section = ok(agree(admin, "POST", "/api/codification/sections", json={**body, "is_published": body["is_published"] and not empty}), 201)["id"]
    if empty:
        sql("UPDATE code_sections SET is_published = TRUE WHERE id = %s", section)
    return section


def attach_pdf(section, data=b"%PDF-1.4 a stored file") -> str:
    key = store(f"codification/{uid()}.pdf", data)
    sql("UPDATE code_sections SET object_key = %s WHERE id = %s", key, section)
    return key
