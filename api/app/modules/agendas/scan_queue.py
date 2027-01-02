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
"""Reading the words of imported scans, one after another, so that a search finds them.

An import only reads the text that a PDF already has. The PDF then waits here for its scanned pages, which can take
minutes each. A long scan is read in parts, one part each turn, so that other files do not wait for it. The place in the queue is saved with the file, so a restart does not lose it. A file leaves the queue
when it was read, was replaced, or failed too often; the history of the agenda says so then. The table is left out
of backups: after a restore, a scan that was still waiting is found only by its meeting and not by its words.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
import logging

from ...db import pool
from ...db.rows import Conn, Row
from ...pdf.ocr import extract_pdf_document
from ...registry import is_module_enabled
from ...storage import AGENDA_PDF, open_stored_file
from ...text.words import counted
from . import meeting_queries
from .file_names import HEADING, LOOKS_CLOSED, looks_closed
from .helpers import log_agenda_event
from .pages_text import joined, with_pages
from .values import UploadedPdfKind

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 4
_WAIT = timedelta(minutes=10)
# After this long, a scan that was being read when the server stopped is started again.
_LEASE = timedelta(hours=1)


def add(conn: Conn, agenda_id: int, kind: UploadedPdfKind, object_key: str) -> None:
    """Queue a PDF, on the connection that saves it."""
    conn.execute(
        "INSERT INTO agenda_scan_queue (agenda_id, kind, object_key) VALUES (%s, %s, %s) ON CONFLICT (agenda_id, kind) "
        "DO UPDATE SET object_key = EXCLUDED.object_key, next_attempt_at = now(), attempts = 0, pages_left = '{}'",
        (agenda_id, kind, object_key),
    )


def _claim() -> Row | None:
    # The attempt is counted before it starts, so a scan that stops the server is not tried for ever.
    with pool.connection() as conn:
        return conn.execute(
            "UPDATE agenda_scan_queue SET attempts = attempts + 1, next_attempt_at = now() + %s "
            "WHERE (agenda_id, kind) = (SELECT agenda_id, kind FROM agenda_scan_queue WHERE next_attempt_at <= now() "
            "ORDER BY next_attempt_at, agenda_id, kind LIMIT 1 FOR UPDATE SKIP LOCKED) "
            "RETURNING agenda_id, kind, object_key, attempts, pages_left",
            (_LEASE,),
        ).fetchone()


def _read(job: Row) -> bool:
    """Save the words of one PDF, or of its next part. False if OCR had no time for it, so that it is tried again."""
    stored = open_stored_file(job["object_key"], AGENDA_PDF.max_bytes)
    try:
        raw = b"".join(stored.chunks())
    finally:
        stored.close()
    part = job["pages_left"]
    found = extract_pdf_document(raw, ocr_pages=part or None)
    unread = [page for page in found["unread_pages"] if not part or page in part]
    if unread and not found["used_ocr"] and job["attempts"] < MAX_ATTEMPTS:
        return False
    agenda_id, kind = job["agenda_id"], job["kind"]
    with pool.connection() as conn, conn.transaction():
        text = joined(found["pages_text"])
        if part:
            read_now = {page: found["pages_text"][page - 1] for page in part if page not in unread}
            text = with_pages(meeting_queries.uploaded_text(conn, agenda_id, kind), read_now)
        # A file that replaced this one in the meantime keeps its own words.
        saved = found["used_ocr"] and meeting_queries.save_scanned_text(conn, agenda_id, kind, object_key=job["object_key"], text=text)
        # Each part must leave fewer pages than the one before, or the rest cannot be read at all.
        if saved and unread and (not part or len(unread) < len(part)):
            _go_on_with(conn, job, unread)
            return True
        if saved:
            log_agenda_event(conn, agenda_id, "scan_read", note=f"Read the scanned pages of the {kind}")
            if kind == "minutes" and looks_closed(text[:HEADING]):
                log_agenda_event(conn, agenda_id, "scan_read", note=LOOKS_CLOSED)
        if unread:
            pages = counted(len(unread), "page")
            log_agenda_event(conn, agenda_id, "scan_unread", note=f"{pages} of the {kind} could not be read, so a search does not find the words there")
        _done(conn, job)
    return True


def _go_on_with(conn: Conn, job: Row, pages: list[int]) -> None:
    """Keep the place of a scan for its next part, behind the files that wait already."""
    conn.execute(
        "UPDATE agenda_scan_queue SET pages_left = %s, attempts = 0, next_attempt_at = now() "
        "WHERE agenda_id = %s AND kind = %s AND object_key = %s",
        (pages, job["agenda_id"], job["kind"], job["object_key"]),
    )


def _done(conn: Conn, job: Row) -> None:
    conn.execute(
        "DELETE FROM agenda_scan_queue WHERE agenda_id = %s AND kind = %s AND object_key = %s",
        (job["agenda_id"], job["kind"], job["object_key"]),
    )


def _try_later(job: Row) -> None:
    with pool.connection() as conn:
        conn.execute(
            "UPDATE agenda_scan_queue SET next_attempt_at = now() + %s WHERE agenda_id = %s AND kind = %s AND object_key = %s",
            (_WAIT, job["agenda_id"], job["kind"], job["object_key"]),
        )


def _give_up(job: Row) -> None:
    with pool.connection() as conn, conn.transaction():
        _done(conn, job)
        log_agenda_event(conn, job["agenda_id"], "scan_unread", note=f"The {job['kind']} could not be read, so a search does not find the words in it")


def read_next_scan(should_stop: Callable[[], bool] = lambda: False) -> int:
    """Read one waiting scan of this city, and leave the turn to other work, as one can take minutes. Returns how many were read."""
    if not is_module_enabled("agendas") or should_stop() or not (job := _claim()):
        return 0
    last = job["attempts"] >= MAX_ATTEMPTS
    if job["attempts"] > MAX_ATTEMPTS:  # each attempt before this one stopped the server
        _give_up(job)
        return 0
    try:
        if _read(job):
            return 1
    except Exception:
        logger.warning("The %s of agenda %s could not be read, attempt %s", job["kind"], job["agenda_id"], job["attempts"], exc_info=True)
        if last:
            _give_up(job)
            return 0
    _try_later(job)
    return 0
