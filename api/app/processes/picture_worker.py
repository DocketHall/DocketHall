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

"""Opens one uploaded picture, to check it or to write it again without its private details. Run by ``picture_process``.

This file must not import the application: it is started for every picture, and it reads untrusted files without
access to the server's settings or database. A small file can unpack to hundreds of megabytes, here and not in the
web server.
"""
from __future__ import annotations

import contextlib
import io
import sys
from typing import Any

REFUSED = 4  # the exit code when the reason, on standard output, is for the person who sent the picture
_MAX_INPUT_BYTES = 100 * 1024 * 1024

# How each kind of file is written again, by extension.
_SAVE_AS: dict[str, dict[str, Any]] = {
    "jpg": {"format": "JPEG", "quality": 90, "optimize": True},
    "jpeg": {"format": "JPEG", "quality": 90, "optimize": True},
    "png": {"format": "PNG", "optimize": True},
    "webp": {"format": "WEBP", "quality": 90},
    "gif": {"format": "GIF"},
}


def written_again(raw: bytes, ext: str, most_pixels: int, longest_side: int) -> bytes:
    """The picture without its metadata, the right way up. Raises ValueError with what to tell its sender."""
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = most_pixels
    options = _SAVE_AS.get(ext)
    if options is None:
        raise ValueError("Unsupported image format")
    with Image.open(io.BytesIO(raw)) as img:
        _refuse_too_large(*img.size, most_pixels, longest_side)
        if getattr(img, "is_animated", False):
            raise ValueError("Animated images are not permitted")
        turned = ImageOps.exif_transpose(img)
    # Pillow writes JPEG and GIF comments back out from here unless they are removed.
    turned.info.pop("comment", None)
    if options["format"] == "JPEG" and turned.mode not in ("RGB", "L"):
        turned = turned.convert("RGB")
    out = io.BytesIO()
    turned.save(out, **options)
    return out.getvalue()


def check(raw: bytes, most_pixels: int, longest_side: int) -> None:
    """Read the whole picture. Raises an error for one that is damaged, cut short or too large."""
    from PIL import Image

    with Image.open(io.BytesIO(raw)) as img:
        _refuse_too_large(*img.size, most_pixels, longest_side)
        # A JPEG is read through at about an eighth of its size, so that a large photo takes little memory.
        img.draft(img.mode, (max(1, img.width // 8), max(1, img.height // 8)))
        img.load()


def _refuse_too_large(width: int, height: int, most_pixels: int, longest_side: int) -> None:
    """Opening reads only the header, so this comes before any of the picture is decoded."""
    if min(width, height) <= 0 or max(width, height) > longest_side or width * height > most_pixels:
        raise ValueError("Image dimensions exceed maximum allowed size")


def _limit_resources(cpu_seconds: int, memory_bytes: int) -> None:
    # Imported here: only Unix has it.
    import resource

    for kind, value in ((resource.RLIMIT_CPU, cpu_seconds), (resource.RLIMIT_AS, memory_bytes)):
        # Not every platform enforces both; the caller's time limit always applies.
        with contextlib.suppress(OSError, ValueError):
            resource.setrlimit(kind, (value, value))


def main() -> int:
    """Read a picture on stdin and, to clean it, write the new one to stdout.

    Arguments: CPU seconds, memory bytes, "check" or "clean", most pixels, longest side, extension.
    """
    _limit_resources(int(sys.argv[1]), int(sys.argv[2]))
    raw = sys.stdin.buffer.read(_MAX_INPUT_BYTES)
    limits = int(sys.argv[4]), int(sys.argv[5])
    cleaned = b""
    try:
        if sys.argv[3] == "check":
            check(raw, *limits)
        else:
            cleaned = written_again(raw, sys.argv[6], *limits)
    except ValueError as exc:
        sys.stdout.write(str(exc))
        return REFUSED
    sys.stdout.buffer.write(cleaned)
    return 0


if __name__ == "__main__":
    sys.exit(main())
