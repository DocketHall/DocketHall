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

"""Removing what a file says about who made it: the camera and place of a photo, the author of a document.

Use ``without_private_details`` for anything a resident sends that other people may later open.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
import logging
import os
import subprocess
import sys
import threading

from fastapi import HTTPException

from .child_process import TooMuchOutput, run_limited
from .images import strip_image_metadata
from .tenancy import get_current_tenant_slug

logger = logging.getLogger(__name__)

PICTURES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic"})

_WORKER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "document_privacy_worker.py")
_WORKER_SLOTS = threading.BoundedSemaphore(3)
# One city never holds every slot, so that files made to be slow keep only their own city waiting.
_SLOTS_OF_A_CITY = 2
_CITY_SLOTS: dict[str, threading.BoundedSemaphore] = {}
_TIMEOUT_SECONDS = 30
_MEMORY_BYTES = 512 * 1024 * 1024
_MAX_OUTPUT_BYTES = 50 * 1024 * 1024  # twice the largest file taken: one that is written again can grow
_PASSWORD_NEEDED = 3  # the exit code document_privacy_worker.py uses for it

_HEIC = (
    "HEIC photos can hold the place where they were taken, and it cannot be removed here. Send the photo as a JPEG "
    "instead: on an iPhone, choose it from your photo library, or take a screenshot of it and send that."
)
_OLD_OFFICE = (
    "Files in the older .doc and .xls formats can hold the names of the people who worked on them, and these cannot be "
    "removed here. Save the file as a PDF, .docx or .xlsx and send that instead."
)
_LOCKED_PDF = "This PDF is protected with a password. Save a copy without the password and send that instead."
_UNREADABLE = (
    "Private details, such as the author's name, could not be removed from this file. "
    "Print it to a new PDF, or send a photo or screenshot of it instead."
)


@contextmanager
def _slot() -> Iterator[None]:
    """A turn to run the worker, waited for a while."""
    city = _CITY_SLOTS.setdefault(get_current_tenant_slug() or "default", threading.BoundedSemaphore(_SLOTS_OF_A_CITY))
    with ExitStack() as held:
        for slots in (city, _WORKER_SLOTS):
            if not slots.acquire(timeout=_TIMEOUT_SECONDS):
                raise HTTPException(status_code=503, detail="Too many files are being added. Please try again shortly.")
            held.callback(slots.release)
        yield


def _in_worker(kind: str, raw: bytes, title: str = "") -> bytes:
    """Rewrite the file in a separate process with time and memory limits, so a damaged or oversized one
    cannot hold up the server.
    """
    try:
        with _slot():
            proc = run_limited(
                [
                    sys.executable, "-I", "-B", _WORKER_PATH, str(_TIMEOUT_SECONDS), str(_MEMORY_BYTES), kind,
                    title.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")[:200],
                ],
                raw,
                seconds=_TIMEOUT_SECONDS,
                most_bytes=_MAX_OUTPUT_BYTES,
                env={k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH", "LANG") if k in os.environ},
            )
    except (subprocess.TimeoutExpired, TooMuchOutput) as exc:
        logger.warning("Removing private details from a file stopped: %s", type(exc).__name__)
        raise HTTPException(status_code=400, detail=_UNREADABLE) from exc
    if proc.returncode == _PASSWORD_NEEDED:
        raise HTTPException(status_code=400, detail=_LOCKED_PDF)
    if proc.returncode != 0 or not proc.stdout:
        logger.warning(
            "Private details could not be removed from a file (exit %s): %s",
            proc.returncode, proc.stderr[-500:].decode("utf-8", "replace"),
        )
        raise HTTPException(status_code=400, detail=_UNREADABLE)
    return proc.stdout


def without_private_details(filename: str, raw: bytes) -> bytes:
    """The file without its private details. Call ``validate_document_upload`` first.

    A file they cannot be removed from is refused with a message that says what to send instead.
    """
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".heic":
        raise HTTPException(status_code=400, detail=_HEIC)
    if ext in PICTURES:
        try:
            return strip_image_metadata(raw, ext, strict=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if ext in (".doc", ".xls"):
        raise HTTPException(status_code=400, detail=_OLD_OFFICE)
    if ext == ".pdf":
        # The title comes from the file's name, which travels with the file already. Its own title may name a person.
        stem = os.path.splitext(os.path.basename(filename))[0]
        return _in_worker("pdf", raw, " ".join(stem.replace("_", " ").split()))
    if ext in (".docx", ".xlsx"):
        return _in_worker("office", raw)
    return raw
