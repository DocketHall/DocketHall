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

"""Limits on generating PDFs: how many run at once, one run per document, and a pause after a failure."""
from collections.abc import Callable
from concurrent.futures import Future, TimeoutError as FutureTimeoutError
import logging
import threading
import time

from fastapi import HTTPException

logger = logging.getLogger(__name__)

_WAIT_SECONDS = 30
_FIRST_PAUSE_SECONDS = 60
_LONGEST_PAUSE_SECONDS = 3600
_MAX_FAILURES_KEPT = 500


class RenderFailed(Exception):
    """The document could not be made, and trying again at once would fail too."""


def _busy(detail: str, retry_after: float) -> HTTPException:
    return HTTPException(status_code=503, detail=detail, headers={"Retry-After": str(max(1, int(retry_after)))})


class RenderGate:
    """Runs PDF renders for a whole server process.

    ``slots`` renders run at once, of which public requests may use ``public_slots``. Requests for a document
    that is already being made wait for that result, and at most ``max_waiting`` requests wait at any time, so
    a slow document cannot tie up every request thread.
    """

    def __init__(self, slots: int = 3, public_slots: int = 2, max_waiting: int = 10) -> None:
        self._slots = threading.BoundedSemaphore(slots)
        self._public_slots = threading.BoundedSemaphore(public_slots)
        self._waiting = threading.BoundedSemaphore(max_waiting)
        self._lock = threading.Lock()
        self._running: dict[str, Future] = {}
        self._failures: dict[str, tuple[int, float]] = {}  # key: (failures in a row, time of the next try)

    def run(self, key: str, render: Callable[[], bytes], *, public: bool = False) -> bytes:
        """Return ``render()``. ``key`` must name the tenant, the document, and its exact content."""
        with self._lock:
            running = self._running.get(key)
            if running is None:
                retry_in = self._failures.get(key, (0, 0.0))[1] - time.monotonic()
                if public and retry_in > 0:
                    raise _busy("This PDF could not be created. Please try again later.", retry_in)
                mine: Future = Future()
                self._running[key] = mine
        if running is not None:
            return self._wait_for(running)
        try:
            result = self._render_in_slot(key, render, public)
        except BaseException as exc:
            with self._lock:
                self._running.pop(key, None)
            mine.set_exception(exc)
            raise
        with self._lock:
            self._running.pop(key, None)
        mine.set_result(result)
        return result

    def _wait_for(self, running: Future) -> bytes:
        if not self._waiting.acquire(blocking=False):
            raise _busy("This PDF is still being created. Please try again shortly.", 10)
        try:
            return running.result(timeout=_WAIT_SECONDS)
        except FutureTimeoutError as exc:
            raise _busy("This PDF is still being created. Please try again shortly.", 10) from exc
        finally:
            self._waiting.release()

    def _acquire(self, slots: threading.BoundedSemaphore) -> None:
        if slots.acquire(blocking=False):
            return
        if not self._waiting.acquire(blocking=False):
            raise _busy("Too many PDFs are being created. Please try again shortly.", 10)
        try:
            if not slots.acquire(timeout=_WAIT_SECONDS):
                raise _busy("Too many PDFs are being created. Please try again shortly.", 10)
        finally:
            self._waiting.release()

    def _render_in_slot(self, key: str, render: Callable[[], bytes], public: bool) -> bytes:
        if public:
            self._acquire(self._public_slots)
        try:
            self._acquire(self._slots)
            try:
                result = render()
            except HTTPException as exc:
                if exc.status_code != 503:  # Busy is not broken.
                    self._note_failure(key)
                raise
            except RenderFailed as exc:
                self._note_failure(key)
                raise _busy("This PDF could not be created. Please try again later.", _FIRST_PAUSE_SECONDS) from exc
            except Exception:
                self._note_failure(key)
                raise
            finally:
                self._slots.release()
        finally:
            if public:
                self._public_slots.release()
        with self._lock:
            self._failures.pop(key, None)
        return result

    def _note_failure(self, key: str) -> None:
        with self._lock:
            count = self._failures.pop(key, (0, 0.0))[0] + 1
            pause = min(_FIRST_PAUSE_SECONDS * 2 ** min(count - 1, 10), _LONGEST_PAUSE_SECONDS)
            if len(self._failures) >= _MAX_FAILURES_KEPT:
                self._failures.pop(next(iter(self._failures)))
            self._failures[key] = (count, time.monotonic() + pause)
        logger.warning("PDF render failed (count: %d) for %s; public requests pause for %ds", count, key, pause)


render_gate = RenderGate()
