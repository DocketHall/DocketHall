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

"""Checks that an uploaded or stored file is what its name and type say."""
from __future__ import annotations

from collections.abc import Callable
import io
import os
import threading

from fastapi import HTTPException


_ACTIVE_TEXT_MARKERS = (
    b"<html",
    b"<!doctype",
    b"<script",
    b"<svg",
    b"<?xml",
    b"<iframe",
    b"<object",
    b"<embed",
    b"<body",
)


def safe_inline_media_type(data: bytes, declared_ctype: str) -> tuple[str, str]:
    """Verify magic bytes before allowing inline rendering of uploaded files.

    Returns ``(media_type, content_disposition)`` where ``content_disposition``
    is ``"inline"`` only when the leading bytes match the declared safe type,
    and falls back to ``("application/octet-stream", "attachment")`` otherwise.
    """
    raw_ctype = (declared_ctype or "application/octet-stream").split(";")[0].strip().lower()
    if raw_ctype == "application/pdf" and data.startswith(b"%PDF-"):
        return ("application/pdf", "inline")
    if raw_ctype == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image/png", "inline")
    if raw_ctype == "image/jpeg" and data.startswith(b"\xff\xd8\xff"):
        return ("image/jpeg", "inline")
    if raw_ctype == "image/gif" and data.startswith((b"GIF87a", b"GIF89a")):
        return ("image/gif", "inline")
    if raw_ctype == "image/webp" and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("image/webp", "inline")
    if raw_ctype == "text/plain":
        head = data[:4096]
        if b"\x00" not in head:
            low = head.lower()
            if not any(m in low for m in _ACTIVE_TEXT_MARKERS):
                return ("text/plain; charset=utf-8", "inline")
    return ("application/octet-stream", "attachment")


ALLOWED_DOCUMENT_EXTS: frozenset[str] = frozenset({
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".txt",
    ".csv",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".heic",
})

ALLOWED_PERMIT_DOCUMENT_EXTS: frozenset[str] = ALLOWED_DOCUMENT_EXTS | frozenset({
    ".dwg",
    ".dxf",
})

ALLOWED_RECORDS_DOCUMENT_EXTS: frozenset[str] = ALLOWED_DOCUMENT_EXTS | frozenset({
    ".zip",
})

_CANONICAL_EXT_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".heic": "image/heic",
    ".dwg": "application/acad",
    ".dxf": "application/dxf",
    ".zip": "application/zip",
}


_PREFIX_CHECKS: dict[str, tuple[bytes | tuple[bytes, ...], str]] = {
    ".pdf": (b"%PDF-", "File is not a valid PDF"),
    ".png": (b"\x89PNG\r\n\x1a\n", "File is not a valid PNG"),
    ".jpg": (b"\xff\xd8\xff", "File is not a valid JPEG"),
    ".jpeg": (b"\xff\xd8\xff", "File is not a valid JPEG"),
    ".gif": ((b"GIF87a", b"GIF89a"), "File is not a valid GIF"),
    ".docx": (b"PK\x03\x04", "File is not a valid DOCX"),
    ".xlsx": (b"PK\x03\x04", "File is not a valid XLSX"),
    ".zip": ((b"PK\x03\x04", b"PK\x05\x06"), "File is not a valid ZIP archive"),
    ".doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "File is not a valid DOC"),
    ".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "File is not a valid XLS"),
    ".dwg": (b"AC10", "File is not a valid DWG drawing"),
}


def _is_plain_text(raw: bytes) -> bool:
    head = raw[:4096]
    return b"\x00" not in head and not any(m in head.lower() for m in _ACTIVE_TEXT_MARKERS)


_CONTENT_CHECKS: dict[str, tuple[Callable[[bytes], bool], str]] = {
    ".webp": (lambda raw: len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP", "File is not a valid WebP image"),
    ".heic": (lambda raw: len(raw) >= 12 and raw[4:8] == b"ftyp", "File is not a valid HEIC image"),
    ".txt": (_is_plain_text, "File is not valid plain text"),
    ".csv": (_is_plain_text, "File is not valid plain text"),
    ".dxf": (lambda raw: b"\x00" not in raw[:4096], "File is not a valid DXF drawing"),
}


def _content_problem(ext: str, raw: bytes) -> str | None:
    """Why the start of the file does not match its extension, or None."""
    if ext in _PREFIX_CHECKS:
        prefix, problem = _PREFIX_CHECKS[ext]
        return None if raw.startswith(prefix) else problem
    if ext in _CONTENT_CHECKS:
        matches, problem = _CONTENT_CHECKS[ext]
        return None if matches(raw) else problem
    return None


_DAMAGED_PDF = "This PDF is damaged and cannot be opened. Save or export it again, then add the new copy."
_DAMAGED_PICTURE = "This picture is damaged or too large to open. Save it again, or take a new photo."
_PICTURE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp"})


# Held while Pillow is told not to forgive a cut-short picture, which is a setting of the whole process.
_strict_pictures = threading.Lock()


def _picture_opens(raw: bytes) -> bool:
    # Imported here: slow to load.
    from PIL import Image, ImageFile

    with _strict_pictures:
        # WeasyPrint, once loaded, has Pillow fill in whatever a cut-short picture lacks.
        forgiving = ImageFile.LOAD_TRUNCATED_IMAGES
        ImageFile.LOAD_TRUNCATED_IMAGES = False
        try:
            with Image.open(io.BytesIO(raw)) as img:
                # A JPEG is read through at about an eighth of its size, so that a large photo takes little memory.
                img.draft(img.mode, (max(1, img.width // 8), max(1, img.height // 8)))
                img.load()
        except Exception:  # Pillow raises many kinds of error for a damaged file
            return False
        finally:
            ImageFile.LOAD_TRUNCATED_IMAGES = forgiving
    return True


def _damage(ext: str, raw: bytes) -> str | None:
    """Why a file that starts as it should still cannot be opened, or None."""
    if ext in _PICTURE_EXTS:
        return None if _picture_opens(raw) else _DAMAGED_PICTURE
    if ext != ".pdf":
        return None
    # Imported here: it needs modules that need this one.
    from ..separate_process import PdfJobError, opens_as_pdf

    try:
        return None if opens_as_pdf(raw) else _DAMAGED_PDF
    except PdfJobError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def validate_document_upload(
    filename: str,
    raw: bytes,
    *,
    allowed_exts: frozenset[str] | set[str] | None = None,
) -> str:
    """Validate uploaded document extension and leading magic bytes, and that a PDF or picture opens.

    Returns a canonical MIME type derived from the verified extension, or raises
    HTTP 400 if the file extension is disallowed, magic bytes do not match or the file is damaged. A PDF is opened
    in a separate process, so call this from a thread, not from an ``async`` function.
    """

    exts = allowed_exts if allowed_exts is not None else ALLOWED_DOCUMENT_EXTS
    ext = os.path.splitext(os.path.basename(filename or ""))[1].lower()
    if not ext or ext not in exts:
        raise HTTPException(status_code=400, detail="Unsupported document file type")
    problem = _content_problem(ext, raw) or _damage(ext, raw)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    return _CANONICAL_EXT_MIME.get(ext, "application/octet-stream")
