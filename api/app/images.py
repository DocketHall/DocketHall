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


def strip_image_metadata(raw: bytes, ext: str, *, strict: bool = False) -> bytes:  # noqa: C901, PLR0912
    """Strip EXIF/GPS/camera metadata and embedded comments from uploaded images while preserving orientation."""

    try:
        # Imported here: slow to load.
        from PIL import Image, ImageOps
    except ImportError:
        if strict:
            raise ValueError("Image sanitization library unavailable") from None
        return raw
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        with Image.open(io.BytesIO(raw)) as img:
            w, h = img.size
            if (
                w <= 0
                or h <= 0
                or w > MAX_IMAGE_DIMENSION
                or h > MAX_IMAGE_DIMENSION
                or (w * h) > MAX_IMAGE_PIXELS
            ):
                raise ValueError("Image dimensions exceed maximum allowed size")
            if getattr(img, "is_animated", False):
                if strict:
                    raise ValueError("Animated images are not permitted")
                return raw
            transposed = ImageOps.exif_transpose(img)
            # Pillow writes JPEG and GIF comments back out from here unless they are removed.
            transposed.info.pop("comment", None)
            out = io.BytesIO()
            fmt_ext = ext.lower().lstrip(".")
            if fmt_ext in ("jpg", "jpeg"):
                if transposed.mode not in ("RGB", "L"):
                    transposed = transposed.convert("RGB")
                transposed.save(out, format="JPEG", quality=90, optimize=True)
            elif fmt_ext == "png":
                transposed.save(out, format="PNG", optimize=True)
            elif fmt_ext == "webp":
                transposed.save(out, format="WEBP", quality=90)
            elif fmt_ext == "gif":
                transposed.save(out, format="GIF")
            else:
                if strict:
                    raise ValueError("Unsupported image format")
                return raw
            stripped = out.getvalue()
            if not stripped:
                if strict:
                    raise ValueError("Failed to re-encode uploaded image")
                return raw
            return stripped
    except ValueError:
        if strict:
            raise
        return raw
    except Exception as exc:
        if strict:
            raise ValueError("Invalid or unsupported image file") from exc
        return raw
