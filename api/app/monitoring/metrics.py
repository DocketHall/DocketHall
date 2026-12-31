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

"""Basic numbers, written to the log every few minutes: request times, failed jobs, waiting
messages and database pool use. Request and pool numbers cover the process that writes the line.
"""
from dataclasses import dataclass, replace
import json
import logging
import threading

from ..db import pool
from .. import tenancy
from ..db.rows import returned_row

LOG_SECONDS = 300

logger = logging.getLogger(__name__)
# The app's loggers are otherwise left at WARNING, which would drop these lines.
logger.setLevel(logging.INFO)


@dataclass
class _Requests:
    count: int = 0
    server_errors: int = 0
    total_ms: float = 0.0
    max_ms: float = 0.0
    over_1s: int = 0


_lock = threading.Lock()
_requests = _Requests()


def record_request(duration_ms: float, status_code: int) -> None:
    with _lock:
        _requests.count += 1
        _requests.server_errors += status_code >= 500
        _requests.total_ms += duration_ms
        _requests.max_ms = max(_requests.max_ms, duration_ms)
        _requests.over_1s += duration_ms > 1000


def take_requests() -> dict:
    """The request numbers since the last call, which starts them again."""
    global _requests
    with _lock:
        taken, _requests = replace(_requests), _Requests()
    return {
        "count": taken.count,
        "server_errors": taken.server_errors,
        "avg_ms": round(taken.total_ms / taken.count, 1) if taken.count else 0.0,
        "max_ms": taken.max_ms,
        "over_1s": taken.over_1s,
    }


def pool_use() -> dict:
    stats = pool.get_stats()
    size, idle = stats.get("pool_size", 0), stats.get("pool_available", 0)
    return {
        "size": size,
        "in_use": size - idle,
        "max": stats.get("pool_max", 0),
        "requests_waiting": stats.get("requests_waiting", 0),
    }


def _city_numbers() -> dict:
    """Failed jobs and unsent messages, added up over every city that can be read."""
    totals = {"failed_jobs": 0, "messages_waiting": 0, "messages_failed": 0}
    not_counted = 0
    for slug, schema in tenancy.all_cities():
        try:
            with tenancy.tenant_context(slug, schema), pool.connection() as conn:
                row = returned_row(conn.execute(
                    "SELECT (SELECT count(*) FROM core_job_runs WHERE last_error <> ''), "
                    "count(*) FILTER (WHERE status = 'pending'), count(*) FILTER (WHERE status = 'failed') "
                    "FROM core_outbox"
                ))
        except Exception:
            logger.warning("Could not count failed jobs and waiting messages for tenant %s", slug, exc_info=True)
            not_counted += 1
            continue
        for key, value in zip(totals, row, strict=True):
            totals[key] += value
    return {**totals, "cities_not_counted": not_counted} if not_counted else totals


def log_snapshot(*, requests: bool = True, cities: bool = True) -> None:
    """``requests`` is for the web server; ``cities`` for the one process that counts over all of them."""
    numbers: dict = {"db_pool": pool_use()}
    if requests:
        numbers["requests"] = take_requests()
    try:
        if cities:
            numbers.update(_city_numbers())
    except Exception:
        logger.warning("Could not list the cities to count failed jobs and waiting messages", exc_info=True)
    if not logger.handlers and not logging.getLogger().handlers:
        logger.addHandler(logging.StreamHandler())
    logger.info("metrics %s", json.dumps(numbers))
