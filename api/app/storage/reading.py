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

from ..field_errors import field_error
from .file_types import UploadKind


def _whole(raw: bytes, kind: UploadKind) -> bytes:
    if len(raw) > kind.max_bytes:
        raise field_error(kind.too_large, "file", status_code=413)
    if not raw:
        raise field_error("The file is empty", "file")
    return raw


async def read_upload(file: UploadFile, kind: UploadKind) -> bytes:
    """An uploaded file, refused when it is empty or too large. One byte more than the limit is read to know."""
    return _whole(await file.read(kind.max_bytes + 1), kind)


def read_upload_now(file: UploadFile, kind: UploadKind) -> bytes:
    """The same, for a route that runs in a thread."""
    return _whole(file.file.read(kind.max_bytes + 1), kind)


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
