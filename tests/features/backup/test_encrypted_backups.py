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

"""Offsite backups that only the city can open."""

import io
import zipfile

import pytest

from tests.support.backup import restore
from tests.support.payments import ok, sql
from tests.support.questions import agree

PASSWORD = "kept outside the server"


def policy(admin, **changes):
    return ok(agree(admin, "PUT", "/api/backup/policy", json=changes))["policy"]


@pytest.fixture()
def encrypted_backup(admin_client):
    """The bytes in the bucket, and their name."""
    policy(admin_client, encrypt_archives=True, archive_password=PASSWORD)
    sql("UPDATE site_settings SET city_title = 'Before the backup'")
    key = ok(admin_client.post("/api/backup/run-offsite"))["object_key"]
    res = admin_client.get("/api/backup/snapshots/download", params={"key": key})
    assert res.status_code == 200, res.text[:300]
    sql("UPDATE site_settings SET city_title = 'Changed later'")
    return res.content, key


def import_with(admin, archive, password):
    return agree(admin, "POST", "/api/backup/import", files={"file": ("b.zip.enc", archive)}, data={"archive_password": password})


def title():
    return sql("SELECT city_title FROM site_settings")[0]


def test_an_encrypted_backup_is_unreadable_and_can_be_restored(admin_client, encrypted_backup):
    archive, key = encrypted_backup
    assert key.endswith(".zip.enc")
    assert not zipfile.is_zipfile(io.BytesIO(archive)) and b"manifest.json" not in archive
    # As on another server, which does not have the password.
    sql("DELETE FROM core_integrations WHERE provider = 'offsite_backup_policy'")
    for refused in (restore(admin_client, archive), import_with(admin_client, archive, "not the password")):
        assert refused.status_code == 400 and "password" in refused.json()["detail"]
    assert title() == "Changed later"
    ok(import_with(admin_client, archive, PASSWORD))
    assert title() == "Before the backup"


def test_this_server_restores_its_own_backup_without_asking(admin_client, encrypted_backup):
    ok(restore(admin_client, encrypted_backup[0]))
    assert title() == "Before the backup"


def test_the_password_is_kept_encrypted_and_never_shown(admin_client):
    shown = policy(admin_client, encrypt_archives=True, archive_password=PASSWORD)
    assert shown["encrypt_archives"] and shown["has_archive_password"]
    assert "archive_password" not in shown
    assert "archive_password" not in ok(admin_client.get("/api/backup/policy"))["policy"]
    assert PASSWORD not in sql("SELECT config::text FROM core_integrations WHERE provider = 'offsite_backup_policy'")[0]
    assert policy(admin_client, retain_backups_count=5)["has_archive_password"]  # other changes keep it
    assert not policy(admin_client, encrypt_archives=False)["has_archive_password"]


@pytest.mark.parametrize("password", [None, "", "too short"])
def test_encryption_needs_a_password(admin_client, password):
    res = admin_client.put("/api/backup/policy", json={"encrypt_archives": True, "archive_password": password})
    assert res.status_code == 400
    assert not ok(admin_client.get("/api/backup/policy"))["policy"]["has_archive_password"]


def test_copies_are_encrypted_unless_staff_turn_it_off(admin_client):
    url = "/api/backup/policy"
    assert ok(admin_client.get(url))["policy"]["encrypt_archives"] is True
    assert policy(admin_client, retain_backups_count=5)["encrypt_archives"] is True  # other settings need no password
    refused = admin_client.put(url, json={"enabled": True})
    assert refused.status_code == 400 and "archive password" in refused.json()["detail"]
    assert admin_client.post("/api/backup/run-offsite").status_code == 400
    assert policy(admin_client, enabled=True, encrypt_archives=False)["encrypt_archives"] is False
    ok(admin_client.post("/api/backup/run-offsite"))


def test_a_schedule_from_before_encryption_goes_on(admin_client):
    policy(admin_client, enabled=True, encrypt_archives=False)
    sql("UPDATE core_integrations SET config = config - 'encrypt_archives' WHERE provider = 'offsite_backup_policy'")
    assert ok(admin_client.get("/api/backup/policy"))["policy"]["encrypt_archives"] is False
    ok(admin_client.post("/api/backup/run-offsite"))


def test_nothing_readable_is_sent_when_the_password_is_gone(admin_client):
    """A restore leaves passwords out but keeps the choice to encrypt."""
    policy(admin_client, encrypt_archives=True, archive_password=PASSWORD)
    sql("UPDATE core_integrations SET config = config || '{\"archive_password\": \"\"}' WHERE provider = 'offsite_backup_policy'")
    res = admin_client.post("/api/backup/run-offsite")
    assert res.status_code == 400 and "Enter it, or turn" in res.json()["detail"]
    assert ok(admin_client.get("/api/backup/policy"))["snapshots"] == []


@pytest.mark.parametrize("size", [0, 1, 100, 200, 250])
def test_a_damaged_or_shortened_file_is_refused(tmp_path, monkeypatch, size):
    from app.backup import encrypted

    monkeypatch.setattr(encrypted, "_PIECE", 100)
    whole = bytes(range(256))[:size]
    (tmp_path / "a.zip").write_bytes(whole)
    sealed = open(encrypted.encrypt_file(str(tmp_path / "a.zip"), PASSWORD), "rb").read()  # noqa: SIM115
    file = tmp_path / "b.enc"
    file.write_bytes(sealed)
    assert open(encrypted.decrypt_file(str(file), PASSWORD), "rb").read() == whole  # noqa: SIM115

    header, piece = len(sealed) - size - 16 * max(1, -(-size // 100)), 116
    damaged = [sealed[:-1], sealed[:header], sealed[:header + piece] if size > 100 else sealed[:-5],
               sealed[:-1] + bytes([sealed[-1] ^ 1]), sealed + b"x"]
    if size > 200:  # two pieces changed places
        damaged.append(sealed[:header] + sealed[header + piece:header + 2 * piece] + sealed[header:header + piece] + sealed[header + 2 * piece:])
    before = set(tmp_path.iterdir())
    for wrong in damaged:
        file.write_bytes(wrong)
        with pytest.raises(encrypted.CannotDecrypt):
            encrypted.decrypt_file(str(file), PASSWORD)
    assert set(tmp_path.iterdir()) == before
