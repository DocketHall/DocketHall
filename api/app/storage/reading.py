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

"""Reading uploads and stored files within a size limit."""
from __future__ import annotations

from fastapi import HTTPException, UploadFile


async def read_upload_limited(file: UploadFile, max_bytes: int, limit_label: str) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds {limit_label} limit",
            )
        chunks.append(chunk)
    return b"".join(chunks)


DEFAULT_MAX_OBJECT_READ_BYTES = 100 * 1024 * 1024


def read_object_limited(
    obj,
    max_bytes: int = DEFAULT_MAX_OBJECT_READ_BYTES,
    *,
    detail: str = "Stored file exceeds maximum readable size",
) -> bytes:
    """Read at most max_bytes from a storage object response or raise HTTP 413."""

    data = obj.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=detail)
    return data
