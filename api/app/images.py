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

import io

from fastapi import HTTPException

from .storage.file_types import WEB_PICTURE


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


MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_DIMENSION = 10_000


# How each kind of file is written again, by extension.
_SAVE_AS: dict[str, dict] = {
    "jpg": {"format": "JPEG", "quality": 90, "optimize": True},
    "jpeg": {"format": "JPEG", "quality": 90, "optimize": True},
    "png": {"format": "PNG", "optimize": True},
    "webp": {"format": "WEBP", "quality": 90},
    "gif": {"format": "GIF"},
}


def _require_allowed_size(width: int, height: int) -> None:
    if (
        width <= 0
        or height <= 0
        or width > MAX_IMAGE_DIMENSION
        or height > MAX_IMAGE_DIMENSION
        or (width * height) > MAX_IMAGE_PIXELS
    ):
        raise ValueError("Image dimensions exceed maximum allowed size")


def _written_again(img, ext: str) -> bytes:
    """The picture without its metadata. Raises ValueError for one that cannot be written again."""
    # Imported here: slow to load.
    from PIL import ImageOps

    _require_allowed_size(*img.size)
    if getattr(img, "is_animated", False):
        raise ValueError("Animated images are not permitted")
    transposed = ImageOps.exif_transpose(img)
    # Pillow writes JPEG and GIF comments back out from here unless they are removed.
    transposed.info.pop("comment", None)
    out = io.BytesIO()
    options = _SAVE_AS.get(ext.lower().lstrip("."))
    if options is None:
        raise ValueError("Unsupported image format")
    if options["format"] == "JPEG" and transposed.mode not in ("RGB", "L"):
        transposed = transposed.convert("RGB")
    transposed.save(out, **options)
    stripped = out.getvalue()
    if not stripped:
        raise ValueError("Failed to re-encode uploaded image")
    return stripped


def strip_image_metadata(raw: bytes, ext: str, *, strict: bool = False) -> bytes:
    """Strip EXIF/GPS/camera metadata and embedded comments from uploaded images while preserving orientation."""

    try:
        # Imported here: slow to load.
        from PIL import Image
    except ImportError:
        if strict:
            raise ValueError("Image sanitization library unavailable") from None
        return raw
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        with Image.open(io.BytesIO(raw)) as img:
            return _written_again(img, ext)
    except ValueError:
        if strict:
            raise
        return raw
    except Exception as exc:
        if strict:
            raise ValueError("Invalid or unsupported image file") from exc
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
