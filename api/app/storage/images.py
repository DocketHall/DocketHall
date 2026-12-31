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

"""Checks on uploaded pictures, and removing the private details in them."""
from __future__ import annotations

from fastapi import HTTPException

from ..processes.picture_process import picture_without_details
from .file_types import WEB_PICTURE


def detect_safe_image_type(data: bytes) -> tuple[str, str] | None:
    """Inspect binary header bytes and allow only PNG, JPEG, GIF, or WEBP images."""
    if not data or len(data) < 12:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("png", "image/png")
    if data.startswith(b"\xff\xd8\xff"):
        return ("jpg", "image/jpeg")
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ("gif", "image/gif")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("webp", "image/webp")
    return None


def strip_image_metadata(raw: bytes, ext: str, *, strict: bool = False) -> bytes:
    """The picture without camera, place and comments. With ``strict``, raises ValueError for one that cannot be cleaned."""
    try:
        return picture_without_details(raw, ext)
    except ValueError:
        if strict:
            raise
        return raw


def clean_picture(raw: bytes) -> tuple[str, str, bytes]:
    """The extension, media type and content of an uploaded picture, without its private details."""
    detected = detect_safe_image_type(raw)
    if not detected:
        raise HTTPException(status_code=400, detail=WEB_PICTURE.refusal)
    ext, media_type = detected
    try:
        return ext, media_type, strip_image_metadata(raw, ext, strict=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
