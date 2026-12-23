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

"""Work the server does by itself: scheduled publishing, agenda packets, daily jobs, sending saved messages and metrics.

The web process does it, unless a worker (``python -m app.worker``) is running. The worker records a
heartbeat for each kind of work it does, and the web process leaves that kind alone while the heartbeat
is fresh. So a worker that is stopped, or never started, does not leave the work undone. For a moment
both may be doing it, which is safe: the jobs take a database lock, each daily run is claimed in the
database, and each message is claimed before it is sent.
"""

import asyncio
from collections.abc import Callable
from contextlib import suppress
import logging
from typing import Literal

from fastapi.concurrency import run_in_threadpool

from . import agendas, backup, blog, job_runs, metrics, notices, outbox, payments, permits, registry, sla, tenancy
from .auth.config import is_demo_mode
from .db import advisory_lock
from .env import settings as env_settings
from .locks import AdvisoryLock

logger = logging.getLogger(__name__)

PUBLISH_CHECK_SECONDS = 60
PACKET_CHECK_SECONDS = 10
DAILY_JOB_CHECK_SECONDS = 600
HEARTBEAT_SECONDS = 15
# Several missed heartbeats, so a busy worker is not taken for a stopped one.
WORKER_GONE_AFTER_SECONDS = 90

JOBS_HEARTBEAT = "worker_heartbeat:jobs"
OUTBOX_HEARTBEAT = "worker_heartbeat:outbox"


def configured() -> tuple[bool, bool]:
    """Whether this process should run scheduled jobs, and send saved messages. Both are off under test."""
    is_test = env_settings.civicdesk_test_pg.strip() == "1"

    def on(setting: bool | None) -> bool:
        return setting is True or (not is_test and setting is not False)

    return on(env_settings.daily_digest_enabled), on(env_settings.outbox_dispatch_enabled)


def worker_is_running(heartbeat: str) -> bool:
    return job_runs.seen_within(heartbeat, WORKER_GONE_AFTER_SECONDS)


def _module_jobs(kind: Literal["daily", "minute"]) -> list[tuple[str, Callable[[], None]]]:
    """The jobs of the modules this city has on. The ones named above check that for themselves."""
    if is_demo_mode():
        return []
    try:
        modules = registry.get_enabled_modules()
    except Exception:
        # The other jobs must still run.
        logger.exception("Could not read which modules are on, so their jobs were skipped")
        return []
    return [
        (f"{m.id}.{name}", job)
        for m in modules for name, job in (m.daily_jobs if kind == "daily" else m.minute_jobs).items()
    ]


def run_scheduled_publishing_for_all_tenants(should_stop: Callable[[], bool] = lambda: False) -> None:
    with advisory_lock(AdvisoryLock.SCHEDULED_PUBLISH) as acquired:
        if not acquired:
            return
        for slug, schema in tenancy.all_cities():
            if should_stop():
                return
            with tenancy.tenant_context(slug, schema):
                publishing: list[tuple[str, Callable[[], object]]] = [
                    ("scheduled_notices", notices.run_scheduled_publishing),
                    ("scheduled_agendas", agendas.run_scheduled_publishing),
                    ("scheduled_blog_posts", blog.run_scheduled_publishing),
                    *_module_jobs("minute"),
                ]
                for label, fn in publishing:
                    try:
                        fn()
                    except Exception:
                        logger.exception("Scheduled publish %s failed for tenant %s", label, slug)


def make_waiting_packets_for_all_tenants(should_stop: Callable[[], bool] = lambda: False) -> None:
    for slug, schema in tenancy.all_cities():
        if should_stop():
            return
        try:
            with tenancy.tenant_context(slug, schema):
                agendas.make_waiting_packets(should_stop)
        except Exception:
            logger.exception("Making the waiting agenda packets failed for tenant %s", slug)


def run_daily_jobs_for_all_tenants(should_stop: Callable[[], bool] = lambda: False) -> None:
    if is_demo_mode():
        return

    with advisory_lock(AdvisoryLock.DAILY_JOBS) as acquired:
        if not acquired:
            return
        for slug, schema in tenancy.all_cities():
            with tenancy.tenant_context(slug, schema):
                daily: list[tuple[str, Callable[[], object]]] = [
                    ("compliance_digest", permits.run_daily_compliance_digest),
                    ("sla_escalation_digest", sla.run_sla_escalation_digest),
                    ("late_fees_and_delinquency", payments.run_daily_late_fees_and_delinquency),
                    ("recurring_renewals", lambda: permits.run_recurring_renewals(days_ahead=60, send_emails=True)),
                    ("scheduled_offsite_backup", backup.run_scheduled_offsite_backup),
                    ("retention_policies", backup.run_retention_policies),
                    *_module_jobs("daily"),
                ]
                for label, fn in daily:
                    # Checked before the run is claimed, so a job not started now is run later.
                    if should_stop():
                        return
                    try:
                        if job_runs.claim_daily_run(label):
                            fn()
                    except Exception as exc:
                        logger.exception("Daily job %s failed for tenant %s", label, slug)
                        job_runs.record_failure(label, f"{type(exc).__name__}: {exc}")


class BackgroundWork:
    """The loops one process runs, from ``start()`` to ``stop()``."""

    def __init__(self, *, jobs: bool, send_messages: bool, is_worker: bool = False, log_metrics: bool = True) -> None:
        self.jobs, self.send_messages = jobs, send_messages
        self.is_worker, self.log_metrics = is_worker, log_metrics
        self._stopping = asyncio.Event()
        self._tasks: list[asyncio.Task] = []

    def _left_to_a_worker(self, heartbeat: str) -> bool:
        return not self.is_worker and worker_is_running(heartbeat)

    def publish(self) -> None:
        if not self._left_to_a_worker(JOBS_HEARTBEAT):
            run_scheduled_publishing_for_all_tenants(self._stopping.is_set)

    def make_packets(self) -> None:
        if not self._left_to_a_worker(JOBS_HEARTBEAT):
            make_waiting_packets_for_all_tenants(self._stopping.is_set)

    def daily(self) -> None:
        if not self._left_to_a_worker(JOBS_HEARTBEAT):
            run_daily_jobs_for_all_tenants(self._stopping.is_set)

    def record_metrics(self) -> None:
        # Request numbers belong to the web server; the counts over every city to whoever runs the jobs.
        metrics.log_snapshot(requests=not self.is_worker, cities=not self._left_to_a_worker(JOBS_HEARTBEAT))

    def may_send(self) -> bool:
        return not self._left_to_a_worker(OUTBOX_HEARTBEAT)

    def beat(self) -> None:
        if self.jobs:
            job_runs.record_heartbeat(JOBS_HEARTBEAT)
        if self.send_messages:
            job_runs.record_heartbeat(OUTBOX_HEARTBEAT)

    async def _every(self, seconds: float, work: Callable[[], None], failure: str) -> None:
        while not self._stopping.is_set():
            with suppress(TimeoutError):
                await asyncio.wait_for(self._stopping.wait(), seconds)
            if self._stopping.is_set():
                return
            try:
                await run_in_threadpool(work)
            except Exception:
                logger.exception(failure)

    def start(self) -> None:
        loops: list[tuple[float, Callable[[], None], str]] = []
        if self.jobs:
            # Each job runs at most once a day; checking often means a restart cannot skip one.
            loops.append((DAILY_JOB_CHECK_SECONDS, self.daily, "Daily digest loop failed"))
            loops.append((PUBLISH_CHECK_SECONDS, self.publish, "Scheduled publish loop failed"))
            loops.append((PACKET_CHECK_SECONDS, self.make_packets, "Making agenda packets failed"))
        if self.log_metrics:
            loops.append((metrics.LOG_SECONDS, self.record_metrics, "Recording metrics failed"))
        self._tasks = [asyncio.create_task(self._every(*loop)) for loop in loops]
        if self.send_messages:
            outbox.start_dispatcher(self.may_send)

    async def stop(self) -> None:
        """Start nothing new, and wait for the job and the message in progress."""
        self._stopping.set()
        await asyncio.gather(*self._tasks)
        self._tasks = []
        await run_in_threadpool(outbox.stop_dispatcher)
