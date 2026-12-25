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

"""Sending a stored file to a browser."""
from __future__ import annotations

from collections.abc import Iterator

from fastapi import HTTPException
from fastapi.responses import StreamingResponse


class StoredFile:
    """A stored file that is open for sending. ``head`` is its start, enough to tell what kind of file it is."""

    def __init__(self, obj, max_bytes: int | None, too_large: str):
        self._obj = obj
        self._max_bytes = max_bytes
        self.size: int | None = getattr(obj, "size", None)
        try:
            if max_bytes is not None and self.size is not None and self.size > max_bytes:
                raise HTTPException(status_code=413, detail=too_large)
            self.head: bytes = obj.read(4096)
        except BaseException:
            self.close()
            raise

    def chunks(self) -> Iterator[bytes]:
        sent = len(self.head)
        yield self.head
        for chunk in self._obj.stream(65536):
            sent += len(chunk)
            if self._max_bytes is not None and sent > self._max_bytes:
                raise RuntimeError("Stored file is larger than its limit")  # Only when storage did not say its size.
            yield chunk

    def close(self) -> None:
        self._obj.close()
        self._obj.release_conn()


class StoredFileResponse(StreamingResponse):
    """Sends a stored file in pieces, so that slow downloads of large files do not fill the memory.

    The file is closed when it has been sent, and when the reader leaves before that.
    """

    def __init__(self, stored: StoredFile, *, media_type: str, headers: dict[str, str]):
        length = {} if stored.size is None else {"Content-Length": str(stored.size)}
        super().__init__(stored.chunks(), media_type=media_type, headers={**headers, **length})
        self._stored = stored

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._stored.close()
