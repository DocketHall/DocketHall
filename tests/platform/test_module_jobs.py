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

"""When the jobs of the modules run: in which cities, in what order, and what happens when one fails."""

from contextlib import nullcontext
from datetime import date

import pytest

from app import background, registry

PERMITS_DAILY = ["compliance_digest", "recurring_renewals"]
SPOTS_DAILY = ["abandoned_attachments"]
WEBSITE_DAILY = ["website_links"]
MODULES_DAILY = [*PERMITS_DAILY, *SPOTS_DAILY, *WEBSITE_DAILY]
EVERY_MINUTE = ["scheduled_agendas", "scheduled_notices", "scheduled_blog_posts", "waiting_form_answers"]
QUEUES = ["waiting_packets", "waiting_scans", "unread_attachments"]
SHARED_BEFORE = ["expired_sessions", "sla_escalation_digest", "late_fees_and_delinquency"]
SHARED_AFTER = ["scheduled_offsite_backup", "retention_policies"]
# What each daily run is recorded as.
LABELS = [*SHARED_BEFORE, *(f"permits.{name}" for name in PERMITS_DAILY), *(f"spots.{name}" for name in SPOTS_DAILY),
          *(f"communications.{name}" for name in WEBSITE_DAILY), *SHARED_AFTER]


class Jobs:
    """Stands in for every job and for the database: what ran, which daily runs were claimed, and what failed."""

    def __init__(self):
        self.on = [m.id for m in registry.get_all_registered_modules()]
        self.ran, self.claimed, self.failed, self.broken = [], [], [], set()

    def named(self, name):
        def job(*_args):
            self.ran.append(name)
            if name in self.broken:
                raise RuntimeError("broken")
        return job

    def claim(self, label, _today):
        new = label not in self.claimed
        if new:
            self.claimed.append(label)
        return new

    def modules_on(self):
        if self.on is None:
            raise RuntimeError("no database")
        return self.on

    def take(self):
        ran, self.ran = self.ran, []
        return ran


@pytest.fixture()
def jobs(monkeypatch):
    jobs = Jobs()
    monkeypatch.setenv("DEMO_MODE", "")
    monkeypatch.setenv("MULTI_TENANT", "")
    for module in registry.get_all_registered_modules():
        for kind in (module.jobs.daily, module.jobs.minute, module.jobs.queue):
            for name in kind:
                monkeypatch.setitem(kind, name, jobs.named(name))
    monkeypatch.setattr(background.sla, "run_sla_escalation_digest", jobs.named("sla_escalation_digest"))
    monkeypatch.setattr(background, "run_daily_late_fees_and_delinquency", jobs.named("late_fees_and_delinquency"))
    monkeypatch.setattr(background.backup, "run_scheduled_offsite_backup", jobs.named("scheduled_offsite_backup"))
    monkeypatch.setattr(background.backup, "run_retention_policies", jobs.named("retention_policies"))
    monkeypatch.setattr(background.backup, "retry_failed_removals", lambda: None)
    monkeypatch.setattr(background, "advisory_lock", lambda _lock: nullcontext(True))
    monkeypatch.setattr(background.job_runs, "claim_daily_run", jobs.claim)
    monkeypatch.setattr(background.job_runs, "record_failure", lambda label, _error: jobs.failed.append(label))
    monkeypatch.setattr(background.job_runs, "record_success", lambda _label: None)
    monkeypatch.setattr(background, "_forget_expired_sessions", jobs.named("expired_sessions"))
    monkeypatch.setattr(background, "city_today", lambda: date(2027, 3, 1))
    monkeypatch.setattr(background.platform_support, "forget_expired_tokens", lambda: None)
    monkeypatch.setattr(registry, "get_enabled_module_ids", jobs.modules_on)
    return jobs


def test_late_fees_come_before_renewals_and_the_backup_after_them(jobs):
    background.run_daily_jobs_for_all_tenants()
    assert jobs.ran == [*SHARED_BEFORE, *MODULES_DAILY, *SHARED_AFTER]
    # The labels are in every city's database: another one would run the job again on the day of an upgrade.
    assert jobs.claimed == LABELS


def test_a_label_is_used_by_one_job(jobs):
    background.run_daily_jobs_for_all_tenants()
    assert len(jobs.claimed) == len(set(jobs.claimed)) == len(jobs.ran)


def test_a_module_switched_on_does_not_start_its_daily_jobs_at_once(jobs):
    jobs.on.remove("permits")
    background.run_daily_jobs_for_all_tenants()
    assert jobs.take() == [*SHARED_BEFORE, *SPOTS_DAILY, *WEBSITE_DAILY, *SHARED_AFTER]
    jobs.on.append("permits")
    background.run_daily_jobs_for_all_tenants()
    assert jobs.take() == []
    jobs.claimed.clear()
    background.run_daily_jobs_for_all_tenants()
    assert jobs.ran == [*SHARED_BEFORE, *MODULES_DAILY, *SHARED_AFTER]


def test_the_jobs_of_a_module_that_is_off_do_not_run(jobs):
    jobs.on.remove("agendas")
    background.run_minute_jobs_for_all_tenants()
    assert jobs.take() == ["scheduled_notices", "scheduled_blog_posts", "waiting_form_answers"]
    background.run_queue_jobs_for_all_tenants()
    assert jobs.take() == []


def test_a_demo_only_works_on_the_queues(jobs, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    background.run_daily_jobs_for_all_tenants()
    background.run_minute_jobs_for_all_tenants()
    assert (jobs.take(), jobs.claimed) == ([], [])
    background.run_queue_jobs_for_all_tenants()
    assert jobs.ran == QUEUES


def test_the_others_run_when_one_fails(jobs):
    jobs.broken = {"late_fees_and_delinquency", "compliance_digest", "scheduled_agendas"}
    background.run_daily_jobs_for_all_tenants()
    assert jobs.take() == [*SHARED_BEFORE, *MODULES_DAILY, *SHARED_AFTER]
    assert jobs.failed == ["late_fees_and_delinquency", "permits.compliance_digest"]
    background.run_minute_jobs_for_all_tenants()
    assert jobs.ran == EVERY_MINUTE


def test_the_shared_jobs_run_when_the_modules_cannot_be_read(jobs):
    on, jobs.on = jobs.on, None
    background.run_daily_jobs_for_all_tenants()
    assert jobs.take() == [*SHARED_BEFORE, *SHARED_AFTER]
    background.run_minute_jobs_for_all_tenants()
    background.run_queue_jobs_for_all_tenants()
    assert jobs.take() == []
    # Not claimed, so they run once the modules can be read.
    jobs.on = on
    background.run_daily_jobs_for_all_tenants()
    assert jobs.ran == MODULES_DAILY


def test_one_city_failing_does_not_stop_the_queues_of_the_next(jobs, monkeypatch):
    monkeypatch.setattr(background.tenancy, "all_cities", lambda: [("elm", "tenant_elm"), ("oak", "tenant_oak")])
    jobs.broken = {"waiting_packets"}
    background.run_queue_jobs_for_all_tenants()
    assert jobs.ran == [*QUEUES, *QUEUES]


def test_a_city_that_cannot_be_opened_does_not_stop_the_next(jobs, monkeypatch, caplog):
    monkeypatch.setattr(background.tenancy, "all_cities", lambda: [("elm", "not a schema"), ("oak", "tenant_oak")])
    background.run_minute_jobs_for_all_tenants()
    assert jobs.take() == EVERY_MINUTE
    background.run_queue_jobs_for_all_tenants()
    assert jobs.take() == QUEUES
    background.run_daily_jobs_for_all_tenants()
    assert jobs.ran == [*SHARED_BEFORE, *MODULES_DAILY, *SHARED_AFTER]
    assert jobs.claimed == LABELS
    assert [r.getMessage() for r in caplog.records] == ["Background jobs could not be run for tenant elm"] * 3


def test_work_on_a_queue_is_told_when_to_stop(jobs, monkeypatch):
    stopping = []
    agendas = next(m for m in registry.get_all_registered_modules() if m.id == "agendas")

    def work(should_stop):
        assert not should_stop()
        stopping.append(True)
        assert should_stop()
        jobs.ran.append("first")

    monkeypatch.setitem(agendas.jobs.queue, "waiting_packets", work)
    monkeypatch.setitem(agendas.jobs.queue, "second", jobs.named("second"))
    background.run_queue_jobs_for_all_tenants(lambda: bool(stopping))
    assert jobs.ran == ["first"]


def test_nothing_starts_once_the_process_is_stopping(jobs):
    for run in (
        background.run_daily_jobs_for_all_tenants, background.run_minute_jobs_for_all_tenants,
        background.run_queue_jobs_for_all_tenants,
    ):
        run(lambda: True)
    assert (jobs.ran, jobs.claimed) == ([], [])
