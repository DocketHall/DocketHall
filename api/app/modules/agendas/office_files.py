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

"""Whether a Word, Excel or PowerPoint file can be opened, tested when it is uploaded."""
from __future__ import annotations

import io
import logging
import zipfile

from defusedxml import ElementTree as ET
from openpyxl import load_workbook

logger = logging.getLogger(__name__)

# Folder of the format's own parts, and the part without which there is no document
_CONTENT = {
    ".docx": ("word/", "word/document.xml"),
    ".xlsx": ("xl/", "xl/workbook.xml"),
    ".pptx": ("ppt/", "ppt/presentation.xml"),
}
# What the packet can hold of one file, counted unpacked
MAX_PART_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 25 * 1024 * 1024
MAX_PARTS = 500


class OfficeFileTooLarge(ValueError):
    """The file unpacks to more than a packet can hold."""


def check_unpacked_size(
    data: bytes,
    max_part_bytes: int = MAX_PART_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
    max_parts: int = MAX_PARTS,
) -> None:
    """Unpack every part and count what comes out, because the sizes that a ZIP file states can be wrong."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        parts = [info for info in archive.infolist() if not info.is_dir()]
        if len(parts) > max_parts:
            raise OfficeFileTooLarge("Too many parts")
        total = 0
        for info in parts:
            room = min(max_part_bytes, max_total_bytes - total)
            if info.file_size > max_part_bytes:
                raise OfficeFileTooLarge(f"{info.filename} is too large")
            with archive.open(info) as part:
                size = len(part.read(room + 1))
            if size > room:
                raise OfficeFileTooLarge(f"{info.filename} does not fit")
            total += size


class _Discard:
    """Keeps nothing of what is parsed: a small file can hold millions of empty elements."""


def _read_all(archive: zipfile.ZipFile, folder: str) -> None:
    """Unpack every part, which checks its checksum, and parse the ones that hold the document."""
    for info in archive.infolist():
        with archive.open(info) as part:
            if info.filename.startswith(folder) and info.filename.endswith((".xml", ".rels")):
                parser = ET.XMLParser(target=_Discard())
                while chunk := part.read(65536):
                    parser.feed(chunk)
                parser.close()
            while part.read(1024 * 1024):
                pass


def is_readable_office_file(ext: str, data: bytes) -> bool:
    """False for a file that is cut short, altered, or something else under an Office name.

    Raises OfficeFileTooLarge for one that the packet could not show.
    """
    folder, main_part = _CONTENT[ext]
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.getinfo(main_part)
            check_unpacked_size(data)
            _read_all(archive, folder)
        if ext == ".xlsx":
            load_workbook(io.BytesIO(data), read_only=True).close()
    except OfficeFileTooLarge:
        raise
    except Exception:  # zipfile, zlib, the XML parser and openpyxl each raise their own errors for a damaged file
        logger.info("Refused an Office file that could not be read", exc_info=True)
        return False
    return True
