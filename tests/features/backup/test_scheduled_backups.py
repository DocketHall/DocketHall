"""The scheduled copy to other storage: what it holds, and which old copies it removes."""

import io
import zipfile
from datetime import UTC, datetime, timedelta

import pytest

from tests.support.questions import agree
from app.backup import offsite
from app.db import pool

FOLDER = "backups/default/"


@pytest.fixture()
def storage(admin_client):
    """The city's own storage as the target, keeping two backups. Gives the names in the backup folder."""
    saved = admin_client.put("/api/backup/policy", json={
        "enabled": True, "encrypt_archives": False, "target_type": "local_s3", "retain_backups_count": 2})
    assert saved.status_code == 200, saved.text
    client, bucket = offsite.document_storage(), offsite.document_bucket()

    class Storage:
        def put(self, name):
            client.put_object(bucket, name, io.BytesIO(b"old"), length=3)

        def names(self):
            return {o.object_name for o in client.list_objects(bucket, prefix="backups/", recursive=True)}

        def read(self, name):
            return client.get_object(bucket, name).read()

    yield Storage()
    for name in Storage().names():
        client.remove_object(bucket, name)


def test_a_scheduled_backup_can_be_restored(admin_client, storage):
    with pool.connection() as conn:
        conn.execute("UPDATE site_settings SET city_title = 'Before the backup'")
    done = offsite.run_scheduled_offsite_backup()
    assert done["ran"] and storage.names() == {done["object_key"]}
    archive = storage.read(done["object_key"])
    assert len(archive) == done["size_bytes"]
    assert zipfile.ZipFile(io.BytesIO(archive)).testzip() is None
    with pool.connection() as conn:
        conn.execute("UPDATE site_settings SET city_title = 'Changed later'")
    res = agree(admin_client, "POST", "/api/backup/import", files={"file": ("b.zip", archive, "application/zip")})
    assert res.status_code == 200, res.text
    with pool.connection() as conn:
        assert conn.execute("SELECT city_title FROM site_settings").fetchone() == ("Before the backup",)


def test_only_the_oldest_backups_of_this_city_are_removed(storage):
    old = [f"{FOLDER}dockethall_backup_2020010{day}_010000.zip" for day in (3, 1, 2)]  # not stored in order
    others = [f"{FOLDER}before-the-move.zip", f"{FOLDER}notes.txt", f"{FOLDER}older/dockethall_backup_20190101_010000.zip",
              "backups/elmwood/dockethall_backup_20190101_010000.zip"]
    for name in old + others:
        storage.put(name)
    done = offsite.run_scheduled_offsite_backup()
    assert storage.names() == {done["object_key"], old[0], *others}
    assert done["pruned_snapshots"] == 2


def test_the_next_backup_waits_until_it_is_due(storage):
    assert offsite.run_scheduled_offsite_backup()["ran"]
    assert offsite.run_scheduled_offsite_backup() == {"ran": False, "reason": "not_due"}


@pytest.mark.parametrize(("how_often", "days_since", "ran"), [("daily", 2, True), ("weekly", 2, False), ("weekly", 8, True)])
def test_a_backup_is_due_as_often_as_was_chosen(storage, how_often, days_since, ran):
    last = (datetime.now(UTC) - timedelta(days=days_since)).isoformat()
    with pool.connection() as conn:
        conn.execute(
            "UPDATE core_integrations SET config = config || jsonb_build_object('schedule_frequency', %s::text, "
            "'last_offsite_backup_at', %s::text) WHERE provider = 'offsite_backup_policy'", (how_often, last))
    assert offsite.run_scheduled_offsite_backup()["ran"] is ran


def test_a_demo_site_copies_nothing(storage, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert offsite.run_scheduled_offsite_backup(force=True) == {"ran": False, "reason": "demo_mode"}
    assert storage.names() == set()
