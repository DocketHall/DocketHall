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

"""Sends a conversation to the reader as it happens, in a thread of its own, to only so many readers at once."""

import json
import logging
import queue
import threading
import time
from collections import Counter
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ..tenancy import get_current_tenant_schema, get_current_tenant_slug, tenant_context
from .conversation import run_command
from .providers import asked_from

logger = logging.getLogger(__name__)

PUBLIC_BUSY = "The assistant is not available right now. Please try again later, or contact City Hall."


class Places:
    """How many conversations run at once. One city gets only some of the places, so that it cannot keep the others out."""

    def __init__(self, total: int, a_city: int) -> None:
        self.total = total
        self.a_city = a_city
        self._lock = threading.Lock()
        self._taken: Counter[str] = Counter()

    def take(self) -> Callable[[], None] | None:
        """Take a place for the current city. Returns what gives it back, or None when there is none."""
        city = get_current_tenant_slug()
        with self._lock:
            if self._taken.total() >= self.total or self._taken[city] >= self.a_city:
                return None
            self._taken[city] += 1

        def give_back() -> None:
            with self._lock:
                self._taken[city] -= 1
                if not self._taken[city]:
                    del self._taken[city]

        return give_back


# Residents and staff have separate places, so neither can keep the other out.
# Each open answer also holds one of the server's 40 request threads (`_Events.as_sent`), so there cannot be many more.
PUBLIC_PLACES = Places(12, a_city=3)
STAFF_PLACES = Places(16, a_city=8)
MAX_WAITING_EVENTS = 256
_EXECUTOR = ThreadPoolExecutor(max_workers=PUBLIC_PLACES.total + STAFF_PLACES.total, thread_name_prefix="ai-stream")


class _Events:
    """What is on its way to the reader. Whoever adds to it waits while it is full."""

    def __init__(self) -> None:
        self.waiting: queue.SimpleQueue[tuple[str, dict] | None] = queue.SimpleQueue()
        # Counted apart from the queue, so that there is always room for the end.
        self.room = threading.Semaphore(MAX_WAITING_EVENTS)
        self.reader_left = threading.Event()

    def send(self, name: str, data: dict) -> None:
        deadline = time.monotonic() + 60.0
        while not self.reader_left.is_set():
            if self.room.acquire(timeout=0.5):
                self.waiting.put((name, data))
                return
            if time.monotonic() >= deadline:
                self.reader_left.set()
                raise TimeoutError("AI SSE stream consumer stalled")

    def end(self) -> None:
        self.waiting.put(None)

    async def as_sent(self) -> AsyncIterator[str]:
        try:
            while (event := await run_in_threadpool(self.waiting.get)) is not None:
                self.room.release()
                name, data = event
                yield f"event: {name}\ndata: {json.dumps(data)}\n\n"
        finally:
            self.reader_left.set()


def _converse(events: _Events, city: tuple[str, str], asked: tuple, *, public_mode: bool) -> None:
    try:
        with tenant_context(*city):
            answer = run_command(*asked, public_mode=public_mode, on_event=events.send, cancel_event=events.reader_left)
        events.send("done", answer)
    except HTTPException as exc:
        # The full message names the city's spending limit, which is for staff.
        detail = PUBLIC_BUSY if public_mode and exc.status_code == 429 else exc.detail
        events.send("error", {"detail": detail, "status_code": exc.status_code})
    except Exception:
        logger.exception("AI streaming request failed (public_mode=%s)", public_mode)
        events.send("error", {"detail": "AI request failed", "status_code": 500})


def stream_answer(
    prompt: str, history: list[dict], user: dict, page_context: dict | None, *, public_mode: bool = False, address: str = ""
) -> StreamingResponse:
    """The answer as it is written. ``address`` is where a resident's question came from; see ``ADDRESS_BUDGET_SHARE``."""
    give_back = (PUBLIC_PLACES if public_mode else STAFF_PLACES).take()
    if not give_back:
        raise HTTPException(status_code=429, detail="Too many concurrent AI streams. Please try again shortly.")

    events = _Events()
    city = (get_current_tenant_slug(), get_current_tenant_schema())

    def work() -> None:
        try:
            with asked_from(address):
                _converse(events, city, (prompt, history, user, page_context), public_mode=public_mode)
        finally:
            events.end()
            give_back()

    try:
        _EXECUTOR.submit(work)
    except Exception:
        give_back()
        raise
    return StreamingResponse(
        events.as_sent(),
        media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store, no-cache", "X-Accel-Buffering": "no"},
    )
