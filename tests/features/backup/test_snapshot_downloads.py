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

"""Downloading a scheduled backup: only this city's own backup files, whatever name is asked for."""

import io
import zipfile

import pytest

from tests.support.backup import store
from tests.support.payments import ok
from tests.support.platform import another_city, browser
from tests.support.questions import agree

URL = "/api/backup/snapshots/download"


@pytest.fixture(autouse=True)
def not_encrypted(admin_client):
    """Encryption is on until staff turn it off. These tests are about other things."""
    ok(agree(admin_client, "PUT", "/api/backup/policy", json={"encrypt_archives": False}))


def test_a_scheduled_backup_can_be_downloaded(admin_client):
    key = ok(admin_client.post("/api/backup/run-offsite"))["object_key"]
    res = admin_client.get(URL, params={"key": key})
    assert res.status_code == 200, res.text[:300]
    with zipfile.ZipFile(io.BytesIO(res.content)) as archive:
        assert "manifest.json" in archive.namelist()
        assert "data/users.json" not in archive.namelist()
    assert res.headers["cache-control"] == "private, no-store"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["content-disposition"].startswith("attachment")


def test_a_backup_in_a_folder_with_a_space_in_its_name_can_be_downloaded(admin_client):
    ok(agree(admin_client, "PUT", "/api/backup/policy", json={"s3_prefix": "city backups/"}))
    key = ok(admin_client.post("/api/backup/run-offsite"))["object_key"]
    assert key.startswith("city backups/")
    assert admin_client.get(URL, params={"key": key}).status_code == 200


def test_the_host_downloads_the_backup_of_the_city_it_opened(admin_client, monkeypatch):
    other = ok(admin_client.post("/api/backup/run-offsite"))["object_key"]
    account = {"username": "support@host.example", "password": "Host-Support-Passw0rd"}
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", account["username"])
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", account["password"])
    with another_city(monkeypatch) as (slug, _):
        host = browser(**{"X-Tenant-Slug": slug})
        ok(host.post("/api/login", json=account))
        ok(agree(host, "PUT", "/api/backup/policy", json={"encrypt_archives": False}))
        ok(host.post("/api/backup/run-offsite"))
        (listed,) = ok(host.get("/api/backup/policy"))["snapshots"]
        assert host.get(URL, params={"key": listed["object_key"]}).status_code == 200
        assert host.get(URL, params={"key": other}).status_code == 400


@pytest.mark.parametrize("key", [
    "agendas/1/packet.zip", "backups/oakridge/a.zip", "backups/default/notes.txt",
    "backups/default/a\\b.zip", "backups/default/a\x01b.zip",
])
def test_nothing_else_can_be_downloaded(admin_client, key):
    if not {"\\", "\x01"} & set(key):
        store(key, b"private")
    res = admin_client.get(URL, params={"key": key})
    assert (res.status_code, res.json()["detail"]) == (400, "Invalid snapshot key")


def test_an_endless_name_is_refused(admin_client):
    prefix = "backups/default/"
    assert admin_client.get(URL, params={"key": prefix + "a" * (508 - len(prefix)) + ".zip"}).status_code in (400, 404)
    assert admin_client.get(URL, params={"key": prefix + "a" * (509 - len(prefix)) + ".zip"}).status_code == 422
