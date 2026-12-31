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
"""Sending a stored permit file to someone who may see it."""
import re

from ....storage import PERMIT_DOCUMENT, open_stored_file, safe_inline_media_type, StoredFileResponse

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def send_private_file(object_key: str, filename: str, content_type: str, *, unnamed: str, missing: str) -> StoredFileResponse:
    """In pieces, so that slow downloads of large files do not fill the memory. ``unnamed`` is for a file without a name."""
    stored = open_stored_file(object_key, PERMIT_DOCUMENT.max_bytes, missing=missing, too_large="Document exceeds size limit")
    name = _SAFE_FILENAME_RE.sub("_", filename or unnamed).strip("._") or unnamed
    media_type, disposition = safe_inline_media_type(stored.head, content_type)
    return StoredFileResponse(
        stored,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
