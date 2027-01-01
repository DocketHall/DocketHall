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
"""Work on a PDF that somebody sent, in a separate process with time and memory limits.

A damaged or hostile document then ends that one job, and not the web server.
"""
from collections.abc import Iterable
import json
import logging
import math
from pathlib import Path
import subprocess
import sys
import threading
from typing import Any

from .child_process import TooMuchOutput, minimal_env, run_limited
from ..text.untrusted_text import storable

logger = logging.getLogger(__name__)

WORKER = "app.pdf.document_worker"

# Room for a real scan of 1,000 pages; see also the limits on OCR in ocr.py.
JOB_SECONDS = 120
_COUNT_SECONDS = 30
_MEMORY_BYTES = 1024 * 1024 * 1024
_ANSWER_BYTES = 100 * 1024 * 1024  # the largest PDF any upload accepts
_LINE_ROOM_BYTES = 1000  # the worker keeps to the limit itself, and says so in a short line of its own
_COUNT_BATCH_BYTES = 50 * 1024 * 1024

_WAIT_SECONDS = 60
_slots = threading.BoundedSemaphore(2)

_LIMIT_DETAIL = (
    "This PDF could not be read because it is too complex or damaged. "
    "Export it again from the original document and retry."
)


class PdfJobError(ValueError):
    """The job was stopped or not started. The message is for the person who sent the PDF."""

    def __init__(self, detail: str, status_code: int = 422) -> None:
        super().__init__(detail)
        self.status_code = status_code


class UnreadablePdfError(Exception):
    """The file is damaged, or is not a PDF."""


def _run(
    worker: str, job: str, data: bytes, seconds: float, options: dict[str, Any], most_bytes: int
) -> subprocess.CompletedProcess[bytes]:
    try:
        return run_limited(
            [sys.executable, "-B", "-m", worker, str(math.ceil(seconds)), str(_MEMORY_BYTES), str(most_bytes)],
            b"".join((json.dumps({"job": job, "options": options}).encode("ascii"), b"\n", data)),
            seconds=seconds,
            most_bytes=most_bytes + _LINE_ROOM_BYTES,
            cwd=Path(__file__).parents[2],
            env=minimal_env(),
        )
    except (subprocess.TimeoutExpired, TooMuchOutput) as exc:
        logger.warning("PDF job %s stopped: %s", job, type(exc).__name__)
        raise PdfJobError(_LIMIT_DETAIL) from exc


def run_job(
    worker: str, job: str, data: bytes = b"", *, seconds: float | None = None, wait_for_slot: bool = True,
    most_bytes: int | None = None, **options: Any
) -> tuple[Any, bytes]:
    """Do one job of a worker module: its answer, with text that can be saved, and the file it made if any. ``options`` must be plain JSON values.
    ``most_bytes`` is the most to send and the most to get back, when it is not the usual limit.

    Raises ``PdfJobError`` when it was stopped by a limit, ``UnreadablePdfError`` when the file cannot be read,
    and ``ValueError`` when the document breaks a rule. Only a caller that holds an OCR slot may skip the wait.
    """
    if wait_for_slot and not _slots.acquire(timeout=_WAIT_SECONDS):
        raise PdfJobError("The server is busy with other PDFs. Please try again shortly.", 503)
    try:
        proc = _run(worker, job, data, seconds or JOB_SECONDS, options, most_bytes or _ANSWER_BYTES)
    finally:
        if wait_for_slot:
            _slots.release()
    line, _, made = proc.stdout.partition(b"\n")
    try:
        answer = json.loads(line) if proc.returncode == 0 else {}
    except ValueError:
        answer = {}
    if proc.stderr:
        logger.warning("PDF job %s: %s", job, proc.stderr[-2000:].decode("utf-8", "replace"))
    if "refused" in answer:
        raise ValueError(answer["refused"])
    if "unreadable" in answer:
        raise UnreadablePdfError("The PDF could not be read")
    if "result" not in answer:
        logger.warning("PDF job %s failed (exit %s)", job, proc.returncode)
        raise PdfJobError(_LIMIT_DETAIL)
    return storable(answer["result"]), made


def opens_as_pdf(data: bytes) -> bool:
    """Whether a PDF that somebody sent can be opened. Raises ``PdfJobError`` when that could not be found out."""
    try:
        return run_job(WORKER, "readable", data, seconds=_COUNT_SECONDS)[0]
    except UnreadablePdfError:
        return False


def _count_batch(batch: list[bytes]) -> list[int | None]:
    try:
        return run_job(WORKER, "page_counts", b"".join(batch), seconds=_COUNT_SECONDS, sizes=[len(pdf) for pdf in batch])[0]
    except (PdfJobError, UnreadablePdfError):
        logger.warning("Could not count the pages of some PDFs (%d)", len(batch), exc_info=True)
        return [None] * len(batch)


def page_counts(pdfs: Iterable[bytes]) -> list[int | None]:
    """The number of pages in each PDF, or None where it cannot be told."""
    counts: list[int | None] = []
    batch: list[bytes] = []
    for pdf in pdfs:
        if batch and sum(map(len, batch)) + len(pdf) > _COUNT_BATCH_BYTES:
            counts.extend(_count_batch(batch))
            batch = []
        batch.append(pdf)
    return counts + (_count_batch(batch) if batch else [])
