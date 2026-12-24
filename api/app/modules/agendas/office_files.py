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
_MAX_READ_BYTES = 25 * 1024 * 1024


def _read_all(archive: zipfile.ZipFile, folder: str) -> None:
    """Unpack every part, which checks its checksum, and parse the ones that hold the document."""
    for info in archive.infolist():
        with archive.open(info) as part:
            if info.filename.startswith(folder) and info.filename.endswith((".xml", ".rels")):
                for _, element in ET.iterparse(part):
                    element.clear()
            while part.read(1024 * 1024):
                pass


def is_readable_office_file(ext: str, data: bytes) -> bool:
    """False for a file that is cut short, altered, or something else under an Office name.

    A file that unpacks to more than a packet can hold is only looked at from the outside: it is large, not damaged.
    """
    folder, main_part = _CONTENT[ext]
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.getinfo(main_part)
            if sum(info.file_size for info in archive.infolist()) > _MAX_READ_BYTES:
                return True
            _read_all(archive, folder)
        if ext == ".xlsx":
            load_workbook(io.BytesIO(data), read_only=True).close()
    except Exception:  # zipfile, zlib, the XML parser and openpyxl each raise their own errors for a damaged file
        logger.info("Refused an Office file that could not be read", exc_info=True)
        return False
    return True
