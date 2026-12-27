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


class UploadKind:
    """The files that one kind of upload takes, and what is said about any other."""

    def __init__(self, *exts: str) -> None:
        self.exts = exts

    @property
    def refusal(self) -> str:
        names = [ext[1:].upper() for ext in self.exts if ext != ".jpeg"]
        return f"Send a {', '.join(names[:-1])} or {names[-1]} file" if len(names) > 1 else f"Send a {names[0]} file"


_PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif")
_GENERAL = (".pdf", *_PICTURES, ".heic", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".txt")

# The browser offers the same files: web/src/core/uploadTypes.ts, compared by tests/rules/test_upload_rules.py.
ADDRESS_PROOF = UploadKind(".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic")
AGENDA_FILE = UploadKind(".pdf", ".docx", ".xlsx", ".pptx", ".csv", ".png", ".jpg", ".jpeg", ".txt", ".md")
COMPLAINT_FILE = UploadKind(*_GENERAL)
CONTRACTOR_INSURANCE = UploadKind(".pdf", ".png", ".jpg", ".jpeg")
NOTICE_FILE = UploadKind(".pdf", ".png", ".jpg", ".jpeg", ".webp", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".txt")
PDF_FILE = UploadKind(".pdf")
PERMIT_DOCUMENT = UploadKind(*_GENERAL, ".dwg", ".dxf")
RECORD_FILE = UploadKind(*_GENERAL, ".zip")
SPOT_APPLICATION = UploadKind(".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic")
WORK_ORDER_PHOTO = UploadKind(".jpg", ".jpeg", ".png", ".webp", ".heic")
# Pictures are known by their content, so a wrong file name does not matter.
WEB_PICTURE = UploadKind(*_PICTURES)
CITY_PICTURE = UploadKind(*_PICTURES, ".bmp", ".tif", ".tiff")

_MEDIA_TYPES: dict[str, str] = {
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
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".md": "text/markdown",
}


_PREFIX_CHECKS: dict[str, tuple[bytes | tuple[bytes, ...], str]] = {
    ".pdf": (b"%PDF-", "File is not a valid PDF"),
    ".png": (b"\x89PNG\r\n\x1a\n", "File is not a valid PNG"),
    ".jpg": (b"\xff\xd8\xff", "File is not a valid JPEG"),
    ".jpeg": (b"\xff\xd8\xff", "File is not a valid JPEG"),
    ".gif": ((b"GIF87a", b"GIF89a"), "File is not a valid GIF"),
    ".docx": (b"PK\x03\x04", "File is not a valid DOCX"),
    ".xlsx": (b"PK\x03\x04", "File is not a valid XLSX"),
    ".pptx": (b"PK\x03\x04", "File is not a valid PPTX"),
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
    ".md": (_is_plain_text, "File is not valid plain text"),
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
    if ext in _PICTURES:
        return None if _picture_opens(raw) else _DAMAGED_PICTURE
    if ext != ".pdf":
        return None
    # Imported here: it needs modules that need this one.
    from ..separate_process import PdfJobError, opens_as_pdf

    try:
        return None if opens_as_pdf(raw) else _DAMAGED_PDF
    except PdfJobError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def validate_document_upload(filename: str, raw: bytes, *, kind: UploadKind) -> str:
    """The media type of an uploaded file, once its name and content are found to be of this kind.

    A PDF or picture must also open. A PDF is opened in a separate process, so call this from a thread, not from an
    ``async`` function.
    """
    ext = os.path.splitext(os.path.basename(filename or ""))[1].lower()
    if ext not in kind.exts:
        raise HTTPException(status_code=400, detail=kind.refusal)
    problem = _content_problem(ext, raw) or _damage(ext, raw)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    return _MEDIA_TYPES[ext]
