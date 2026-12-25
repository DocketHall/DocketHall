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

"""Staff work on a contractor's documents and Certificate of Insurance."""
import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from psycopg import sql

from ... import storage
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...civic_time import city_today
from ...db import pool
from ...storage import document_bucket, get_object_or_404, remove_storage_objects, safe_inline_media_type
from .contractor_uploads import store_contractor_document
from .contractors import _CONTRACTOR_COLS, attach_contractor_documents, row_to_contractor, sync_contractor_active_coi

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()

@router.post("/contractors/{contractor_id}/coi", status_code=201)
async def upload_contractor_coi(
    contractor_id: int,
    file: UploadFile = File(...),
    supersede_existing: bool = Form(True),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Uploading contractor COI")
    # audit-exempt: store_contractor_document calls record_audit()
    return await store_contractor_document(contractor_id, file, "Certificate of Insurance", supersede_existing, user)


@router.post("/contractors/{contractor_id}/documents", status_code=201)
async def upload_contractor_document(
    contractor_id: int,
    file: UploadFile = File(...),
    doc_category: str = Form("Certificate of Insurance", max_length=120),
    supersede_existing: bool = Form(True),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Uploading contractor documents")
    # audit-exempt: store_contractor_document calls record_audit()
    return await store_contractor_document(
        contractor_id, file, doc_category.strip() or "Certificate of Insurance", supersede_existing, user
    )


@router.get("/contractors/{contractor_id}/documents/{doc_id}/download")
def download_contractor_document(
    contractor_id: int,
    doc_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT filename, content_type, object_key FROM contractor_documents WHERE id = %s AND contractor_id = %s",
            (doc_id, contractor_id),
        ).fetchone()
    if not row or not row["object_key"]:
        raise HTTPException(status_code=404, detail="Contractor document not found")
    obj = get_object_or_404(document_bucket(), row["object_key"], detail="Document file not found in storage")
    try:
        content = storage.read_object_limited(obj, 50 * 1024 * 1024, detail="Document exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()
    safe = _SAFE_FILENAME_RE.sub("_", row["filename"] or "coi.pdf")
    media_type, disp = safe_inline_media_type(content, row["content_type"])
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.patch("/contractors/{contractor_id}/documents/{doc_id}/supersede")
def toggle_contractor_document_superseded(
    contractor_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM contractor_licenses WHERE id = %s FOR UPDATE", (contractor_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Contractor license not found")
        row = conn.execute(
            "UPDATE contractor_documents SET is_superseded = NOT is_superseded "
            "WHERE id = %s AND contractor_id = %s RETURNING id, filename, is_superseded",
            (doc_id, contractor_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Contractor document not found")
        sync_contractor_active_coi(conn, contractor_id)
        crow = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        c = row_to_contractor(crow, city_today(conn))
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_coi_supersede", "contractor_licenses", str(contractor_id), f"Contractor #{contractor_id} {row['filename']} -> superseded={row['is_superseded']}", conn=conn)
    return c


@router.delete("/contractors/{contractor_id}/documents/{doc_id}")
def delete_contractor_document(
    contractor_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting contractor documents")
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM contractor_licenses WHERE id = %s FOR UPDATE", (contractor_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Contractor license not found")
        row = conn.execute(
            "DELETE FROM contractor_documents WHERE id = %s AND contractor_id = %s RETURNING object_key, filename",
            (doc_id, contractor_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Contractor document not found")
        sync_contractor_active_coi(conn, contractor_id)
        crow = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        c = row_to_contractor(crow, city_today(conn))
        attach_contractor_documents(conn, [c])
    if row["object_key"]:
        remove_storage_objects([row["object_key"]])
    record_audit(user["username"], "permits.contractor_coi_delete", "contractor_licenses", str(contractor_id), f"Deleted {row['filename']} from contractor #{contractor_id}")
    return c


@router.get("/contractors/{contractor_id}/coi/download")
def download_contractor_coi(
    contractor_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT coi_filename, coi_content_type, coi_object_key FROM contractor_licenses WHERE id = %s",
            (contractor_id,),
        ).fetchone()
    if not row or not row["coi_object_key"]:
        raise HTTPException(status_code=404, detail="Certificate of Insurance not on file for this contractor")
    obj = get_object_or_404(document_bucket(), row["coi_object_key"], detail="COI file not found in storage")
    try:
        content = storage.read_object_limited(obj, 50 * 1024 * 1024, detail="COI file exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()
    safe = _SAFE_FILENAME_RE.sub("_", row["coi_filename"] or "coi.pdf")
    media_type, disp = safe_inline_media_type(content, row["coi_content_type"])
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/contractors/{contractor_id}/coi")
def delete_contractor_coi(
    contractor_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting contractor certificates of insurance")
    with pool.connection() as conn, conn.transaction():
        cur = conn.execute(
            "SELECT coi_object_key FROM contractor_licenses WHERE id = %s FOR UPDATE",
            (contractor_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        old_key = cur["coi_object_key"] or ""
        if old_key:
            conn.execute(
                "DELETE FROM contractor_documents WHERE contractor_id = %s AND object_key = %s",
                (contractor_id, old_key),
            )
        conn.execute(
            "UPDATE contractor_documents SET is_superseded = TRUE "
            "WHERE contractor_id = %s AND doc_category IN ('COI', 'Certificate of Insurance') AND is_superseded = FALSE",
            (contractor_id,),
        )
        row = conn.execute(
            sql.SQL(
                "UPDATE contractor_licenses SET "
                "coi_filename = '', coi_content_type = '', coi_size_bytes = 0, coi_object_key = '', updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        c = row_to_contractor(row, city_today(conn))
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_coi_delete", "contractor_licenses", str(contractor_id), f"Removed COI for contractor #{contractor_id}", conn=conn)
    if old_key:
        remove_storage_objects([old_key])
    return c
