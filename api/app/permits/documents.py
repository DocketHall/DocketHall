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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Recurring compliance programs, operational/DOLI reports, digests, and reminders."""
from datetime import date
import hashlib
import io
import logging
import os
import re
import uuid
from xml.sax.saxutils import escape as _xml_escape

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..agendas import _bucket, _remove_storage_objects, _storage
from ..audit import record_audit
from ..auth import has_permission, require_not_demo_mode, require_permission
from ..storage import ALLOWED_PERMIT_DOCUMENT_EXTS, staged_object, validate_document_upload
from ..db import pool
from ..tenancy import resolve_tenant_base_url, tenant_object_key
from .models import *  # noqa: F401,F403

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
MAX_DOCS_PER_PERMIT = int(os.environ.get("MAX_DOCS_PER_PERMIT", "50"))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _check_permit_access,
    _get_permit_or_404,
    _notify_permit_staff,
    _reopen_on_applicant_resubmission,
)

router = APIRouter()

# ------------------------------------------------------------------ recurring compliance / rental & fire programs

_COMP_COLS = (
    "id, program_type, property_address, parcel_id, unit_count, owner_name, "
    "local_agent_name, local_agent_phone, local_agent_email, cycle_months, "
    "last_inspected_date, next_inspection_date, last_result, inspector, "
    "certificate_number, status, notes, created_at, updated_at"
)


from .compliance import _qr_verification_block

@router.get("/{permit_id}")
def get_permit(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _check_permit_access(permit, user)
    return permit


@router.post("/{permit_id}/documents", status_code=201)
async def upload_permit_document(
    permit_id: int,
    request: Request,
    file: UploadFile = File(...),
    doc_category: str = Form("Other", max_length=120),
    title: str = Form("", max_length=300),
    inspection_id: int | None = Form(None),
    revision_round: int = Form(1),
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    require_not_demo_mode("Uploading permit documents")
    def _preflight_permit() -> dict:
        with pool.connection() as conn:
            permit = _get_permit_or_404(conn, permit_id)
            _check_permit_access(permit, user)
            if not has_permission(user, "permits.manage") and permit["status"] in ("denied", "withdrawn", "expired", "closed"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Documents cannot be uploaded to a {permit['status']} permit",
                )
            doc_count_row = conn.execute(
                "SELECT COUNT(*) FROM permit_documents WHERE permit_id = %s",
                (permit_id,),
            ).fetchone()
            doc_count = doc_count_row[0] if doc_count_row else 0
            if isinstance(doc_count, int) and doc_count >= MAX_DOCS_PER_PERMIT:
                raise HTTPException(
                    status_code=429,
                    detail=f"Maximum number of documents per permit reached ({MAX_DOCS_PER_PERMIT})",
                )
            if inspection_id is not None:
                insp_ok = conn.execute(
                    "SELECT 1 FROM permit_inspections WHERE id = %s AND permit_id = %s",
                    (inspection_id, permit_id),
                ).fetchone()
                if not insp_ok:
                    raise HTTPException(status_code=400, detail="Selected inspection does not belong to this permit")
            return permit

    await run_in_threadpool(_preflight_permit)

    raw = await file.read(MAX_PERMIT_DOC_BYTES + 1)
    if len(raw) > MAX_PERMIT_DOC_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 50 MB limit")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    def _store_permit_doc() -> dict:
        orig_name = (file.filename or "document").strip() or "document"
        safe_name = _SAFE_FILENAME_RE.sub("_", orig_name).strip("._") or "document"
        ctype = validate_document_upload(safe_name, raw, allowed_exts=ALLOWED_PERMIT_DOCUMENT_EXTS)
        obj_key = tenant_object_key(f"permits/{permit_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        sha = hashlib.sha256(raw).hexdigest()
        clean_title = title.strip() or orig_name
        clean_cat = doc_category.strip() or "Other"

        with staged_object(
            _storage(),
            _bucket(),
            obj_key,
            io.BytesIO(raw),
            length=len(raw),
            content_type=ctype,
        ):
            with pool.connection() as conn, conn.transaction():
                conn.execute(
                    "SELECT id, status, as_built_status FROM permits WHERE id = %s FOR UPDATE",
                    (permit_id,),
                )
                permit = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
                if not has_permission(user, "permits.manage") and permit["status"] in ("denied", "withdrawn", "expired", "closed"):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Documents cannot be uploaded to a {permit['status']} permit",
                    )
                doc_count_row = conn.execute(
                    "SELECT COUNT(*) FROM permit_documents WHERE permit_id = %s",
                    (permit_id,),
                ).fetchone()
                doc_count = doc_count_row[0] if doc_count_row else 0
                if isinstance(doc_count, int) and doc_count >= MAX_DOCS_PER_PERMIT:
                    raise HTTPException(
                        status_code=429,
                        detail=f"Maximum number of documents per permit reached ({MAX_DOCS_PER_PERMIT})",
                    )
                if inspection_id is not None:
                    insp_ok = conn.execute(
                        "SELECT 1 FROM permit_inspections WHERE id = %s AND permit_id = %s",
                        (inspection_id, permit_id),
                    ).fetchone()
                    if not insp_ok:
                        raise HTTPException(status_code=400, detail="Selected inspection does not belong to this permit")
                conn.execute(
                    "INSERT INTO permit_documents "
                    "(permit_id, doc_category, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, inspection_id, revision_round) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (permit_id, clean_cat, clean_title, orig_name, ctype, len(raw), sha, obj_key, user["username"], inspection_id, max(1, revision_round)),
                )
                conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (permit_id,))
                conn.execute(
                    "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                    "VALUES (%s, 'Document Uploaded', %s, %s)",
                    (permit_id, user["username"], f"{clean_cat}: {orig_name}"),
                )
                record_audit(
                    user["username"],
                    "permits.document_uploaded",
                    "permits",
                    str(permit_id),
                    f"Uploaded {clean_cat}: {orig_name}",
                    conn=conn,
                )
                if not has_permission(user, "permits.manage"):
                    _reopen_on_applicant_resubmission(conn, permit_id, user["username"])
                is_mgr = has_permission(user, "permits.manage")
                is_as_built_doc = clean_cat.strip().lower() in ("as-built", "as_built", "as-built drawing")
                is_survey_doc = ("survey" in clean_cat.strip().lower()) or is_as_built_doc
                can_promote_survey = is_mgr or (permit.get("status") in ("approved", "issued", "closed"))
                if is_survey_doc and can_promote_survey:
                    prop_id = _find_or_create_parcel_for_permit(
                        conn, permit, allow_create=has_permission(user, "permits.manage")
                    )
                    if prop_id is not None:
                        s_type = "as_built" if is_as_built_doc else "boundary"
                        conn.execute(
                            "INSERT INTO property_surveys "
                            "(property_id, permit_id, survey_type, survey_date, surveyor_name, filename, content_type, size_bytes, object_key, notes, uploaded_by) "
                            "VALUES (%s, %s, %s, %s, '', %s, %s, %s, %s, %s, %s)",
                            (prop_id, permit_id, s_type, date.today(), orig_name, ctype, len(raw), obj_key, clean_title, user["username"]),
                        )
                approver_emails: list[str] = []
                if (
                    is_as_built_doc
                    and permit.get("requires_as_built")
                    and (permit.get("as_built_status") or "") in ("pending_submission", "revision_requested")
                ):
                    conn.execute(
                        "UPDATE permits SET as_built_status = 'under_review', updated_at = now() WHERE id = %s",
                        (permit_id,),
                    )
                    conn.execute(
                        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                        "VALUES (%s, 'As-Built Submitted', %s, %s)",
                        (permit_id, user["username"], f"As-built drawing uploaded ({orig_name}); awaiting review."),
                    )
                    approver_role = (permit.get("as_built_approver_role") or "city_engineer").replace("_", " ").strip()
                    approver_rows = conn.execute(
                        "SELECT email FROM users WHERE is_active = TRUE AND email <> '' "
                        "AND (LOWER(title) LIKE %s OR (%s = 'clerk' AND role IN ('admin', 'admin_staff')))",
                        (f"%{approver_role.lower()}%", (permit.get("as_built_approver_role") or "").lower()),
                    ).fetchall()
                    approver_emails = [r[0].strip() for r in approver_rows if r[0] and r[0].strip()]
                updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        if approver_emails:
            send_direct_email(
                approver_emails,
                f"[DocketHall] As-Built Drawing Submitted — Permit {updated['permit_number']}",
                f"An As-Built drawing ({orig_name}) was uploaded for permit {updated['permit_number']} ({updated['property_address']}) and is ready for review.",
                link_path=f"/app#permits-review/{permit_id}",
                request=request,
            )
        _notify_permit_staff(
            "permits_documents",
            updated,
            "Document Uploaded",
            f"Category: {clean_cat}\nFile: {clean_title} ({orig_name}, Round {max(1, revision_round)})",
            user["username"],
            request=request,
        )
        return updated

    return await run_in_threadpool(_store_permit_doc)


def _find_or_create_parcel_for_permit(conn, permit: dict, *, allow_create: bool = False) -> int | None:
    pid_str = (permit.get("parcel_id") or "").strip()
    addr_str = (permit.get("property_address") or "").strip()
    if not pid_str and not addr_str:
        return None
    if pid_str:
        row = conn.execute(
            "SELECT id FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s) LIMIT 1",
            (pid_str,),
        ).fetchone()
        if row:
            return row[0]
    if addr_str:
        row = conn.execute(
            "SELECT id FROM permit_parcels WHERE LOWER(address) = LOWER(%s) ORDER BY id ASC LIMIT 1",
            (addr_str,),
        ).fetchone()
        if row:
            return row[0]
    if not allow_create:
        return None
    gen_pid = pid_str or f"ADDR-{permit['id']}"
    row = conn.execute(
        "INSERT INTO permit_parcels (parcel_id, address, owner_name) "
        "VALUES (%s, %s, %s) ON CONFLICT (parcel_id) DO NOTHING RETURNING id",
        (gen_pid, addr_str, (permit.get("owner_name") or "").strip()),
    ).fetchone()
    if row:
        return row[0]
    existing = conn.execute(
        "SELECT id FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s) LIMIT 1",
        (gen_pid,),
    ).fetchone()
    return existing[0] if existing else None


_VALID_SURVEY_TYPES = ("boundary", "topographic", "as_built", "wetland_shoreland", "other")


@router.get("/surveys/lookup")
def lookup_property_surveys(
    parcel_id: str = "",
    address: str = "",
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    pid = parcel_id.strip()
    addr = address.strip()
    if not pid and not addr:
        return {"count": 0, "latest": None}
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn:
        clauses = []
        params: list = []
        if pid:
            clauses.append("LOWER(pp.parcel_id) = LOWER(%s)")
            params.append(pid)
        if addr:
            clauses.append("LOWER(pp.address) = LOWER(%s)")
            params.append(addr)
        owner_filter = ""
        if not is_mgr:
            owner_filter = (
                " AND EXISTS (SELECT 1 FROM permits up WHERE up.applicant_user_id = %s "
                "AND (up.id = ps.permit_id "
                "OR (up.status IN ('approved', 'issued', 'closed') AND ("
                "(pp.parcel_id <> '' AND LOWER(up.parcel_id) = LOWER(pp.parcel_id)) "
                "OR (pp.address <> '' AND LOWER(up.property_address) = LOWER(pp.address))))))"
            )
            params.append(user["id"])
        rows = conn.execute(
            "SELECT ps.id, ps.survey_type, ps.survey_date, ps.surveyor_name, ps.filename, "
            "       ps.created_at, p.permit_number "
            "FROM property_surveys ps "
            "JOIN permit_parcels pp ON pp.id = ps.property_id "
            "LEFT JOIN permits p ON p.id = ps.permit_id "
            f"WHERE ({' OR '.join(clauses)}){owner_filter} "
            "ORDER BY COALESCE(ps.survey_date, ps.created_at::date) DESC, ps.id DESC",
            params,
        ).fetchall()
    if not rows:
        return {"count": 0, "latest": None}
    top = rows[0]
    yr = top[2].year if top[2] else (top[5].year if top[5] else None)
    return {
        "count": len(rows),
        "latest": {
            "id": top[0],
            "survey_type": top[1],
            "survey_date": top[2].isoformat() if top[2] else None,
            "year": yr,
            "surveyor_name": top[3] or "",
            "filename": top[4] or "",
            "permit_number": top[6] or "",
        },
    }


@router.post("/parcels/{parcel_db_id}/surveys", status_code=201)
async def upload_historical_survey(
    parcel_db_id: int,
    file: UploadFile = File(...),
    survey_type: str = Form("boundary", max_length=64),
    survey_date: str = Form("", max_length=32),
    surveyor_name: str = Form("", max_length=200),
    notes: str = Form("", max_length=2000),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Uploading parcel surveys")
    stype = survey_type.strip().lower()
    if stype not in _VALID_SURVEY_TYPES:
        stype = "other"
    parsed_date = None
    if survey_date.strip():
        try:
            parsed_date = date.fromisoformat(survey_date.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Survey date must be YYYY-MM-DD")
    raw = await file.read(MAX_PERMIT_DOC_BYTES + 1)
    if not raw or len(raw) > MAX_PERMIT_DOC_BYTES:
        raise HTTPException(status_code=400, detail="File is empty or exceeds max size")

    def _store_survey() -> dict:
        with pool.connection() as conn:
            exists = conn.execute("SELECT id FROM permit_parcels WHERE id = %s", (parcel_db_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Parcel not found")
        orig_name = _SAFE_FILENAME_RE.sub("_", os.path.basename(file.filename or "survey.pdf")) or "survey.pdf"
        ctype = validate_document_upload(orig_name, raw, allowed_exts=ALLOWED_PERMIT_DOCUMENT_EXTS)
        obj_key = tenant_object_key(f"surveys/{parcel_db_id}/{uuid.uuid4().hex}_{orig_name}")
        with staged_object(_storage(), _bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):
            with pool.connection() as conn:
                row = conn.execute(
                    "INSERT INTO property_surveys "
                    "(property_id, permit_id, survey_type, survey_date, surveyor_name, filename, content_type, size_bytes, object_key, notes, uploaded_by) "
                    "VALUES (%s, NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "RETURNING id, property_id, permit_id, survey_type, survey_date, surveyor_name, filename, notes, uploaded_by, created_at",
                    (parcel_db_id, stype, parsed_date, surveyor_name.strip(), orig_name, ctype, len(raw), obj_key, notes.strip(), user["username"]),
                ).fetchone()
                record_audit(
                    user["username"],
                    "permits.survey_uploaded",
                    "property_surveys",
                    str(row[0]),
                    f"Uploaded {stype} survey {orig_name} for parcel #{parcel_db_id}",
                    conn=conn,
                )
        return {
            "id": row[0],
            "property_id": row[1],
            "permit_id": row[2],
            "permit_number": "",
            "survey_type": row[3],
            "survey_date": row[4].isoformat() if row[4] else None,
            "surveyor_name": row[5] or "",
            "filename": row[6] or "",
            "notes": row[7] or "",
            "uploaded_by": row[8] or "",
            "created_at": row[9].isoformat() if row[9] else None,
        }

    return await run_in_threadpool(_store_survey)


@router.get("/surveys/{survey_id}/download")
def download_property_survey(
    survey_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT filename, content_type, object_key, property_id, permit_id FROM property_surveys WHERE id = %s",
            (survey_id,),
        ).fetchone()
        if not row or not row[2]:
            raise HTTPException(status_code=404, detail="Survey file not found")
        if not has_permission(user, "permits.manage"):
            owns = conn.execute(
                "SELECT 1 FROM permits p "
                "JOIN permit_parcels pp ON pp.id = %s "
                "WHERE p.applicant_user_id = %s "
                "  AND (p.id = %s "
                "    OR (p.status IN ('approved', 'issued', 'closed') AND ("
                "      (pp.parcel_id <> '' AND LOWER(p.parcel_id) = LOWER(pp.parcel_id)) "
                "      OR (pp.address <> '' AND LOWER(p.property_address) = LOWER(pp.address))))) "
                "LIMIT 1",
                (row[3], user["id"], row[4]),
            ).fetchone()
            if not owns:
                raise HTTPException(status_code=403, detail="Access denied")
    from ..storage import get_object_or_404, read_object_limited, safe_inline_media_type
    resp = get_object_or_404(_bucket(), row[2], detail="Survey file not found in storage")
    try:
        data = read_object_limited(resp, 50 * 1024 * 1024, detail="Document exceeds size limit")
    finally:
        resp.close()
        resp.release_conn()
    safe_name = _SAFE_FILENAME_RE.sub("_", row[0] or "survey.pdf").strip("._") or "survey.pdf"
    media_type, disp = safe_inline_media_type(data, row[1])
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{permit_id}/documents/{doc_id}/download")
def download_permit_document(
    permit_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        row = conn.execute(
            "SELECT filename, content_type, object_key FROM permit_documents "
            "WHERE id = %s AND permit_id = %s",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")

    from ..storage import get_object_or_404, read_object_limited, safe_inline_media_type
    obj = get_object_or_404(_bucket(), row[2], detail="Document file not found in storage")
    try:
        data = read_object_limited(obj, 50 * 1024 * 1024, detail="Document exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()

    safe_fn = _SAFE_FILENAME_RE.sub("_", row[0] or "document").strip("._") or "document"
    media_type, disp = safe_inline_media_type(data, row[1])
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.patch("/{permit_id}/documents/{doc_id}/supersede")
def toggle_supersede_document(
    permit_id: int,
    doc_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Toggling permit document superseded status")
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE permit_documents SET is_superseded = NOT is_superseded "
            "WHERE id = %s AND permit_id = %s RETURNING id, title, filename, is_superseded",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        updated = _get_permit_or_404(conn, permit_id, include_internal=True)
        record_audit(
            user["username"],
            "permits.document_supersede_toggled",
            "permit_documents",
            str(doc_id),
            f"{'Superseded' if row[3] else 'Restored'} {row[1]} ({row[2]}) on permit #{permit_id}",
            conn=conn,
        )
    state_label = "Marked Superseded" if row[3] else "Restored from Superseded"
    _notify_permit_staff(
        "permits_documents",
        updated,
        f"Document {state_label}",
        f"File: {row[1]} ({row[2]})",
        user["username"],
        request=request,
    )
    return updated


@router.delete("/{permit_id}/documents/{doc_id}")
def delete_permit_document(
    permit_id: int,
    doc_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    require_not_demo_mode("Deleting permit documents")
    object_key_to_remove = ""
    with pool.connection() as conn, conn.transaction():
        locked_row = conn.execute(
            "SELECT status, as_built_status FROM permits WHERE id = %s FOR UPDATE",
            (permit_id,),
        ).fetchone()
        if not locked_row:
            raise HTTPException(status_code=404, detail="Permit not found")
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        is_mgr = has_permission(user, "permits.manage")
        if not is_mgr and locked_row[0] not in ("submitted", "needs_info"):
            raise HTTPException(status_code=400, detail="Documents cannot be removed after review approval")
        if not is_mgr:
            doc_owner = conn.execute(
                "SELECT uploaded_by FROM permit_documents WHERE id = %s AND permit_id = %s",
                (doc_id, permit_id),
            ).fetchone()
            if not doc_owner:
                raise HTTPException(status_code=404, detail="Document not found")
            if (doc_owner[0] or "") != user["username"]:
                raise HTTPException(status_code=403, detail="You can only remove documents that you uploaded")
        row = conn.execute(
            "DELETE FROM permit_documents WHERE id = %s AND permit_id = %s "
            "RETURNING object_key, doc_category, title, filename",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        object_key_to_remove = row[0] or ""
        conn.execute(
            "DELETE FROM property_surveys WHERE permit_id = %s AND object_key = %s",
            (permit_id, object_key_to_remove),
        )
        conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (permit_id,))
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Document Removed', %s, %s)",
            (permit_id, user["username"], f"{row[1]}: {row[2]} ({row[3]})"),
        )
        record_audit(
            user["username"],
            "permits.document_deleted",
            "permits",
            permit_id,
            f"Deleted {row[1]}: {row[2]} ({row[3]})",
            conn=conn,
        )
        updated = _get_permit_or_404(conn, permit_id, include_internal=is_mgr)
    if object_key_to_remove:
        _remove_storage_objects([object_key_to_remove])
    _notify_permit_staff(
        "permits_documents",
        updated,
        "Document Removed",
        f"Category: {row[1]}\nFile: {row[2]} ({row[3]})",
        user["username"],
        request=request,
    )
    return updated


@router.get("/{permit_id}/pdf")
def get_permit_pdf(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>PERMIT {_xml_escape(str(permit['permit_number'] or ''))}</b>", styles["Title"]),
        Paragraph(f"Status: <b>{_xml_escape(str(permit['status'] or '').replace('_', ' ').title())}</b>", styles["Normal"]),
        Spacer(1, 12),
    ]
    rows = [
        ["Permit Type", permit["permit_type_name"]],
        ["Permit Use", permit["permit_use_name"]],
        ["Project Name", permit.get("project_name") or "—"],
        ["Applicant", permit["applicant_name"]],
        ["Email / Phone", f"{permit['applicant_email'] or '—'} / {permit['applicant_phone'] or '—'}"],
        ["Property Address", permit["property_address"]],
        ["Building / Suite", f"{permit['building_name'] or '—'} / {permit['suite_name'] or '—'}"],
        ["Parcel ID / Owner", f"{permit['parcel_id'] or '—'} / {permit['owner_name'] or '—'}"],
        ["Contractor", f"{permit['contractor_name'] or '—'} (Lic: {permit['contractor_license'] or '—'})"],
        ["Estimated Value", permit["estimated_value"] or "—"],
        ["Fee / Payment", f"{permit['fee_amount'] or 'TBD'} ({permit['payment_status']})"],
        ["Submitted", permit["created_at"] or "—"],
        ["Issued / Closed", f"{permit['issued_at'] or '—'} / {permit['closed_at'] or '—'}"],
    ]
    tbl = Table(rows, colWidths=[140, 360])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl)
    if permit["project_description"]:
        story.extend([Spacer(1, 12), Paragraph("<b>Project Description</b>", styles["Heading3"]), Paragraph(_xml_escape(str(permit["project_description"])), styles["Normal"])])
    custom_data = permit.get("custom_data") or {}
    if custom_data:
        with pool.connection() as conn:
            cf_row = conn.execute("SELECT custom_fields FROM permit_types WHERE id = %s", (permit["permit_type_id"],)).fetchone()
        cf_defs = list(cf_row[0]) if cf_row and isinstance(cf_row[0], list) else []
        cf_by_key = {f.get("key"): f for f in cf_defs if isinstance(f, dict) and f.get("key")}
        ordered_keys = [f["key"] for f in cf_defs if isinstance(f, dict) and f.get("key") in custom_data]
        for k in custom_data:
            if k not in ordered_keys:
                ordered_keys.append(k)
        if ordered_keys:
            story.extend([Spacer(1, 12), Paragraph("<b>Supplemental Application Details</b>", styles["Heading3"])])
            for k in ordered_keys:
                fdef = cf_by_key.get(k, {})
                lbl = fdef.get("label") or k.replace("_", " ").title()
                ftype = fdef.get("type") or "text"
                val = custom_data.get(k)
                if ftype == "yes_no_explain" and isinstance(val, dict):
                    ans = str(val.get("answer") or "—").upper()
                    exp = str(val.get("explanation") or "").strip()
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}:</b> {_xml_escape(ans)}", styles["Normal"]))
                    if exp:
                        story.append(Paragraph(_xml_escape(exp), styles["Normal"]))
                    story.append(Spacer(1, 4))
                elif ftype == "impervious_table" and isinstance(val, dict):
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}</b>", styles["Normal"]))
                    row_names = fdef.get("rows") or list(val.keys())
                    t_rows = [["Surface", "Existing (sq ft)", "Proposed (sq ft)", "Change (sq ft)"]]
                    for rname in row_names:
                        rv = val.get(rname) if isinstance(val.get(rname), dict) else {}
                        t_rows.append([
                            str(rname),
                            str(rv.get("existing") or "—"),
                            str(rv.get("proposed") or "—"),
                            str(rv.get("change") or "—"),
                        ])
                    ct = Table(t_rows, colWidths=[200, 100, 100, 100])
                    ct.setStyle(TableStyle([
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]))
                    story.append(ct)
                    story.append(Spacer(1, 6))
                else:
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}:</b> {_xml_escape(str(val or '—'))}", styles["Normal"]))
                    story.append(Spacer(1, 4))
    if permit.get("linked_permits"):
        story.extend([Spacer(1, 12), Paragraph("<b>Linked / Project Permits</b>", styles["Heading3"])])
        for lp in permit["linked_permits"]:
            rel_lbl = "Prerequisite" if lp["direction"] == "prerequisite" else ("Enables" if lp["direction"] == "enables" else "Related")
            story.append(Paragraph(
                f"• [{rel_lbl}] {_xml_escape(str(lp['permit_number']))} — {_xml_escape(str(lp['permit_type_name']))} ({_xml_escape(str(lp['status']))})",
                styles["Normal"],
            ))
    if permit["review_notes"]:
        story.extend([Spacer(1, 12), Paragraph("<b>Staff Review Notes</b>", styles["Heading3"]), Paragraph(_xml_escape(str(permit["review_notes"])), styles["Normal"])])
    if permit.get("workflow_steps"):
        story.extend([Spacer(1, 12), Paragraph("<b>Workflow Reviews</b>", styles["Heading3"])])
        for w in permit["workflow_steps"]:
            notes_part = f" — {_xml_escape(str(w['notes']))}" if w["notes"] else ""
            story.append(Paragraph(
                f"• {_xml_escape(str(w['step_name'] or ''))} ({_xml_escape(str(w['department'] or 'General'))}): {_xml_escape(str(w['status'] or ''))}{notes_part}",
                styles["Normal"],
            ))
    if permit.get("inspections"):
        story.extend([Spacer(1, 12), Paragraph("<b>Inspections</b>", styles["Heading3"])])
        for ins in permit["inspections"]:
            notes_part = f" — {_xml_escape(str(ins['notes']))}" if ins["notes"] else ""
            story.append(Paragraph(
                f"• {_xml_escape(str(ins['inspection_type'] or ''))} ({_xml_escape(str(ins['scheduled_date'] or 'unscheduled'))}): {_xml_escape(str(ins['result'] or ''))}{notes_part}",
                styles["Normal"],
            ))
    base_url = resolve_tenant_base_url()
    verify_url = f"{base_url}/app/my-permits/{permit['id']}" if base_url else f"/app/my-permits/{permit['id']}"
    story.extend(_qr_verification_block(f"Permit {permit['permit_number']} ({permit['status'].replace('_', ' ').title()})", verify_url, styles))
    doc.build(story)
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_pnum}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{permit_id}/certificate-of-occupancy")
def get_certificate_of_occupancy(
    permit_id: int,
    force: bool = False,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)
    if permit["status"] not in ("issued", "closed"):
        raise HTTPException(
            status_code=400,
            detail="Certificate of Occupancy / Completion is only available after a permit is Issued or Closed.",
        )
    insps = permit.get("inspections") or []
    is_mgr = has_permission(user, "permits.manage")
    latest_by_type: dict[str, dict] = {}
    for idx, i in enumerate(insps):
        if i.get("result") == "cancelled":
            continue
        key = (i.get("inspection_type") or "").strip().lower() or f"__row_{idx}"
        latest_by_type[key] = i
    open_or_failed = [
        i for i in latest_by_type.values()
        if i.get("result") in ("failed", "scheduled", "partial")
    ]
    if open_or_failed and not (is_mgr and force):
        raise HTTPException(
            status_code=400,
            detail="All active inspections must pass before issuing Certificate of Occupancy / Completion.",
        )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>CERTIFICATE OF OCCUPANCY &amp; COMPLETION</b>", styles["Title"]),
        Paragraph(f"Permit Number: <b>{_xml_escape(str(permit['permit_number'] or ''))}</b>", styles["Normal"]),
        Spacer(1, 10),
        Paragraph(
            "This certifies that the work described under the permit below has been inspected and found to be in "
            "substantial compliance with applicable municipal ordinances and building codes.",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]
    rows = [
        ["Property Address", permit["property_address"] or "—"],
        ["Parcel ID / Owner", f"{permit['parcel_id'] or '—'} / {permit['owner_name'] or '—'}"],
        ["Applicant", permit["applicant_name"] or "—"],
        ["Permit Type / Use", f"{permit['permit_type_name']} — {permit['permit_use_name']}"],
        ["Contractor", f"{permit['contractor_name'] or '—'} (Lic: {permit['contractor_license'] or '—'})"],
        ["Permit Issued", (permit["issued_at"] or "")[:10] or "—"],
        ["Certificate Date", date.today().isoformat()],
    ]
    tbl = Table(rows, colWidths=[145, 355])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f6")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([tbl, Spacer(1, 14)])

    passed = [i for i in insps if i["result"] == "passed"]
    if passed:
        story.append(Paragraph("<b>Completed &amp; Passed Inspections</b>", styles["Heading2"]))
        insp_tbl_rows = [["Inspection Type", "Date", "Inspector", "Notes"]]
        for i in passed:
            insp_tbl_rows.append([
                i["inspection_type"],
                (i["completed_at"] or i["scheduled_date"] or "—")[:10],
                i["inspector"] or "—",
                i["notes"] or "Passed",
            ])
        itbl = Table(insp_tbl_rows, colWidths=[150, 85, 110, 155])
        itbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([itbl, Spacer(1, 18)])

    story.append(Paragraph("Authorized Municipal Official: _______________________________   Date: _______________", styles["Normal"]))
    doc.build(story)
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_pnum}-certificate.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


