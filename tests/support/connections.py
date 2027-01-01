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

"""Notices code that asks for a second database connection while it holds one (see ``db.pool.reading``), and a test that
uses the database without asking for it."""

from collections.abc import Iterator
from contextlib import contextmanager
import asyncio
import sys
import threading

from psycopg_pool import PoolClosed

from tests.support.paths import REPO

APP = str(REPO / "api" / "app")
nested: list[str] = []
on_the_event_loop: list[str] = []
# The test that is running, when it does not ask for the running app. Nothing it does may reach the database.
_without_database: str | None = None
_mine = threading.local()


def refuse_connections(test: str | None) -> None:
    """From now on no connection is given, on behalf of this test. None ends it."""
    global _without_database
    _without_database = test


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
        if _without_database:
            # The error of a pool that is not open, which is what the test would get on its own.
            raise PoolClosed(f"Ask for `api_client`: {_without_database} uses the database")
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
