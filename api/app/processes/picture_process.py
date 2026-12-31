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

"""Opens uploaded pictures in a separate process with time and memory limits.

A small file can unpack to hundreds of megabytes. That then ends the one process, and not the web server.
"""
import logging
import os
import subprocess
import sys
import threading

from fastapi import HTTPException

from .child_process import TooMuchOutput, minimal_env, run_limited
from .picture_worker import REFUSED

logger = logging.getLogger(__name__)

# The largest picture that is opened at all, so that a small file cannot ask for a great deal of memory.
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_DIMENSION = 10_000

_WORKER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "picture_worker.py")
# One at a time: the largest picture allowed takes about half of the server's memory while it is written again.
_TURNS = threading.BoundedSemaphore(1)
_SECONDS = 30
_MEMORY_BYTES = 1024 * 1024 * 1024
_MAX_OUTPUT_BYTES = 100 * 1024 * 1024  # a picture that is written again can grow
_UNREADABLE = "Invalid or unsupported image file"


def _run(job: str, raw: bytes, ext: str = "") -> bytes:
    """What the worker made of the picture. Raises ValueError, with what to tell its sender, when it could not."""
    if not _TURNS.acquire(timeout=_SECONDS):
        raise HTTPException(status_code=503, detail="Too many pictures are being added. Please try again shortly.")
    try:
        proc = run_limited(
            [
                sys.executable, "-I", "-B", _WORKER_PATH, str(_SECONDS), str(_MEMORY_BYTES), job,
                str(MAX_IMAGE_PIXELS), str(MAX_IMAGE_DIMENSION), ext.lower().lstrip("."),
            ],
            raw,
            seconds=_SECONDS,
            most_bytes=_MAX_OUTPUT_BYTES,
            env=minimal_env(),
        )
    except (subprocess.TimeoutExpired, TooMuchOutput) as exc:
        logger.warning("Opening a picture stopped: %s", type(exc).__name__)
        raise ValueError(_UNREADABLE) from exc
    finally:
        _TURNS.release()
    if proc.returncode == REFUSED:
        raise ValueError(proc.stdout.decode("utf-8", "replace"))
    if proc.returncode != 0:
        logger.warning("A picture could not be opened (exit %s): %s", proc.returncode, proc.stderr[-500:].decode("utf-8", "replace"))
        raise ValueError(_UNREADABLE)
    return proc.stdout


def picture_opens(raw: bytes) -> bool:
    """Whether the whole picture can be read, and is not too large."""
    try:
        _run("check", raw)
    except ValueError:
        return False
    return True


def picture_without_details(raw: bytes, ext: str) -> bytes:
    """The picture without camera, place and comments, the right way up. Raises ValueError for one that cannot be cleaned."""
    return _run("clean", raw, ext)
