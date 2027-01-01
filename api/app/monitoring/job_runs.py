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

from datetime import date
import logging

from ..db import pool, raw_connection

logger = logging.getLogger(__name__)

# A failed job is tried again on the same day: after half an hour, then after one, then after an hour and a half.
MOST_TRIES_A_DAY = 4
WAIT_MINUTES = 30
# Kept while a job runs, so one that is cut off by a crash counts as failed and is tried again.
NOT_FINISHED = "It did not finish."

TABLES = """
CREATE TABLE core_job_runs (
    job_key     TEXT PRIMARY KEY,
    last_run_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_error  TEXT NOT NULL DEFAULT '',
    run_on      DATE,
    tries       INTEGER NOT NULL DEFAULT 0
);
"""


def claim_daily_run(job_key: str, today: date) -> bool:
    """Record a run on ``today``, the city's date, and return True if the job still has to run on it.

    A job that has finished never runs twice on one date, however often the server starts.
    """
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO core_job_runs AS run (job_key, run_on, tries, last_error) VALUES (%(key)s, %(today)s, 1, %(error)s) "
            "ON CONFLICT (job_key) DO UPDATE SET last_run_at = now(), run_on = EXCLUDED.run_on, last_error = EXCLUDED.last_error, "
            "tries = CASE WHEN run.run_on = EXCLUDED.run_on THEN run.tries + 1 ELSE 1 END "
            "WHERE run.run_on IS NULL OR run.run_on < EXCLUDED.run_on "
            "OR (run.run_on = EXCLUDED.run_on AND run.last_error <> '' AND run.tries < %(most)s "
            "AND run.last_run_at <= now() - make_interval(mins => %(wait)s * run.tries)) "
            "RETURNING job_key",
            {"key": job_key, "today": today, "error": NOT_FINISHED, "most": MOST_TRIES_A_DAY, "wait": WAIT_MINUTES},
        ).fetchone()
    return row is not None


def record_success(job_key: str) -> None:
    with pool.connection() as conn:
        conn.execute("UPDATE core_job_runs SET last_error = '' WHERE job_key = %s", (job_key,))


def record_failure(job_key: str, error: str) -> bool:
    """Keep why the job failed, and say whether that was its last try today."""
    try:
        with pool.connection() as conn:
            row = conn.execute(
                "UPDATE core_job_runs SET last_error = %s WHERE job_key = %s RETURNING tries >= %s AS last_try",
                (error[:500] or NOT_FINISHED, job_key, MOST_TRIES_A_DAY),
            ).fetchone()
            return bool(row and row["last_try"])
    except Exception:
        logger.warning("Could not record the failure of daily job %s", job_key, exc_info=True)
        return False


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
