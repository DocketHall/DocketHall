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
"""Running another program on a file that somebody sent, with limits on how long it takes and how much it answers."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
import contextlib
import os
from pathlib import Path
import signal
import subprocess
import threading
from typing import IO, cast

_PIECE_BYTES = 65536
_LOG_BYTES = 4000


class TooMuchOutput(Exception):
    """The program answered with more than it may, and was stopped."""


def minimal_env(*more: str) -> dict[str, str]:
    """For a separate process: only what finding Python's packages and the fonts needs, and ``more``. No passwords."""
    names = ("PATH", "LD_LIBRARY_PATH", "LANG", "HOME", "XDG_CACHE_HOME", *more)
    return {k: os.environ[k] for k in names if k in os.environ}


def _give_way(pid: int) -> None:
    """When memory runs out, Linux ends this process and not the web server. The site's visitors go first on the processor."""
    with contextlib.suppress(OSError):
        Path(f"/proc/{pid}/oom_score_adj").write_text("1000", encoding="ascii")
    with contextlib.suppress(OSError):
        os.setpriority(os.PRIO_PROCESS, pid, 10)


def _stop(proc: subprocess.Popen[bytes]) -> None:
    """End the program and any that it started, which would otherwise keep its output open."""
    if proc.poll() is None:
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)


def run_limited(
    args: Sequence[str], data: bytes = b"", *, seconds: float, most_bytes: int, env: Mapping[str, str], cwd: str | Path = "/"
) -> subprocess.CompletedProcess[bytes]:
    """Like ``subprocess.run`` with ``data`` as its input. Of what it logs, only the end is kept.

    Raises ``subprocess.TimeoutExpired`` after ``seconds``, and ``TooMuchOutput`` past ``most_bytes``.
    """
    answer: list[bytes] = []
    log = bytearray()
    too_much = threading.Event()

    def send() -> None:
        # A program that has seen enough stops reading.
        with contextlib.suppress(OSError), cast(IO[bytes], proc.stdin) as pipe:
            pipe.write(data)

    def read_answer() -> None:
        pipe, size = cast(IO[bytes], proc.stdout).fileno(), 0
        while piece := os.read(pipe, _PIECE_BYTES):
            size += len(piece)
            if size > most_bytes:
                too_much.set()
                _stop(proc)
                return
            answer.append(piece)

    def read_log() -> None:
        pipe = cast(IO[bytes], proc.stderr).fileno()
        while piece := os.read(pipe, _PIECE_BYTES):
            log.extend(piece)
            del log[:-_LOG_BYTES]

    with subprocess.Popen(  # noqa: S603 - our own workers and the configured veraPDF, named by the callers; no shell
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env=env, start_new_session=True,
    ) as proc, ThreadPoolExecutor(3) as at_once:
        _give_way(proc.pid)
        for work in (send, read_answer, read_log):
            at_once.submit(work)
        try:
            proc.wait(seconds)
        finally:
            _stop(proc)  # which ends the three above
    if too_much.is_set():
        raise TooMuchOutput(f"Stopped after {most_bytes} bytes")
    return subprocess.CompletedProcess(args, proc.returncode, b"".join(answer), bytes(log))
