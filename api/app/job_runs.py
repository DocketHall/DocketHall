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

"""Remembers when each daily job last ran, so a restart neither skips nor repeats it."""

import logging

from .db import pool, raw_connection
from .locks import AdvisoryLock
from . import migrations

logger = logging.getLogger(__name__)

# Slightly under a day, so a job checked every few minutes does not drift later each day.
DAILY_INTERVAL_MINUTES = 23 * 60 + 45

SCHEMA = """
CREATE TABLE IF NOT EXISTS core_job_runs (
    job_key      TEXT PRIMARY KEY,
    last_run_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_error   TEXT NOT NULL DEFAULT ''
);
"""

TABLES = """
CREATE TABLE core_job_runs (
    job_key     TEXT PRIMARY KEY,
    last_run_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_error  TEXT NOT NULL DEFAULT ''
);
"""


def bootstrap() -> None:
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AUDIT_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)


def claim_daily_run(job_key: str) -> bool:
    """Record a run now and return True if this job has not run in the last day.

    The run is recorded before the work starts, so a job that crashes the process is not
    retried in a loop.
    """
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO core_job_runs (job_key) VALUES (%s) "
            "ON CONFLICT (job_key) DO UPDATE SET last_run_at = now(), last_error = '' "
            "WHERE core_job_runs.last_run_at <= now() - make_interval(mins => %s) "
            "RETURNING job_key",
            (job_key, DAILY_INTERVAL_MINUTES),
        ).fetchone()
    return row is not None


def record_failure(job_key: str, error: str) -> None:
    try:
        with pool.connection() as conn:
            conn.execute(
                "UPDATE core_job_runs SET last_error = %s WHERE job_key = %s", (error[:500], job_key)
            )
    except Exception:
        logger.warning("Could not record the failure of daily job %s", job_key, exc_info=True)


def record_heartbeat(key: str) -> None:
    """Note that a worker is alive. Kept once for the whole server, not for each city."""
    with raw_connection() as conn:
        conn.execute(
            "INSERT INTO core_job_runs (job_key) VALUES (%s) ON CONFLICT (job_key) DO UPDATE SET last_run_at = now()",
            (key,),
        )


def seen_within(key: str, seconds: int) -> bool:
    with raw_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM core_job_runs WHERE job_key = %s AND last_run_at > now() - make_interval(secs => %s)",
            (key, seconds),
        ).fetchone()
    return row is not None
