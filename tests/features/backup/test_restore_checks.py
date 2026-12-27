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

"""A restore replaces everything, so a damaged or tampered archive is refused before anything changes."""

import pytest

from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import sql
from tests.support.uploads import limit_size


@pytest.fixture()
def refused(admin_client):
    """Checks that this archive is refused for this reason and that the city's data is untouched."""

    def check(archive, status, words):
        sql("INSERT INTO agendas (title) VALUES ('Added after the backup')")
        res = restore(admin_client, archive)
        assert res.status_code == status, res.text
        assert words in res.json()["detail"]
        assert sql("SELECT count(*) FROM agendas WHERE title = 'Added after the backup'") == (1,)

    return check


def _without_checksums(manifest):
    del manifest["table_checksums"]


def _without_one_checksum(manifest):
    del manifest["table_checksums"]["data/agendas.json"]


def _wrong_checksum(manifest):
    manifest["table_checksums"]["data/agendas.json"] = "0" * 64


def _file_checksums_as_list(manifest):
    manifest["file_checksums"] = ["files/a.txt"]


def _wrong_file_checksum(manifest):
    manifest["file_checksums"]["files/a.txt"] = "0" * 64


@pytest.mark.parametrize(("change", "words"), [
    (_without_checksums, "missing table_checksums"),
    (_without_one_checksum, "missing checksum for data/agendas.json"),
    (_wrong_checksum, "Checksum mismatch for data/agendas.json"),
    (_file_checksums_as_list, "file_checksums must be an object"),
    (_wrong_file_checksum, "Checksum mismatch for files/a.txt"),
])
def test_contents_must_match_their_checksums(admin_client, refused, change, words):
    refused(rebuild(download_archive(admin_client), files={"a.txt": b"text"}, manifest=change), 400, words)


@pytest.mark.parametrize("payload", [{"id": 1}, [1]])
def test_a_table_must_be_a_list_of_rows(admin_client, refused, payload):
    refused(rebuild(download_archive(admin_client), tables={"agendas": payload}), 400, "Invalid table payload structure in data/agendas.json")


@pytest.mark.parametrize("made_as", ["dockethall-backup-v1", "civicdesk-backup-v1"])
def test_an_archive_from_an_earlier_version_is_refused(admin_client, refused, made_as):
    archive = rebuild(download_archive(admin_client), manifest=lambda m: m.update(format=made_as))
    refused(archive, 400, "made by an earlier version")


def test_files_cannot_be_placed_outside_the_city_storage(admin_client, refused):
    refused(rebuild(download_archive(admin_client), files={"../outside.txt": b"text"}), 400, "Invalid object key")


def test_records_cannot_name_files_outside_the_city_storage(admin_client, refused):
    sql("INSERT INTO agendas (title) VALUES ('Budget')")
    archive = download_archive(admin_client)
    agenda = {**rows(archive, "agendas")[0], "uploaded_packet_key": "agendas/../../outside.pdf"}
    refused(rebuild(archive, tables={"agendas": [agenda]}), 400, "Invalid object key")


@pytest.mark.parametrize("change", [{"is_active": False}, {"role": "admin_staff"}])
def test_an_archive_that_would_lock_everyone_out_is_refused(admin_client, refused, change):
    archive = download_archive(admin_client)
    users = [{**user, **change} for user in rows(archive, "users")]
    refused(rebuild(archive, tables={"users": users}), 400, "at least one active admin")


@pytest.mark.parametrize("limit", [
    "MAX_IMPORT_DECOMPRESSED_BYTES", "MAX_IMPORT_MANIFEST_BYTES", "MAX_IMPORT_TABLE_JSON_BYTES",
])
def test_an_archive_over_a_size_limit_is_refused(admin_client, refused, monkeypatch, limit):
    from app.backup import zip_reading

    data = download_archive(admin_client)
    monkeypatch.setattr(zip_reading, limit, 100)
    refused(data, 413, "exceeds maximum")


def test_an_archive_larger_than_a_restore_takes_is_refused(admin_client, refused, monkeypatch):
    data = download_archive(admin_client)
    limit_size(monkeypatch, "BACKUP_ARCHIVE", len(data) - 1)
    refused(data, 413, "The file must be")
    limit_size(monkeypatch, "BACKUP_ARCHIVE", len(data))
    assert restore(admin_client, data).status_code == 200


def test_only_one_table_at_a_time_is_held_in_memory(admin_client, monkeypatch):
    from app.backup import restore as restoring, restore_checks

    archive = download_archive(admin_client)
    steps = []
    read, write = restore_checks._read_table, restoring._restore_table
    monkeypatch.setattr(restore_checks, "_read_table", lambda zf, path, *a: steps.append(("read", path)) or read(zf, path, *a))
    monkeypatch.setattr(restoring, "_restore_table", lambda conn, table, *a: steps.append(("write", f"data/{table}.json")) or write(conn, table, *a))
    assert restore(admin_client, archive).status_code == 200
    written = [n for n, (step, _) in enumerate(steps) if step == "write"]
    assert len(written) > 1
    # Each is read again just before it is written, after all of them were checked.
    assert all(steps[n - 1] == ("read", steps[n][1]) for n in written)
    assert {path for _, path in steps} == {path for _, path in steps[:written[0]]}


def test_a_restore_is_in_the_audit_log(admin_client):
    assert restore(admin_client, download_archive(admin_client)).status_code == 200
    entry = sql("SELECT actor_username, target_type, summary FROM core_audit_log WHERE action = 'backup.imported'")
    assert entry[:2] == ("admin", "backup")
    assert "includes_users=True" in entry[2]


def test_dismissed_notices_of_people_who_are_gone_are_left_out(admin_client):
    admin = sql("SELECT id FROM users WHERE username = 'admin'")[0]
    notices = [{"user_id": who, "item_key": "bill:1", "resolved_at": "2026-01-01T00:00:00Z"} for who in (admin, 999999)]
    archive = rebuild(download_archive(admin_client, include_users=False), tables={"user_notification_resolutions": notices})
    res = restore(admin_client, archive)
    assert res.status_code == 200, res.text
    assert sql("SELECT array_agg(user_id) FROM user_notification_resolutions") == ([admin],)
