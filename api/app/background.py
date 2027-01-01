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

"""Work the server does by itself: daily jobs, the modules' own jobs, sending saved messages and metrics.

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

from fastapi.concurrency import run_in_threadpool

from . import backup, registry, sla, tenancy
from .messages import mail, outbox
from .monitoring import job_runs, metrics
from .auth import platform_support, user_queries
from .auth.config import is_demo_mode
from .auth.schema import delete_expired_sessions
from .db import advisory_lock, pool
from .env import settings as env_settings
from .db.locks import AdvisoryLock
from .payments.late_fees import run_daily_late_fees_and_delinquency
from .values.civic_time import city_today

logger = logging.getLogger(__name__)

MINUTE_JOB_SECONDS = 60
QUEUE_JOB_SECONDS = 10
DAILY_JOB_CHECK_SECONDS = 600
HEARTBEAT_SECONDS = 15
# Several missed heartbeats, so a busy worker is not taken for a stopped one.
WORKER_GONE_AFTER_SECONDS = 90

JOBS_HEARTBEAT = "worker_heartbeat:jobs"
OUTBOX_HEARTBEAT = "worker_heartbeat:outbox"


def configured() -> tuple[bool, bool]:
    """Whether this process should run scheduled jobs, and send saved messages. Both are off under test."""
    is_test = env_settings.dockethall_test_pg.strip() == "1"

    def on(setting: bool | None) -> bool:
        return setting is True or (not is_test and setting is not False)

    return on(env_settings.daily_digest_enabled), on(env_settings.outbox_dispatch_enabled)


def worker_is_running(heartbeat: str) -> bool:
    return job_runs.seen_within(heartbeat, WORKER_GONE_AFTER_SECONDS)


def _enabled_modules() -> list[registry.CivicModule]:
    try:
        return registry.get_enabled_modules()
    except Exception:
        # The other jobs must still run.
        logger.exception("Could not read which modules are on, so their jobs were skipped")
        return []


def _daily_module_jobs() -> list[tuple[str, Callable[[], object]]]:
    """The daily jobs of the modules, by the label each run is recorded under.

    A module that is off has its runs recorded too, with nothing done. So switching it on does not start its jobs
    at once, and a failure from before is not counted for ever.
    """
    try:
        on, shown = set(registry.get_enabled_module_ids()), registry.modules_shown()
    except Exception:
        logger.exception("Could not read which modules are on, so their daily jobs were skipped")
        return []
    return [
        (f"{m.id}.{name}", job if m.id in on else lambda: None)
        for m in shown for name, job in m.jobs.daily.items()
    ]


def _in_each_city(work: Callable[[str, Callable[[], bool]], None], should_stop: Callable[[], bool]) -> None:
    for slug, schema in tenancy.all_cities():
        if should_stop():
            return
        try:
            with tenancy.tenant_context(slug, schema):
                work(slug, should_stop)
        except Exception:
            # The other cities' jobs must still run.
            logger.exception("Background jobs could not be run for tenant %s", slug)


def _run_minute_jobs(slug: str, _should_stop: Callable[[], bool]) -> None:
    try:
        backup.retry_failed_removals()
    except Exception:
        logger.exception("Files waiting to be deleted could not be tried again for tenant %s", slug)
    for module in _enabled_modules():
        for name, job in module.jobs.minute.items():
            try:
                job()
            except Exception:
                logger.exception("Job %s.%s failed for tenant %s", module.id, name, slug)


def run_minute_jobs_for_all_tenants(should_stop: Callable[[], bool] = lambda: False) -> None:
    if is_demo_mode():
        return

    with advisory_lock(AdvisoryLock.SCHEDULED_PUBLISH) as acquired:
        if acquired:
            _in_each_city(_run_minute_jobs, should_stop)


def _run_queue_jobs(slug: str, should_stop: Callable[[], bool]) -> None:
    for module in _enabled_modules():
        for name, job in module.jobs.queue.items():
            if should_stop():
                return
            try:
                job(should_stop)
            except Exception:
                logger.exception("Job %s.%s failed for tenant %s", module.id, name, slug)


def run_queue_jobs_for_all_tenants(should_stop: Callable[[], bool] = lambda: False) -> None:
    _in_each_city(_run_queue_jobs, should_stop)


def _forget_expired_sessions() -> None:
    with pool.connection() as conn:
        delete_expired_sessions(conn)


def _tell_admins_of_failure(label: str, error: str) -> None:
    """Nobody looks at the log of a small city."""
    job = label.rpartition(".")[2].replace("_", " ")
    try:
        with pool.connection() as conn:
            mail.send_direct_email(
                user_queries.admin_addresses(conn), f"A nightly job failed: {job}",
                f"DocketHall tried the job \"{job}\" {job_runs.MOST_TRIES_A_DAY} times today and it failed each time. "
                f"It is tried again tomorrow.\n\nThe last error was:\n{error}",
                conn=conn,
            )
    except Exception:
        logger.exception("The administrators could not be told that the daily job %s failed", label)


def _run_daily_jobs(slug: str, should_stop: Callable[[], bool]) -> None:
    today = city_today()
    daily: list[tuple[str, Callable[[], object]]] = [
        ("expired_sessions", _forget_expired_sessions),
        ("sla_escalation_digest", sla.run_sla_escalation_digest),
        # Before the modules' jobs, so that a bill one of them adds today is not charged a late fee today.
        ("late_fees_and_delinquency", run_daily_late_fees_and_delinquency),
        *_daily_module_jobs(),
        # Last, so that the backup has today's work in it and is made before old records are deleted.
        ("scheduled_offsite_backup", backup.run_scheduled_offsite_backup),
        ("retention_policies", backup.run_retention_policies),
    ]
    for label, fn in daily:
        # Checked before the run is claimed, so a job not started now is run later.
        if should_stop():
            return
        try:
            if job_runs.claim_daily_run(label, today):
                fn()
                job_runs.record_success(label)
        except Exception as exc:
            logger.exception("Daily job %s failed for tenant %s", label, slug)
            error = f"{type(exc).__name__}: {exc}"
            if job_runs.record_failure(label, error):
                _tell_admins_of_failure(label, error)


def run_daily_jobs_for_all_tenants(should_stop: Callable[[], bool] = lambda: False) -> None:
    if is_demo_mode():
        return

    with advisory_lock(AdvisoryLock.DAILY_JOBS) as acquired:
        if acquired:
            platform_support.forget_expired_tokens()
            _in_each_city(_run_daily_jobs, should_stop)


class BackgroundWork:
    """The loops one process runs, from ``start()`` to ``stop()``."""

    def __init__(self, *, jobs: bool, send_messages: bool, is_worker: bool = False, log_metrics: bool = True) -> None:
        self.jobs, self.send_messages = jobs, send_messages
        self.is_worker, self.log_metrics = is_worker, log_metrics
        self._stopping = asyncio.Event()
        self._tasks: list[asyncio.Task] = []

    def _left_to_a_worker(self, heartbeat: str) -> bool:
        return not self.is_worker and worker_is_running(heartbeat)

    def every_minute(self) -> None:
        if not self._left_to_a_worker(JOBS_HEARTBEAT):
            run_minute_jobs_for_all_tenants(self._stopping.is_set)

    def work_on_queues(self) -> None:
        if not self._left_to_a_worker(JOBS_HEARTBEAT):
            run_queue_jobs_for_all_tenants(self._stopping.is_set)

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
            # Each job runs once on each date of the city, soon after midnight. Checking often means that a restart
            # cannot skip one, and that one that failed is tried again.
            loops.append((DAILY_JOB_CHECK_SECONDS, self.daily, "Daily digest loop failed"))
            loops.append((MINUTE_JOB_SECONDS, self.every_minute, "Minute job loop failed"))
            loops.append((QUEUE_JOB_SECONDS, self.work_on_queues, "Queue job loop failed"))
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
