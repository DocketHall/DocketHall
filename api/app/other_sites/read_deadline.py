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

"""Reading another website's answer until a fixed time, however slowly it is sent."""
from __future__ import annotations

import io
import socket
import time


def time_left(deadline: float) -> float:
    """Seconds until a ``time.monotonic()`` time. Raises TimeoutError once it has passed."""
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("The website took too long to answer")
    return left


class _ReaderWithDeadline(io.RawIOBase):
    """What a socket receives, until a fixed time. A socket's own timeout starts again with every byte that arrives."""

    def __init__(self, raw: io.RawIOBase, sock: socket.socket, deadline: float) -> None:
        self._raw = raw
        self._sock = sock
        self._deadline = deadline

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int | None:
        self._sock.settimeout(time_left(self._deadline))
        return self._raw.readinto(buffer)

    def close(self) -> None:
        self._raw.close()
        super().close()


def read_until(deadline: float, reader: io.BufferedReader, sock: socket.socket) -> io.BufferedReader:
    """The same reader of a socket, which raises TimeoutError at the deadline."""
    return io.BufferedReader(_ReaderWithDeadline(reader.detach(), sock, deadline))
