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

"""The worker: does the server's own work so the web server does not have to.

Run it with ``python -m app.worker`` in the same image and with the same settings as the API.
``background.py`` explains how the two agree on who does what.
"""

import asyncio
from contextlib import suppress
import logging
from pathlib import Path
import signal

from fastapi.concurrency import run_in_threadpool

from . import background
from .monitoring import observability
from .setup import startup
from .db import pool

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def alive_file() -> Path:
    """Touched while the worker is alive; the container's health check reads its age.

    Asked for after startup, which may move the temporary folder, so it is named outright.
    """
    return Path("/tmp/worker-alive")  # noqa: S108 - read by the health check in docker-stack.yml


async def _beat(work: background.BackgroundWork, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            alive_file().touch()
            await run_in_threadpool(work.beat)
        except Exception:
            logger.exception("Recording the worker heartbeat failed")
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), background.HEARTBEAT_SECONDS)


async def run(stop: asyncio.Event) -> None:
    await run_in_threadpool(startup.prepare)
    jobs, send_messages = background.configured()
    work = background.BackgroundWork(jobs=jobs, send_messages=send_messages, is_worker=True)
    # Beats until the last job has finished, so the web server does not take over in the middle of one.
    finished = asyncio.Event()
    heartbeat = asyncio.create_task(_beat(work, finished))
    try:
        work.start()
        logger.info("Worker started: scheduled jobs %s, sending messages %s", jobs, send_messages)
        await stop.wait()
        await work.stop()
    finally:
        finished.set()
        await heartbeat
        pool.close()


async def _main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, stop.set)
    await run(stop)


def main() -> None:
    observability.configure_structured_logging()
    if not logging.getLogger().handlers:
        logger.addHandler(logging.StreamHandler())
    asyncio.run(_main())


if __name__ == "__main__":
    main()
