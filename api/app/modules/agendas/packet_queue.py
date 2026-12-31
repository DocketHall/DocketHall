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

"""Published agendas whose PDFs have yet to be made. One is made at a time, and tried again if it fails.

The place in the queue is saved together with publishing, so a restart does not lose it. An agenda leaves the
queue when its PDFs are stored. One that keeps failing stays, for the staff bell to report. The table is left
out of backups: a packet that is missing is made when somebody opens it.
"""

from collections.abc import Callable
from datetime import timedelta
import logging

from fastapi import HTTPException

from ...db import pool
from ...processes.render_limits import RenderFailed
from ...db.rows import Conn, Row

logger = logging.getLogger(__name__)

# The wait after each failed attempt. A packet is given up on after one more attempt than this.
_BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2))
MAX_ATTEMPTS = len(_BACKOFF) + 1
# After this long, a packet that was being made when the server stopped is started again.
_LEASE = timedelta(minutes=15)
_BUSY_WAIT = timedelta(seconds=30)


def add(conn: Conn, agenda_id: int) -> None:
    """Queue an agenda, on the connection that publishes it. One already in the queue starts afresh."""
    conn.execute(
        "INSERT INTO agenda_packet_queue (agenda_id) VALUES (%s) ON CONFLICT (agenda_id) DO UPDATE "
        "SET queued_at = clock_timestamp(), next_attempt_at = now(), attempts = 0, last_error = ''",
        (agenda_id,),
    )


def _claim() -> Row | None:
    # The attempt is counted before it starts, so a packet that stops the server is not tried for ever.
    with pool.connection() as conn:
        return conn.execute(
            "UPDATE agenda_packet_queue SET attempts = attempts + 1, next_attempt_at = now() + %s "
            "WHERE agenda_id = (SELECT agenda_id FROM agenda_packet_queue WHERE next_attempt_at <= now() AND attempts < %s "
            "ORDER BY next_attempt_at, agenda_id LIMIT 1 FOR UPDATE SKIP LOCKED) "
            "RETURNING agenda_id, queued_at, attempts",
            (_LEASE, MAX_ATTEMPTS),
        ).fetchone()


def make_waiting(make: Callable[[int], None], should_stop: Callable[[], bool] = lambda: False) -> int:
    """Make this city's waiting packets with ``make(agenda_id)``, one after another. Returns how many were made."""
    made = 0
    while not should_stop() and (job := _claim()):
        agenda_id, attempts = job["agenda_id"], job["attempts"]
        # `queued_at` guards an agenda that was published again in the meantime.
        this_job = (agenda_id, job["queued_at"])
        try:
            make(agenda_id)
        except Exception as exc:
            busy = isinstance(exc, HTTPException) and exc.status_code == 503 and not isinstance(exc.__cause__, RenderFailed)
            if not busy:
                logger.warning("The PDFs of agenda %s failed, attempt %s", agenda_id, attempts, exc_info=True)
            # No wait after the last try, so that staff are told now.
            later = _BACKOFF[attempts - 1] if attempts < MAX_ATTEMPTS else timedelta(0)
            wait = _BUSY_WAIT if busy else later
            with pool.connection() as conn:
                conn.execute(
                    "UPDATE agenda_packet_queue SET next_attempt_at = now() + %s, attempts = attempts - %s, last_error = %s "
                    "WHERE agenda_id = %s AND queued_at = %s",
                    (wait, int(busy), str(exc.__cause__ or exc)[:300], *this_job),
                )
        else:
            made += 1
            with pool.connection() as conn:
                conn.execute("DELETE FROM agenda_packet_queue WHERE agenda_id = %s AND queued_at = %s", this_job)
    return made


def made_after_all(agenda_id: int) -> None:
    """Somebody opened a packet that was given up on, and this time it worked."""
    with pool.connection() as conn:
        conn.execute("DELETE FROM agenda_packet_queue WHERE agenda_id = %s AND attempts >= %s", (agenda_id, MAX_ATTEMPTS))
