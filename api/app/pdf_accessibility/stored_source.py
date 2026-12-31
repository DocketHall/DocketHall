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

"""The PDF stored now for a web version, a review or an exemption."""
from __future__ import annotations

import hashlib

from fastapi import HTTPException

from ..db import pool
from ..registry import find_stored_pdf_kind
from ..db.rows import Conn
from ..storage import document_bucket
from . import stored_files
from .stored_files import is_key_in_current_tenant, stored_pdf_kind


def stored_source_key(conn: Conn, source_type: str, source_id: int, lock: bool = False) -> str:
    """Object key of the PDF a companion describes, or '' when no PDF is stored for it."""

    key = stored_pdf_kind(source_type).stored_in.key(conn, source_id, lock="FOR SHARE" if lock else "")
    return key.lstrip("/") if is_key_in_current_tenant(key) else ""


def _hash_stored_pdf(object_key: str) -> str:
    return hashlib.sha256(stored_files.read_bounded_storage_pdf(document_bucket(), object_key)).hexdigest()


def current_source(source_type: str, source_id: int) -> tuple[str, str]:
    """Key and hash of the PDF stored right now for a companion's source."""
    with pool.connection() as conn:
        key = stored_source_key(conn, source_type, source_id)
    if not key:
        raise HTTPException(status_code=404, detail="There is no stored PDF for this document")
    return key, _hash_stored_pdf(key)


def validate_source_type(source_type: str) -> str:
    st = (source_type or "").strip().lower()
    if not find_stored_pdf_kind(st):
        raise HTTPException(status_code=400, detail="Unsupported PDF source type")
    return st
