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

"""Backups hold everything the city has, so taking, restoring and deleting them is held to a stricter rule."""

import pytest

from tests.support.payments import sql

EXPORT = ("GET", "/api/backup/export", {})
IMPORT = ("POST", "/api/backup/import", {"files": {"file": ("backup.zip", b"x", "application/zip")}})
LIST = ("GET", "/api/backup/storage", {})
DELETE = ("DELETE", "/api/backup/storage/object", {"params": {"key": "missing.pdf"}})
FORCED_DELETE = ("DELETE", "/api/backup/storage/object?key=missing.pdf&force=true", {})
PURGE = ("POST", "/api/backup/storage/purge-orphans", {"json": {"grace_hours": 720}})
PREVIEW = ("POST", "/api/backup/storage/purge-orphans", {"json": {"grace_hours": 720, "dry_run": True}})


def send(client, request):
    method, path, body = request
    return client.request(method, path, **body)


@pytest.mark.parametrize("request_", [EXPORT, IMPORT, FORCED_DELETE, PURGE])
def test_the_password_is_needed_again_after_ten_minutes(admin_client, request_):
    sql("UPDATE sessions SET reauthenticated_at = now() - interval '11 minutes'")
    res = send(admin_client, request_)
    assert res.status_code == 403, res.text
    assert "password confirmation" in res.json()["detail"]


@pytest.mark.parametrize("request_", [DELETE, PREVIEW])
def test_harmless_cleanup_does_not_ask_for_the_password(admin_client, request_):
    sql("UPDATE sessions SET reauthenticated_at = now() - interval '11 minutes'")
    assert send(admin_client, request_).status_code == 200


@pytest.mark.parametrize("request_", [EXPORT, IMPORT, LIST, DELETE, PREVIEW])
def test_a_hosted_city_leaves_them_to_its_host(admin_client, monkeypatch, request_):
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    res = send(admin_client, request_)
    assert res.status_code == 403, res.text
    assert "hosting provider" in res.json()["detail"]


@pytest.mark.parametrize("path", ["/api/backup/export", "/api/backup/snapshots/download?key=backups/default/a.zip"])
def test_a_demo_site_hands_out_no_backups(admin_client, monkeypatch, path):
    monkeypatch.setenv("DEMO_MODE", "true")
    res = admin_client.get(path)
    assert res.status_code == 403, res.text[:300]
    assert "demo" in res.json()["detail"].lower()


@pytest.mark.parametrize("request_", [
    IMPORT, DELETE, PURGE, ("PUT", "/api/backup/settings", {"json": {"reminder_days": 7}}), ("PUT", "/api/backup/policy", {"json": {}}),
    ("POST", "/api/backup/run-offsite", {}), ("POST", "/api/backup/run-retention", {}),
])
def test_each_change_checks_for_a_demo_site_itself(admin_client, monkeypatch, request_):
    """The app also refuses these addresses as a group; that is switched off here."""
    from app.middleware import demo_mode

    monkeypatch.setattr(demo_mode, "_DEMO_BLOCKED_MUTATION_PREFIXES", ())
    monkeypatch.setenv("DEMO_MODE", "true")
    method, path, body = request_
    body = {**body, "params": {**body.get("params", {}), "action": "Visit evil.example"}}
    res = send(admin_client, (method, path, body))
    assert res.status_code == 403, res.text
    assert "is disabled in the public demo" in res.json()["detail"]
    assert "evil" not in res.text


def test_a_downloaded_backup_is_not_kept_by_the_browser(admin_client):
    res = admin_client.get("/api/backup/export")
    assert res.headers["cache-control"] == "private, no-store"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["content-disposition"].startswith("attachment")
