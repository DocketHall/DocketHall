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
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from psycopg import sql

from ...registry.file_use import remove_unused_files
from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...values.civic_time import city_today
from ...db import pool
from .contractor_changes import NO_COI, save_contractor, sync_contractor_active_coi
from .contractor_uploads import store_contractor_document
from .file_downloads import send_private_file
from .contractors import _CONTRACTOR_COLS, attach_contractor_documents, row_to_contractor
from .licensing_staff import require_licensing_staff
from .staff_answers import ContractorOut

router = APIRouter()

@router.post(
    "/contractors/{contractor_id}/coi", status_code=201,
    response_model=ContractorOut, response_model_exclude_unset=True,
)
async def upload_contractor_coi(
    contractor_id: int,
    file: UploadFile = File(...),
    supersede_existing: bool = Form(True),
    user: dict = Depends(require_licensing_staff),
):
    require_not_demo_mode("Uploading contractor COI")
    # audit-exempt: store_contractor_document calls record_audit()
    return await store_contractor_document(contractor_id, file, "Certificate of Insurance", supersede_existing, user)


@router.post(
    "/contractors/{contractor_id}/documents", status_code=201,
    response_model=ContractorOut, response_model_exclude_unset=True,
)
async def upload_contractor_document(
    contractor_id: int,
    file: UploadFile = File(...),
    doc_category: str = Form("Certificate of Insurance", max_length=120),
    supersede_existing: bool = Form(True),
    user: dict = Depends(require_licensing_staff),
):
    require_not_demo_mode("Uploading contractor documents")
    # audit-exempt: store_contractor_document calls record_audit()
    return await store_contractor_document(
        contractor_id, file, doc_category.strip() or "Certificate of Insurance", supersede_existing, user
    )


@router.get("/contractors/{contractor_id}/documents/{doc_id}/download", response_class=Response)
def download_contractor_document(
    contractor_id: int,
    doc_id: int,
    _: dict = Depends(require_licensing_staff),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT filename, content_type, object_key FROM contractor_documents WHERE id = %s AND contractor_id = %s",
            (doc_id, contractor_id),
        ).fetchone()
    if not row or not row["object_key"]:
        raise HTTPException(status_code=404, detail="Contractor document not found")
    return send_private_file(
        row["object_key"], row["filename"], row["content_type"], unnamed="coi.pdf", missing="Document file not found in storage",
    )


@router.patch(
    "/contractors/{contractor_id}/documents/{doc_id}/supersede",
    response_model=ContractorOut, response_model_exclude_unset=True,
)
def toggle_contractor_document_superseded(
    contractor_id: int,
    doc_id: int,
    user: dict = Depends(require_licensing_staff),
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


@router.delete(
    "/contractors/{contractor_id}/documents/{doc_id}",
    response_model=ContractorOut, response_model_exclude_unset=True,
)
def delete_contractor_document(
    contractor_id: int,
    doc_id: int,
    user: dict = Depends(require_licensing_staff),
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
        ask_to_delete(f"the file {row['filename']}")  # a no, or no answer yet, takes the delete back
        sync_contractor_active_coi(conn, contractor_id)
        crow = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        c = row_to_contractor(crow, city_today(conn))
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_coi_delete", "contractor_licenses", str(contractor_id), f"Deleted {row['filename']} from contractor #{contractor_id}", conn=conn)
    remove_unused_files([row["object_key"]])
    return c


@router.get("/contractors/{contractor_id}/coi/download", response_class=Response)
def download_contractor_coi(
    contractor_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    """The insurance certificate. Whoever reviews a permit may open that of its contractor, and licensing staff any."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT coi_filename, coi_content_type, coi_object_key FROM contractor_licenses c WHERE id = %s "
            "AND (%s OR EXISTS (SELECT 1 FROM permits p WHERE p.contractor_id = c.id))",
            (contractor_id, has_permission(user, "licensing.manage")),
        ).fetchone()
    if not row or not row["coi_object_key"]:
        raise HTTPException(status_code=404, detail="Certificate of Insurance not on file for this contractor")
    return send_private_file(
        row["coi_object_key"], row["coi_filename"], row["coi_content_type"], unnamed="coi.pdf", missing="COI file not found in storage",
    )


@router.delete("/contractors/{contractor_id}/coi", response_model=ContractorOut, response_model_exclude_unset=True)
def delete_contractor_coi(
    contractor_id: int,
    user: dict = Depends(require_licensing_staff),
):
    require_not_demo_mode("Deleting contractor certificates of insurance")
    with pool.connection() as conn, conn.transaction():
        cur = conn.execute(
            "SELECT coi_object_key, business_name FROM contractor_licenses WHERE id = %s FOR UPDATE",
            (contractor_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        old_key = cur["coi_object_key"] or ""
        if old_key:
            ask_to_delete(f"the insurance certificate of {cur['business_name']}")
            conn.execute(
                "DELETE FROM contractor_documents WHERE contractor_id = %s AND object_key = %s",
                (contractor_id, old_key),
            )
        conn.execute(
            "UPDATE contractor_documents SET is_superseded = TRUE "
            "WHERE contractor_id = %s AND doc_category IN ('COI', 'Certificate of Insurance') AND is_superseded = FALSE",
            (contractor_id,),
        )
        row = save_contractor(conn, contractor_id, NO_COI)
        c = row_to_contractor(row, city_today(conn))
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_coi_delete", "contractor_licenses", str(contractor_id), f"Removed COI for contractor #{contractor_id}", conn=conn)
    remove_unused_files([old_key])
    return c
