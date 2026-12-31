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

"""Notices code that asks for a second database connection while it holds one. See ``db.pool.reading``."""

from collections.abc import Iterator
from contextlib import contextmanager
import asyncio
import sys
import threading

from tests.support.paths import REPO

APP = str(REPO / "api" / "app")
nested: list[str] = []
on_the_event_loop: list[str] = []
_mine = threading.local()


def holds_a_connection() -> bool:
    """Whether the code that asks, in this thread, is holding a connection."""
    return bool(_mine.__dict__.get("lines"))


def _app_line() -> str:
    """The line of the app that asked, or '' when a test did."""
    frame = sys._getframe(2)
    while frame and (frame.f_code.co_filename.endswith(("/app/db/__init__.py", "/contextlib.py"))):
        frame = frame.f_back
    name = frame.f_code.co_filename if frame else ""
    return f"{name.removeprefix(APP)}:{frame.f_lineno}" if name.startswith(APP) else ""


def _runs_the_event_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def watch_connections() -> None:
    """Every connection of the pool is taken here, for a city (``pool``) or for the whole server (``raw_connection``)."""
    from app.db import _raw_pool

    check_out = _raw_pool.connection

    @contextmanager
    def watched(timeout: float | None = None) -> Iterator:
        holding = _mine.__dict__.setdefault("lines", [])
        line = _app_line()
        if line and _runs_the_event_loop():
            on_the_event_loop.append(line)
        if line and any(holding):
            nested.append(f"{line} wants a connection while {next(filter(None, reversed(holding)))} holds one")
        holding.append(line)
        try:
            with check_out(timeout) as conn:
                yield conn
        finally:
            holding.pop()

    _raw_pool.connection = watched
