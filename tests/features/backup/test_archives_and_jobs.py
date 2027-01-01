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
from datetime import date, datetime, UTC

import pytest
from tests.support.rows import row
from tests.support.questions import agree
from tests.support.uploads import limit_size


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
    return agree(client, "POST", "/api/backup/import", files={"file": ("backup.zip", data, "application/zip")})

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
    first = agree(admin_client, "PUT", "/api/backup/policy", json={"retention_enabled": True, "retention_foia_years": 7})
    assert first.status_code == 200, first.text
    second = admin_client.put("/api/backup/policy", json={"retain_backups_count": 5})
    assert second.status_code == 200, second.text
    saved = _policy(admin_client)
    assert (saved["retention_enabled"], saved["retention_foia_years"], saved["retain_backups_count"]) == (True, 7, 5)


def test_archive_that_cannot_be_restored_is_reported(admin_client, clean_policy, monkeypatch):
    assert admin_client.get("/api/backup/export").status_code == 200
    assert not _policy(admin_client).get("last_backup_warning")
    limit_size(monkeypatch, "BACKUP_ARCHIVE", 10)
    assert admin_client.get("/api/backup/export").status_code == 200
    assert "limit for a restore" in _policy(admin_client)["last_backup_warning"]


def test_an_archive_exactly_at_the_limit_can_be_restored(admin_client, tmp_path, monkeypatch):
    from app.backup.export import restore_problems

    archive = tmp_path / "backup.zip"
    archive.write_bytes(admin_client.get("/api/backup/export").content)
    limit_size(monkeypatch, "BACKUP_ARCHIVE", archive.stat().st_size)
    assert restore_problems(str(archive)) == []


def test_offsite_archive_failure_is_recorded(admin_client, clean_policy, monkeypatch):
    from app.backup import offsite

    def broken(*args, **kwargs):
        raise OSError("No space left on device")

    monkeypatch.setattr(offsite, "build_backup_zip", broken)
    with contextlib.suppress(Exception):
        offsite.run_scheduled_offsite_backup(force=True)
    assert _policy(admin_client)["last_offsite_error"]


def test_archives_are_written_next_to_the_stored_files(tmp_path, monkeypatch):
    from app.backup import spool as spool_module

    monkeypatch.delenv("BACKUP_SPOOL_DIR", raising=False)
    monkeypatch.setenv("LOCAL_RECORDS_DIR", str(tmp_path))
    spool = spool_module.spool_dir()
    assert spool == str(tmp_path / ".backup-spool")
    monkeypatch.setenv("BACKUP_SPOOL_DIR", str(tmp_path / "chosen"))
    assert spool_module.spool_dir() == str(tmp_path / "chosen")


def test_restore_without_users_matches_people_by_username():
    from app.backup.restore import _map_archived_user_ids

    now = datetime.now(UTC)
    current = [row(id=4, username="Clerk", created_at=now), row(id=9, username="admin", created_at=now)]
    assert _map_archived_user_ids({"user_names": {"1": "admin", "2": "gone", "3": "clerk"}}, current) == {1: 9, 3: 4}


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


TODAY, TOMORROW = date(2027, 3, 1), date(2027, 3, 2)


def _minutes_ago(db, minutes):
    db("UPDATE core_job_runs SET last_run_at = now() - make_interval(mins => %s) WHERE job_key = 'test_job'", (minutes,))


def test_a_daily_job_that_worked_runs_once_on_each_date(db):
    from app.monitoring import job_runs

    assert job_runs.claim_daily_run("test_job", TODAY)
    job_runs.record_success("test_job")
    _minutes_ago(db, 24 * 60 - 1)
    assert not job_runs.claim_daily_run("test_job", TODAY)
    # Just after midnight, however late it ran the day before.
    _minutes_ago(db, 1)
    assert job_runs.claim_daily_run("test_job", TOMORROW)
    assert not job_runs.claim_daily_run("test_job", TODAY)


def test_a_failed_daily_job_is_tried_again_the_same_day_but_not_for_ever(db):
    from app.monitoring import job_runs

    last_try = []
    for wait in (30, 60, 90, 120):
        assert job_runs.claim_daily_run("test_job", TODAY)
        last_try.append(job_runs.record_failure("test_job", "boom"))
        _minutes_ago(db, wait - 1)
        assert not job_runs.claim_daily_run("test_job", TODAY)
        _minutes_ago(db, wait)
    assert last_try == [False, False, False, True]
    assert not job_runs.claim_daily_run("test_job", TODAY)
    assert db("SELECT last_error FROM core_job_runs WHERE job_key = 'test_job'") == [("boom",)]
    assert job_runs.claim_daily_run("test_job", TOMORROW)


def test_a_daily_job_cut_off_by_a_crash_is_tried_again(db):
    from app.monitoring import job_runs

    assert job_runs.claim_daily_run("test_job", TODAY)
    _minutes_ago(db, 30)
    assert job_runs.claim_daily_run("test_job", TODAY)


def test_the_administrators_are_told_when_a_daily_job_gave_up(api_client, db, monkeypatch):
    from app import background

    def fail():
        raise RuntimeError("disk full")

    monkeypatch.setenv("DEMO_MODE", "")
    db("UPDATE users SET email = 'admin@example.gov' WHERE username = 'admin'")
    monkeypatch.setattr(background.mail, "is_set_up", lambda _conn: True, raising=False)
    sent = []
    monkeypatch.setattr(background.mail, "send_direct_email", lambda to, subject, body, **_: sent.append((to, subject, body)))
    monkeypatch.setattr(background.backup, "run_scheduled_offsite_backup", fail)
    for _ in range(6):
        background.run_daily_jobs_for_all_tenants()
        db("UPDATE core_job_runs SET last_run_at = now() - interval '3 hours'")
    assert [(to, subject) for to, subject, _ in sent] == [(["admin@example.gov"], "A nightly job failed: scheduled offsite backup")]
    assert "RuntimeError: disk full" in sent[0][2]


def test_daily_jobs_are_not_repeated_by_the_next_check(api_client, db, monkeypatch):
    from app import background
    from app.modules.permits import MODULE as permits

    calls = []
    monkeypatch.setenv("DEMO_MODE", "")
    monkeypatch.setitem(permits.jobs.daily, "compliance_digest", lambda: calls.append("digest"))
    monkeypatch.setattr(background.sla, "run_sla_escalation_digest", lambda: calls.append("sla"))
    monkeypatch.setattr(background, "run_daily_late_fees_and_delinquency", lambda: calls.append("fees"))
    monkeypatch.setitem(permits.jobs.daily, "recurring_renewals", lambda: calls.append("renewals"))
    monkeypatch.setattr(background.backup, "run_scheduled_offsite_backup", lambda: calls.append("offsite"))
    monkeypatch.setattr(background.backup, "run_retention_policies", lambda: calls.append("retention"))
    db("DELETE FROM core_job_runs")
    background.run_daily_jobs_for_all_tenants()
    background.run_daily_jobs_for_all_tenants()
    assert sorted(calls) == ["digest", "fees", "offsite", "renewals", "retention", "sla"]
