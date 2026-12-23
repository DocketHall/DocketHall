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

"""Archives and jobs."""

from __future__ import annotations

import contextlib
import io
import json
import zipfile
from datetime import datetime, timedelta, UTC

import pytest
from tests.support.rows import row


@pytest.fixture()
def db(api_client):
    from app.db import pool

    def run(query, params=()):
        with pool.connection() as conn:
            cur = conn.execute(query, params)
            return cur.fetchall() if cur.description else None

    return run

@pytest.fixture()
def clean_policy(db):
    db("DELETE FROM core_integrations WHERE provider = 'offsite_backup_policy'")
    yield
    db("DELETE FROM core_integrations WHERE provider = 'offsite_backup_policy'")

def _policy(client):
    return client.get("/api/backup/policy").json()["policy"]

def _import(client, data):
    return client.post("/api/backup/import", files={"file": ("backup.zip", data, "application/zip")})

def _rewrite(data, *, drop=(), manifest=None):
    """Copy an archive, leaving out members and changing its manifest."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            if name in drop:
                continue
            body = src.read(name)
            if name == "manifest.json" and manifest:
                doc = json.loads(body)
                manifest(doc)
                body = json.dumps(doc).encode()
            dst.writestr(name, body)
    return out.getvalue()


def test_saving_one_policy_form_keeps_the_other(admin_client, clean_policy):
    first = admin_client.put("/api/backup/policy", json={"retention_enabled": True, "retention_foia_years": 7})
    assert first.status_code == 200, first.text
    second = admin_client.put("/api/backup/policy", json={"retain_backups_count": 5})
    assert second.status_code == 200, second.text
    saved = _policy(admin_client)
    assert (saved["retention_enabled"], saved["retention_foia_years"], saved["retain_backups_count"]) == (True, 7, 5)


def test_archive_that_cannot_be_restored_is_reported(admin_client, clean_policy, monkeypatch):
    from app.backup import archive

    assert admin_client.get("/api/backup/export").status_code == 200
    assert not _policy(admin_client).get("last_backup_warning")
    monkeypatch.setattr(archive, "MAX_IMPORT_UPLOAD_BYTES", 10)
    assert admin_client.get("/api/backup/export").status_code == 200
    assert "limit for a restore" in _policy(admin_client)["last_backup_warning"]


def test_offsite_archive_failure_is_recorded(admin_client, clean_policy, monkeypatch):
    from app.backup import offsite

    def broken(*args, **kwargs):
        raise OSError("No space left on device")

    monkeypatch.setattr(offsite, "build_backup_zip", broken)
    with contextlib.suppress(Exception):
        offsite.run_scheduled_offsite_backup(force=True)
    assert _policy(admin_client)["last_offsite_error"]


def test_archives_are_written_next_to_the_stored_files(tmp_path, monkeypatch):
    from app.backup import archive

    monkeypatch.delenv("BACKUP_SPOOL_DIR", raising=False)
    monkeypatch.setenv("LOCAL_RECORDS_DIR", str(tmp_path))
    spool = archive._spool_dir()
    assert spool == str(tmp_path / ".backup-spool")
    monkeypatch.setenv("BACKUP_SPOOL_DIR", str(tmp_path / "chosen"))
    assert archive._spool_dir() == str(tmp_path / "chosen")


def test_restore_without_users_matches_people_by_username():
    from app.backup.archive import _map_archived_user_ids

    now = datetime.now(UTC)
    current = [row(id=4, username="Clerk", created_at=now), row(id=9, username="admin", created_at=now)]
    assert _map_archived_user_ids({"user_names": {"1": "admin", "2": "gone", "3": "clerk"}}, current) == {1: 9, 3: 4}


def test_older_archive_ids_are_trusted_only_for_accounts_that_existed_then():
    from app.backup.archive import _map_archived_user_ids

    now = datetime.now(UTC)
    current = [
        row(id=1, username="admin", created_at=now - timedelta(days=30)),
        row(id=2, username="new.person", created_at=now),
    ]
    manifest = {"exported_at": (now - timedelta(days=5)).isoformat()}
    assert _map_archived_user_ids(manifest, current) == {1: 1}
    assert _map_archived_user_ids({}, current) == {}


def test_archive_made_before_job_history_existed_still_restores(admin_client):
    data = admin_client.get("/api/backup/export?include_users=false").content

    def forget(doc):
        doc["table_checksums"].pop("data/core_job_runs.json")
        doc.pop("user_names")

    res = _import(admin_client, _rewrite(data, drop=("data/core_job_runs.json",), manifest=forget))
    assert res.status_code == 200, res.text


def test_readiness_counts_a_backup_reminder_and_needs_working_email(admin_client, clean_policy, db):
    def done(check):
        checks = admin_client.get("/api/backup/readiness").json()["checks"]
        return next(c["done"] for c in checks if c["id"] == check)

    admin_client.put("/api/backup/settings", json={"reminder_days": 0})
    assert done("backup") is False
    admin_client.put("/api/backup/settings", json={"reminder_days": 30})
    assert done("backup") is True

    db("DELETE FROM core_integrations WHERE provider = 'gmail_smtp'")
    db("INSERT INTO core_integrations (provider, enabled, project_id) VALUES ('gmail_smtp', TRUE, '')")
    assert done("smtp") is False
    db("DELETE FROM core_integrations WHERE provider = 'gmail_smtp'")


def test_daily_job_runs_once_a_day_across_restarts(db):
    from app import job_runs

    key = "test_job"
    db("DELETE FROM core_job_runs WHERE job_key = %s", (key,))
    assert job_runs.claim_daily_run(key) is True
    assert job_runs.claim_daily_run(key) is False
    job_runs.record_failure(key, "boom")
    db("UPDATE core_job_runs SET last_run_at = now() - interval '1 day' WHERE job_key = %s", (key,))
    assert db("SELECT last_error FROM core_job_runs WHERE job_key = %s", (key,)) == [("boom",)]
    assert job_runs.claim_daily_run(key) is True
    assert db("SELECT last_error FROM core_job_runs WHERE job_key = %s", (key,)) == [("",)]


def test_daily_jobs_are_not_repeated_by_the_next_check(api_client, db, monkeypatch):
    from app import background
    from app.modules.permits_module import MODULE as permits

    calls = []
    monkeypatch.setenv("DEMO_MODE", "")
    monkeypatch.setitem(permits.daily_jobs, "compliance_digest", lambda: calls.append("digest"))
    monkeypatch.setattr(background.sla, "run_sla_escalation_digest", lambda: calls.append("sla"))
    monkeypatch.setattr(background.payments, "run_daily_late_fees_and_delinquency", lambda: calls.append("fees"))
    monkeypatch.setitem(permits.daily_jobs, "recurring_renewals", lambda: calls.append("renewals"))
    monkeypatch.setattr(background.backup, "run_scheduled_offsite_backup", lambda: calls.append("offsite"))
    monkeypatch.setattr(background.backup, "run_retention_policies", lambda: calls.append("retention"))
    db("DELETE FROM core_job_runs")
    background.run_daily_jobs_for_all_tenants()
    background.run_daily_jobs_for_all_tenants()
    assert sorted(calls) == ["digest", "fees", "offsite", "renewals", "retention", "sla"]
