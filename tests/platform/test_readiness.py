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
"""A site is ready before its first file is stored."""

import shutil


def test_a_new_site_is_ready_before_a_file_is_stored(anon_client, test_storage_dir):
    for folder in test_storage_dir.iterdir():
        shutil.rmtree(folder)
    res = anon_client.get("/api/ready")
    assert res.status_code == 200, res.text


def test_a_site_whose_storage_cannot_be_used_is_not_ready(anon_client, monkeypatch):
    from app.storage import LocalStorageClient

    def refuse(*_):
        raise PermissionError("read-only")

    monkeypatch.setattr(LocalStorageClient, "bucket_exists", lambda *_: False)
    monkeypatch.setattr(LocalStorageClient, "make_bucket", refuse)
    res = anon_client.get("/api/ready")
    assert res.status_code == 503
    assert res.json()["checks"] == {"database": {"ok": True}, "storage": {"ok": False}}
