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

"""The size limits of a restore, and reading a member of an archive within them."""
import hashlib
import zipfile

from fastapi import HTTPException


MAX_IMPORT_UPLOAD_BYTES = 512 * 1024 * 1024  # 512 MiB upload cap
MAX_IMPORT_DECOMPRESSED_BYTES = 1024 * 1024 * 1024  # 1 GiB zip-bomb guard
MAX_IMPORT_MANIFEST_BYTES = 16 * 1024 * 1024  # 16 MiB manifest.json cap
MAX_IMPORT_TABLE_JSON_BYTES = 128 * 1024 * 1024  # 128 MiB per table JSON cap


def read_zip_member_bounded(zf: zipfile.ZipFile, arc_path: str, max_bytes: int) -> bytes:
    buf = bytearray()
    with zf.open(arc_path, "r") as mf:
        while chunk := mf.read(64 * 1024):
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise HTTPException(status_code=413, detail="Backup archive exceeds maximum uncompressed size")
    return bytes(buf)


def sha256_zip_member(zf: zipfile.ZipFile, arc_path: str, max_bytes: int = MAX_IMPORT_DECOMPRESSED_BYTES) -> tuple[str, int]:
    h = hashlib.sha256()
    read_total = 0
    with zf.open(arc_path, "r") as mf:
        while chunk := mf.read(1024 * 1024):
            read_total += len(chunk)
            if read_total > max_bytes:
                raise HTTPException(status_code=413, detail="Backup archive exceeds maximum uncompressed size")
            h.update(chunk)
    return h.hexdigest(), read_total
