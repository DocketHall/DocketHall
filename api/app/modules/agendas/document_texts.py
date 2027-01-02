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
"""Reads the PDFs attached to agenda items in the background, so that a search finds their words.

Nothing queues a file: one without its text is looked for, which also finds files from before this, copies, replaced
files and, after a restore, all of them, as the table is not in backups. Long scans are read in parts (scan_queue.py).
"""
from __future__ import annotations

from collections.abc import Callable
import logging

from ...db import pool
from ...db.rows import Row
from ...registry import is_module_enabled
from ...storage import AGENDA_ARCHIVE
from .scan_queue import LEASE, MAX_ATTEMPTS, WAIT, read_part

logger = logging.getLogger(__name__)


def _claim() -> Row | None:
    """The newest attachment that was not read, or was replaced since. The attempt is counted before it starts."""
    with pool.connection() as conn:
        return conn.execute(
            "INSERT INTO agenda_document_texts AS t (document_id, object_key, attempts, next_attempt_at) "
            "SELECT d.id, d.object_key, 1, now() + %(lease)s FROM agenda_documents d "
            "LEFT JOIN agenda_document_texts was ON was.document_id = d.id "
            "WHERE LOWER(d.filename) LIKE '%%.pdf' AND d.object_key <> '' "
            "AND (was.document_id IS NULL OR was.object_key <> d.object_key OR was.next_attempt_at <= now()) "
            "ORDER BY d.id DESC LIMIT 1 FOR UPDATE OF d SKIP LOCKED "
            "ON CONFLICT (document_id) DO UPDATE SET object_key = EXCLUDED.object_key, next_attempt_at = EXCLUDED.next_attempt_at, "
            "  attempts = CASE WHEN t.object_key = EXCLUDED.object_key THEN t.attempts + 1 ELSE 1 END, "
            "  pages_left = CASE WHEN t.object_key = EXCLUDED.object_key THEN t.pages_left ELSE '{}' END, "
            "  text = CASE WHEN t.object_key = EXCLUDED.object_key THEN t.text ELSE '' END "
            "RETURNING document_id, object_key, text, pages_left, attempts",
            {"lease": LEASE},
        ).fetchone()


# Each of these changes a row only while the file is still the one that was read.


def _finish(job: Row, text: str) -> None:
    with pool.connection() as conn:
        conn.execute(
            "UPDATE agenda_document_texts SET text = %s, next_attempt_at = NULL WHERE document_id = %s AND object_key = %s",
            (text, job["document_id"], job["object_key"]),
        )


def _go_on_with(job: Row, text: str, pages: list[int]) -> None:
    """Keep what was read, and read these pages in the next turn."""
    with pool.connection() as conn:
        conn.execute(
            "UPDATE agenda_document_texts SET text = %s, pages_left = %s, attempts = 0, next_attempt_at = now() "
            "WHERE document_id = %s AND object_key = %s",
            (text, pages, job["document_id"], job["object_key"]),
        )


def _try_later(job: Row, text: str) -> None:
    with pool.connection() as conn:
        conn.execute(
            "UPDATE agenda_document_texts SET text = %s, next_attempt_at = CASE WHEN attempts < %s THEN now() + %s END "
            "WHERE document_id = %s AND object_key = %s",
            (text, MAX_ATTEMPTS, WAIT, job["document_id"], job["object_key"]),
        )


def read_next_document(should_stop: Callable[[], bool] = lambda: False) -> int:
    """Read one attachment of this city. Returns how many were read."""
    if not is_module_enabled("agendas") or should_stop() or not (job := _claim()):
        return 0
    if job["attempts"] > MAX_ATTEMPTS:  # each attempt before this one stopped the server
        _finish(job, job["text"])
        return 0
    try:
        part = read_part(job["object_key"], AGENDA_ARCHIVE.max_bytes, job["pages_left"])
    except Exception:
        logger.warning("Attachment %s could not be read, attempt %s", job["document_id"], job["attempts"], exc_info=True)
        _try_later(job, job["text"])
        return 0
    text = part.text_with(job["text"])
    if part.goes_on:
        _go_on_with(job, text, part.unread)
    elif part.was_busy and job["attempts"] < MAX_ATTEMPTS:
        _try_later(job, text)
    else:
        _finish(job, text)
    return 1
