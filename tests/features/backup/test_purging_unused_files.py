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

import json
import os
import time

import pytest

from tests.support.questions import agree
from tests.support.agendas import make_agenda
from tests.support.payments import ok, sql
from tests.support.platform import another_city, store, stored
from tests.support.website import picture

from app.refusals import Refusal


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
    _age(test_storage_dir, "agendas/9999/new.txt", 0)  # on another date the clock of the files stays as it is
    url, wish = "/api/backup/storage/purge-orphans", {"grace_hours": 2}
    asked = admin_client.post(url, json=wish)
    assert asked.status_code == 409 and asked.json()["question"]["title"] == "Delete 1 unused file?"
    assert len(stored()) == len(used) + 2
    done = ok(agree(admin_client, "POST", url, json=wish))
    assert done == {"deleted_count": 1, "freed_bytes": 6, "failed_count": 0}
    assert stored() == used | {"agendas/9999/new.txt"}


def test_deleting_needs_a_recently_confirmed_password(admin_client, test_storage_dir):
    store("agendas/9999/old.txt", b"unused")
    _age(test_storage_dir, "old.txt", 3)
    sql("UPDATE sessions SET reauthenticated_at = now() - interval '1 day' RETURNING 1")
    url = "/api/backup/storage/purge-orphans"
    assert admin_client.post(url, json={"grace_hours": 2}).status_code == 403
    assert stored() == {"agendas/9999/old.txt"}


def test_backups_are_never_cleaned_up_as_unused(admin_client, test_storage_dir):
    key = "backups/default/old.zip"
    store(key, b"backup")
    _age(test_storage_dir, key, 48)
    (item,) = ok(admin_client.get("/api/backup/storage?grace_hours=0"))["items"]
    assert (item["status"], item["references"]) == ("referenced", ["Offsite backup snapshot"])
    assert admin_client.delete("/api/backup/storage/object", params={"key": key}).status_code == 409
    done = ok(agree(admin_client, "POST", "/api/backup/storage/purge-orphans", json={"grace_hours": 2}))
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
    assert refused.status_code == 409 and "It is used by: Finalized agenda PDF cache." in refused.json()["detail"]
    assert ok(agree(admin_client, "DELETE", url, params={"key": gone}))["was_referenced"] is False
    assert {kept, other} <= stored() and gone not in stored()
    assert ok(agree(admin_client, "DELETE", url, params={"key": kept}, reason="A test run"))["was_referenced"] is True


def _listed(admin, **asked):
    return ok(admin.get("/api/backup/storage", params={"grace_hours": 0, **asked}))["items"]


@pytest.mark.parametrize("prefix", ["vault", "vault/"])
def test_backups_in_the_chosen_folder_are_in_use(admin_client, prefix):
    sql("DELETE FROM core_integrations")
    for provider, folder in (("another_service", "elsewhere/"), ("offsite_backup_policy", prefix)):
        sql("INSERT INTO core_integrations (provider, enabled, config) VALUES (%s, FALSE, %s::jsonb)",
            provider, json.dumps({"s3_prefix": folder}))
    store("vault/default/old.zip", b"backup")
    (item,) = _listed(admin_client)
    assert item["references"] == ["Offsite backup snapshot"]


def test_each_file_is_listed_under_the_part_of_the_site_that_made_it(admin_client):
    for key in ("branding/seal.png", "backups/default/a.zip", "loose.txt"):
        store(key, b"x")
    assert {i["key"]: i["module"] for i in _listed(admin_client)} == {
        "branding/seal.png": "Site Branding", "backups/default/a.zip": "Offsite Backups", "loose.txt": "Other"}


@pytest.mark.parametrize(("words", "key"), [
    ("ZEBRA", "agendas/9999/Zebra.txt"),
    ("site brand", "branding/seal.png"),
    ("snapshot", "backups/default/a.zip"),
])
def test_files_are_found_by_name_owner_or_use(admin_client, words, key):
    for name in ("agendas/9999/Zebra.txt", "branding/seal.png", "backups/default/a.zip"):
        store(name, b"x")
    assert [i["key"] for i in _listed(admin_client, q=words)] == [key]


def test_files_unused_for_one_hour_may_be_purged(admin_client, test_storage_dir):
    store("agendas/9999/old.txt", b"unused")
    _age(test_storage_dir, "old.txt", 3)
    done = ok(agree(admin_client, "POST", "/api/backup/storage/purge-orphans", json={"grace_hours": 1}))
    assert done["deleted_count"] == 1


def test_the_reason_for_deleting_a_used_file_is_logged(admin_client):
    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parks"}), 201)["id"]
    ok(admin_client.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"}, files={"file": ("park.png", picture(), "image/png")}), 201)
    key = sorted(stored())[0]
    url = "/api/backup/storage/object"
    asked = admin_client.delete(url, params={"key": key})
    assert asked.status_code == 409 and key in asked.json()["question"]["title"]
    sql("UPDATE sessions SET reauthenticated_at = now() - interval '1 day' RETURNING 1")
    assert admin_client.delete(url, params={"key": key}).status_code == 403
    sql("UPDATE sessions SET reauthenticated_at = now() RETURNING 1")
    ok(agree(admin_client, "DELETE", url, params={"key": key}, reason="Shows a private garden"))
    assert key not in stored()
    assert "Shows a private garden" in sql("SELECT summary FROM core_audit_log WHERE action = 'backup.storage_delete' ORDER BY id DESC LIMIT 1")[0]


def test_a_file_with_a_space_in_its_name_can_be_deleted(admin_client):
    key = "agendas/9999/council minutes.txt"
    store(key, b"unused")
    ok(agree(admin_client, "DELETE", "/api/backup/storage/object", params={"key": key}))
    assert stored() == set()


@pytest.mark.parametrize(("key", "status"), [
    (" ", 400), ("agendas//old.txt", 400), ("agendas/../old.txt", 400), ("tenants/oakridge/agendas/old.txt", 403),
])
def test_a_key_that_is_not_one_of_this_citys_files_is_refused(admin_client, key, status):
    res = admin_client.delete("/api/backup/storage/object", params={"key": key})
    assert res.status_code == status, res.text


def test_another_city_sees_its_own_files_and_backups(api_client, monkeypatch):
    from app import tenancy
    from app.backup import storage_admin

    with another_city(monkeypatch) as (slug, schema), tenancy.tenant_context(slug, schema):
        store(f"backups/{slug}/old.zip", b"backup")
        store("agendas/9999/old.txt", b"unused")
        _, items = storage_admin._scan_storage(0)
        assert {i["key"]: i["status"] for i in items} == {
            f"tenants/{slug}/backups/{slug}/old.zip": "referenced",
            f"tenants/{slug}/agendas/9999/old.txt": "orphaned",
        }
        own = f"tenants/{slug}/agendas/9999/old.txt"
        assert storage_admin._validate_tenant_key(own) == own
        with pytest.raises(Refusal) as refused:
            storage_admin._validate_tenant_key("agendas/9999/old.txt")
        assert refused.value.status_code == 403


def test_a_file_named_without_its_citys_folder_is_in_use_and_backed_up(api_client, monkeypatch):
    import zipfile

    from app import tenancy
    from app.backup import export, offsite, storage_admin

    with another_city(monkeypatch) as (slug, schema), tenancy.tenant_context(slug, schema):
        store("address-proofs/old.pdf", b"%PDF-1.4 proof")
        user = sql("INSERT INTO users (username, email, password_hash) VALUES ('pat', 'pat@example.com', 'x') RETURNING id")[0]
        sql("INSERT INTO address_verifications (user_id, address_text, household_key, connection, proof_kind, proof_file_key) "
            "VALUES (%s, '12 Oak Street', 'x', 'owner', 'utility_bill', 'address-proofs/old.pdf')", user)
        _, items = storage_admin._scan_storage(0)
        assert {i["key"]: i["status"] for i in items} == {f"tenants/{slug}/address-proofs/old.pdf": "referenced"}
        path = export.build_backup_zip(include_users=True, exported_by="admin")
        try:
            with zipfile.ZipFile(path) as archive:
                assert any(name.endswith("address-proofs/old.pdf") for name in archive.namelist())
        finally:
            os.unlink(path)

        for day in (1, 2, 3):
            store(f"backups/{slug}/dockethall_backup_2020010{day}_010000.zip", b"backup")
        client, bucket, folder = offsite.document_storage(), offsite.document_bucket(), f"backups/{slug}/"
        assert offsite._prune_snapshots(client, bucket, folder, {"retain_backups_count": 1}) == 2
        assert {k for k in stored() if "backups/" in k} == {f"tenants/{slug}/backups/{slug}/dockethall_backup_20200103_010000.zip"}


def test_every_column_that_names_a_file_follows_a_restore_into_another_city():
    from app.backup import export, restore
    from app.registry import get_all_registered_modules

    own = {column for columns in export._OBJECT_KEY_COLUMNS.values() for column in columns}
    of_modules = {files.column for module in get_all_registered_modules() for files in module.files.stored}
    assert own | of_modules <= restore._OBJECT_KEY_VALUE_COLUMNS
