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

"""The stored files that are checked and repaired, and the earlier versions that are kept."""
import logging
from typing import Any

from fastapi import HTTPException

from ..db import pool
from ..module_parts import StoredPdfKind
from ..registry import find_stored_pdf_kind, is_module_enabled
from ..rows import Conn, Row
from ..storage import document_bucket
from ..tenancy import get_current_tenant_slug
from .. import storage

logger = logging.getLogger(__name__)

MAX_PDF_BYTES = 50 * 1024 * 1024


def read_bounded_storage_pdf(bucket: str, object_key: str) -> bytes:
    obj = storage.get_object_or_404(bucket, object_key, detail="Stored PDF not found")
    try:
        raw = obj.read(MAX_PDF_BYTES + 1)
    finally:
        obj.close()
        if hasattr(obj, "release_conn"):
            obj.release_conn()
    if len(raw) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="Stored PDF exceeds 50 MB limit")
    return raw


def repaired_from(conn: Conn, source_type: str, source_id: int, sha256: str) -> list[Row]:
    """The kept files that this one was made from by repairs, newest first. The last is the file as it was received."""
    found: list[Row] = []
    for row in conn.execute(
        "SELECT object_key, sha256, repaired_sha256 FROM pdf_original_versions "
        "WHERE source_type = %s AND source_id = %s AND repaired_sha256 <> '' ORDER BY id DESC",
        (source_type, source_id),
    ).fetchall():
        if row["repaired_sha256"] == (found[-1]["sha256"] if found else sha256):
            found.append(row)
    return found


def original_bytes(source_type: str, source_id: int, sha256: str) -> bytes | None:
    """The file as it was received, when the one with this hash is a repair of it."""
    with pool.connection() as conn:
        earlier = repaired_from(conn, source_type, source_id, sha256)
    if not earlier or not is_key_in_current_tenant(earlier[-1]["object_key"]):
        return None
    try:
        return read_bounded_storage_pdf(document_bucket(), earlier[-1]["object_key"].lstrip("/"))
    except HTTPException:
        logger.warning("The original of %s #%s could not be read", source_type, source_id, exc_info=True)
        return None


def is_key_in_current_tenant(object_key: str) -> bool:
    clean_key = (object_key or "").lstrip("/")
    if not clean_key:
        return False
    slug = get_current_tenant_slug() or "default"
    if slug == "default" and clean_key.startswith("tenants/"):
        return False
    return not (slug != "default" and not clean_key.startswith(f"tenants/{slug}/"))


def resolve_single_target(conn: Conn, source_type: str, source_id: int) -> dict[str, Any]:
    found = find_stored_pdf_kind(source_type)
    if not found:
        raise HTTPException(status_code=400, detail="Unsupported PDF source type")
    mod_id, kind = found
    if not is_module_enabled(mod_id):
        raise HTTPException(status_code=404, detail=f'Module "{mod_id}" is disabled')
    row = kind.stored_in.find(conn, source_id)
    if not row or not row["object_key"] or not is_key_in_current_tenant(row["object_key"]):
        raise HTTPException(status_code=404, detail="Stored PDF record not found")
    return {"object_key": row["object_key"].lstrip("/"), "default_title": row["label"]}


def stored_pdf_kind(source_type: str) -> StoredPdfKind:
    found = find_stored_pdf_kind(source_type)
    if not found:
        # Never treat a kind nobody registered as unlocked.
        raise RuntimeError(f"No module registered the stored PDF kind {source_type!r}")
    return found[1]
