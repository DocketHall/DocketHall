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
"""Purging deletes only files that nothing uses and that are old enough."""

import os
import time

from tests.support.agendas import make_agenda
from tests.support.payments import ok, sql
from tests.support.platform import store, stored
from tests.support.website import picture


def _age(folder, key, hours):
    path, = [p for p in folder.rglob("*") if p.as_posix().endswith(key)]
    os.utime(path, (time.time() - hours * 3600,) * 2)


def test_only_old_unused_files_are_deleted(admin_client, test_storage_dir):
    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parks"}), 201)["id"]
    ok(admin_client.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"},
                         files={"file": ("park.png", picture(), "image/png")}), 201)
    used = stored()
    store("agendas/9999/old.txt", b"unused")
    store("agendas/9999/new.txt", b"unused")
    for key in (*used, "agendas/9999/old.txt"):
        _age(test_storage_dir, key, 3)
    url, wish = "/api/backup/storage/purge-orphans", {"grace_hours": 2}
    preview = ok(admin_client.post(url, json={**wish, "dry_run": True}))
    assert (preview["keys"], preview["total_bytes"]) == (["agendas/9999/old.txt"], 6)
    assert len(stored()) == len(used) + 2
    done = ok(admin_client.post(url, json={**wish, "dry_run": False}))
    assert done == {"dry_run": False, "deleted_count": 1, "freed_bytes": 6, "failed_count": 0}
    assert stored() == used | {"agendas/9999/new.txt"}


def test_deleting_needs_a_recently_confirmed_password_but_looking_does_not(admin_client, test_storage_dir):
    store("agendas/9999/old.txt", b"unused")
    _age(test_storage_dir, "old.txt", 3)
    sql("UPDATE sessions SET reauthenticated_at = now() - interval '1 day' RETURNING 1")
    url = "/api/backup/storage/purge-orphans"
    assert ok(admin_client.post(url, json={"grace_hours": 2, "dry_run": True}))["count"] == 1
    assert admin_client.post(url, json={"grace_hours": 2, "dry_run": False}).status_code == 403
    assert stored() == {"agendas/9999/old.txt"}


def test_backups_are_never_cleaned_up_as_unused(admin_client, test_storage_dir):
    key = "backups/default/old.zip"
    store(key, b"backup")
    _age(test_storage_dir, key, 48)
    (item,) = ok(admin_client.get("/api/backup/storage?grace_hours=0"))["items"]
    assert (item["status"], item["references"]) == ("referenced", ["Offsite backup snapshot"])
    assert admin_client.delete("/api/backup/storage/object", params={"key": key}).status_code == 409
    done = ok(admin_client.post("/api/backup/storage/purge-orphans", json={"grace_hours": 2, "dry_run": False}))
    assert done["deleted_count"] == 0
    assert stored() == {key}


def test_saved_agenda_pdfs_are_in_use_while_their_agenda_exists(admin_client):
    agenda = make_agenda(admin_client)["id"]
    kept, gone, other = (f"agendas/{part}" for part in (f"{agenda}/pdf_cache/packet_1a.pdf", "9999/pdf_cache/packet_1a.pdf", f"{agenda}/1a.pdf"))
    for key in (kept, gone, other):
        store(key, b"%PDF-")
    items = ok(admin_client.get("/api/backup/storage?grace_hours=0"))["items"]
    assert {i["key"]: (i["status"], i["references"]) for i in items if i["key"].startswith("agendas/")} == {
        kept: ("referenced", ["Finalized agenda PDF cache"]), gone: ("orphaned", []), other: ("orphaned", []),
    }
    url = "/api/backup/storage/object"
    refused = admin_client.delete(url, params={"key": kept})
    assert (refused.status_code, refused.json()["detail"]) == (409, "File is still referenced by: Finalized agenda PDF cache")
    assert ok(admin_client.delete(url, params={"key": gone}))["was_referenced"] is False
    assert {kept, other} <= stored() and gone not in stored()
    assert ok(admin_client.delete(url, params={"key": kept, "force": True}))["was_referenced"] is True
