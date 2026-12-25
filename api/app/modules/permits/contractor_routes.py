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

"""Contractor licences, self-registration and their insurance and other documents."""
import io
import os
import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from psycopg import sql
from psycopg.errors import UniqueViolation

from ...env import settings as env_settings
from ...dates import parse_optional_date
from ...civic_time import city_today
from ...audit import record_audit
from ...pdf_accessibility.remediate import stored_file_problems
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...mail import send_notification_email
from ...storage import (
    document_bucket,
    document_storage,
    get_object_or_404,
    remove_storage_objects,
    safe_inline_media_type,
    staged_object,
    validate_document_upload,
)
from ...tenancy import tenant_object_key
from . import queries
from .models import (
    CONTRACTOR_STATUSES,
    ContractorIn,
    ContractorPatch,
    ContractorSelfPatchIn,
    ContractorSelfRegisterIn,
)
from .contractors import (
    _CONTRACTOR_COLS,
    attach_contractor_documents,
    check_contractor_compliance,
    row_to_contractor,
    sync_contractor_active_coi,
)
from ... import rate_limit, storage, tenancy
from ...paging import PAGE_SIZE, Limit, Offset, cut_page
from ...rows import Conn, Row, returned_row

MAX_PERMIT_DOC_BYTES = env_settings.max_permit_doc_bytes
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()


@router.get("/contractors/check")
def check_contractor_license(
    license: Annotated[str, Query(max_length=500)] = "",
    contractor_id: int | None = None,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        return check_contractor_compliance(
            conn,
            license,
            contractor_id=contractor_id,
            include_private=has_permission(user, "permits.manage"),
        )


@router.get("/contractors")
def list_contractors(
    response: Response,
    q: Annotated[str, Query(max_length=200)] = "",
    status: Annotated[str, Query(max_length=64)] = "",
    _: dict = Depends(require_permission("permits.manage")),
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
):
    st = status.strip().lower()
    with pool.connection() as conn:
        rows = queries.contractors_in_order(conn, q.strip(), st, limit=limit + 1, offset=offset)
        rows = cut_page(response, rows, limit, offset)
        today = city_today(conn)
        items = [row_to_contractor(r, today) for r in rows]
        attach_contractor_documents(conn, items)
    return items


@router.get("/contractors/registered")
def list_registered_contractors(
    response: Response,
    q: Annotated[str, Query(max_length=200)] = "",
    _: dict = Depends(require_permission("permits.submit", "permits.manage")),
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
):
    """Lightweight directory of active registered contractors (including whether COI is on file) for permit applications."""
    ql = f"%{q.strip()}%"
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM contractor_licenses "
                "WHERE status = 'active' "
                "AND (%s = '%%' OR license_number ILIKE %s OR business_name ILIKE %s) "
                "ORDER BY business_name ASC, id ASC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (ql, ql, ql, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    today = city_today()
    out = []
    for r in rows:
        c = row_to_contractor(r, today)
        out.append({
            "id": c["id"],
            "license_number": c["license_number"],
            "business_name": c["business_name"],
            "license_type": c["license_type"],
            "coi_on_file": c["coi_on_file"],
            "compliant": c["compliant"],
        })
    return out


def _find_user_contractor_row(conn: Conn, user: dict, *, for_update: bool = False) -> Row | None:
    """Look up the contractor_licenses row linked to `user` (by user_id, or by verified email)."""
    lock = " FOR UPDATE" if for_update else ""
    row = conn.execute(
        sql.SQL(f"SELECT {{}} FROM contractor_licenses WHERE user_id = %s LIMIT 1{lock}").format(sql.SQL(_CONTRACTOR_COLS)),
        (user["id"],),
    ).fetchone()
    if row:
        return row
    u_email = (user.get("email") or "").strip()
    if u_email and user.get("email_verified"):
        row = conn.execute(
            sql.SQL(
                f"SELECT {{}} FROM contractor_licenses "
                f"WHERE user_id IS NULL AND LOWER(email) = LOWER(%s) "
                f"ORDER BY id ASC LIMIT 1{lock}"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (u_email,),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE contractor_licenses SET user_id = %s, updated_at = now() WHERE id = %s",
                (user["id"], row["id"]),
            )
            return row
    return None


def _own_contact_email(user: dict, asked: str | None, current: str) -> str:
    """The address for the city's notices to a contractor who edits their own registration.

    Only the verified address of the account may be put there. An address staff entered stays until then.
    """
    verified = (user.get("email") or "").strip() if user.get("email_verified") else ""
    asked = (asked or "").strip()
    if not asked or asked.lower() == current.lower():
        return current or verified
    if asked.lower() != verified.lower():
        raise HTTPException(
            status_code=400,
            detail="Use the verified email address of your account. To use another one, change and verify it in your account settings first.",
        )
    return verified


@router.get("/contractors/mine")
def get_my_contractor_profile(user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    """Return the signed-in user's linked contractor registration, if any."""
    with pool.connection() as conn, conn.transaction():
        row = _find_user_contractor_row(conn, user)
        if not row:
            return {"contractor": None}
        c = row_to_contractor(row, city_today(conn))
        if not has_permission(user, "permits.manage"):
            c["notes"] = ""
        attach_contractor_documents(conn, [c])
        return {"contractor": c}


@router.post("/contractors/mine", status_code=201)
def self_register_contractor(
    body: ContractorSelfRegisterIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor account to submit a new contractor registration (pending staff approval)."""
    require_not_demo_mode("Registering contractor profiles")
    lic = body.license_number.strip()
    biz = body.business_name.strip()
    if not lic or not biz:
        raise HTTPException(status_code=400, detail="License number and business name are required")
    lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD")
    ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD")
    bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD")

    with pool.connection() as conn, conn.transaction():
        existing = _find_user_contractor_row(conn, user)
        if existing:
            raise HTTPException(status_code=409, detail="Your account already has a contractor registration")
        dup = conn.execute(
            "SELECT id FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)",
            (lic,),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail=f"Contractor license '{lic}' is already registered")
        try:
            row = conn.execute(
                sql.SQL(
                    "INSERT INTO contractor_licenses "
                    "(license_number, business_name, license_type, contact_name, email, phone, address, "
                    " license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
                    " bond_amount, bond_expires_at, status, user_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s) "
                    "RETURNING {}"
                ).format(sql.SQL(_CONTRACTOR_COLS)),
                (
                    lic, biz, body.license_type.strip() or "General Contractor",
                    body.contact_name.strip(), _own_contact_email(user, None, ""),
                    body.phone.strip(), body.address.strip(),
                    lic_exp, body.insurance_carrier.strip(), body.insurance_policy_no.strip(), ins_exp,
                    body.bond_amount.strip(), bond_exp, user["id"],
                ),
            ).fetchone()
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail=f"Contractor license '{lic}' is already registered") from exc
        c = row_to_contractor(row, city_today(conn))
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_register", "contractor_licenses", str(c["id"]), f"{lic} ({biz})", conn=conn)
        send_notification_email(
            "permits_submitted",
            f"[DocketHall] New Contractor Registration Pending Review: {biz}",
            f"Contractor {biz} (License {lic}) was submitted by {user['username']} and is pending staff approval.",
            link_path="/app#contractors",
            request=request,
            conn=conn,
        )
    return {"contractor": c}


@router.patch("/contractors/mine")
def update_my_contractor_profile(
    body: ContractorSelfPatchIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor to update their registration; compliance-sensitive changes move status to pending."""
    require_not_demo_mode("Updating contractor profiles")
    with pool.connection() as conn, conn.transaction():
        cur = _find_user_contractor_row(conn, user, for_update=True)
        if not cur:
            raise HTTPException(status_code=404, detail="No contractor registration linked to your account")
        cur_status = (cur["status"] or "").strip().lower()
        if cur_status in ("revoked", "suspended"):
            raise HTTPException(
                status_code=403,
                detail=f"Your contractor registration is {cur_status} and cannot be modified online; please contact City Hall for reinstatement.",
            )
        lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD") if body.license_expires_at is not None else cur["license_expires_at"]
        ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD") if body.insurance_expires_at is not None else cur["insurance_expires_at"]
        bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD") if body.bond_expires_at is not None else cur["bond_expires_at"]
        compliance_changed = any([
            body.license_number is not None and body.license_number.strip() != (cur["license_number"] or ""),
            body.business_name is not None and body.business_name.strip() != (cur["business_name"] or ""),
            body.license_type is not None and body.license_type.strip() != (cur["license_type"] or ""),
            body.license_expires_at is not None and lic_exp != cur["license_expires_at"],
            body.insurance_carrier is not None and body.insurance_carrier.strip() != (cur["insurance_carrier"] or ""),
            body.insurance_policy_no is not None and body.insurance_policy_no.strip() != (cur["insurance_policy_no"] or ""),
            body.insurance_expires_at is not None and ins_exp != cur["insurance_expires_at"],
            body.bond_amount is not None and body.bond_amount.strip() != (cur["bond_amount"] or ""),
            body.bond_expires_at is not None and bond_exp != cur["bond_expires_at"],
        ])
        next_status = "pending" if compliance_changed else cur["status"]
        contact_email = _own_contact_email(user, body.email, (cur["email"] or "").strip())
        try:
            row = conn.execute(
                sql.SQL(
                    "UPDATE contractor_licenses SET "
                    "license_number = COALESCE(%s, license_number), "
                    "business_name = COALESCE(%s, business_name), "
                    "license_type = COALESCE(%s, license_type), "
                    "contact_name = COALESCE(%s, contact_name), "
                    "email = %s, "
                    "phone = COALESCE(%s, phone), "
                    "address = COALESCE(%s, address), "
                    "license_expires_at = %s, "
                    "insurance_carrier = COALESCE(%s, insurance_carrier), "
                    "insurance_policy_no = COALESCE(%s, insurance_policy_no), "
                    "insurance_expires_at = %s, "
                    "bond_amount = COALESCE(%s, bond_amount), "
                    "bond_expires_at = %s, "
                    "status = %s, "
                    "updated_at = now() "
                    "WHERE id = %s "
                    "RETURNING {}"
                ).format(sql.SQL(_CONTRACTOR_COLS)),
                (
                    body.license_number.strip() if body.license_number is not None else None,
                    body.business_name.strip() if body.business_name is not None else None,
                    body.license_type.strip() if body.license_type is not None else None,
                    body.contact_name.strip() if body.contact_name is not None else None,
                    contact_email,
                    body.phone.strip() if body.phone is not None else None,
                    body.address.strip() if body.address is not None else None,
                    lic_exp,
                    body.insurance_carrier.strip() if body.insurance_carrier is not None else None,
                    body.insurance_policy_no.strip() if body.insurance_policy_no is not None else None,
                    ins_exp,
                    body.bond_amount.strip() if body.bond_amount is not None else None,
                    bond_exp,
                    next_status,
                    cur["id"],
                ),
            ).fetchone()
        except Exception as exc:
            if "unique" in str(exc).lower():
                raise HTTPException(status_code=409, detail="That license number is already registered") from exc
            raise
        c = row_to_contractor(row, city_today(conn))
        if not has_permission(user, "permits.manage"):
            c["notes"] = ""
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_update", "contractor_licenses", str(c["id"]), f"{c['license_number']} (status={next_status})", conn=conn)
        if compliance_changed:
            can_email = True
            if rate_limit.is_rate_limiting_enabled():
                tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
                can_email, _, _ = rate_limit.rate_limiter.check("contractor_coi_email", f"{tenant}:{c['id']}", 2, 3600)
            if can_email:
                send_notification_email(
                    "permits_submitted",
                    f"[DocketHall] Contractor Registration Updated (Pending Review): {c['business_name']}",
                    f"Contractor {c['business_name']} ({c['license_number']}) updated license/insurance details and is pending review.",
                    link_path="/app#contractors",
                    request=request,
                    conn=conn,
                )
    return {"contractor": c}


MAX_SELF_CONTRACTOR_DOCS = 20


@router.post("/contractors/mine/coi", status_code=201)
async def upload_my_contractor_coi(
    request: Request,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor to upload an updated Certificate of Insurance (sets status to pending for verification)."""
    # audit-exempt: _store_contractor_coi_doc calls record_audit()
    require_not_demo_mode("Uploading contractor COI")
    def _find_contractor_preflight() -> int:
        with pool.connection() as conn, conn.transaction():
            cur = _find_user_contractor_row(conn, user)
            if not cur:
                raise HTTPException(status_code=404, detail="No contractor registration linked to your account")
            cur_status = (cur["status"] or "").strip().lower()
            if cur_status in ("revoked", "suspended"):
                raise HTTPException(
                    status_code=403,
                    detail=f"Your contractor registration is {cur_status} and cannot be updated online; please contact City Hall for reinstatement.",
                )
            cid_val = cur["id"]
            doc_cnt = returned_row(conn.execute(
                "SELECT COUNT(*) FROM contractor_documents WHERE contractor_id = %s",
                (cid_val,),
            ))[0]
            if doc_cnt >= MAX_SELF_CONTRACTOR_DOCS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Maximum of {MAX_SELF_CONTRACTOR_DOCS} uploaded documents per contractor reached",
                )
            return cid_val

    cid = await run_in_threadpool(_find_contractor_preflight)
    c = await _store_contractor_coi_doc(
        cid,
        file,
        "Certificate of Insurance",
        True,
        user,
        max_docs=MAX_SELF_CONTRACTOR_DOCS,
        set_pending_status=True,
        reject_suspended=True,
    )
    if not has_permission(user, "permits.manage"):
        c["notes"] = ""

    can_email = True
    if rate_limit.is_rate_limiting_enabled():
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        can_email, _, _ = rate_limit.rate_limiter.check("contractor_coi_email", f"{tenant}:{cid}", 2, 3600)
    if can_email:
        await run_in_threadpool(
            send_notification_email,
            "permits_submitted",
            f"[DocketHall] Contractor COI Uploaded (Pending Review): {c['business_name']}",
            f"Contractor {c['business_name']} ({c['license_number']}) uploaded a new Certificate of Insurance for verification.",
            link_path="/app#contractors",
            request=request,
        )
    return {"contractor": c}


@router.get("/contractors/{contractor_id}/permits")
def list_contractor_permits(
    contractor_id: int,
    response: Response,
    limit: Limit = 50,
    offset: Offset = 0,
    _: dict = Depends(require_permission("permits.manage")),
):
    """Return permits linked to a contractor registration."""
    with pool.connection() as conn:
        c_row = conn.execute(
            "SELECT id, license_number FROM contractor_licenses WHERE id = %s",
            (contractor_id,),
        ).fetchone()
        if not c_row:
            raise HTTPException(status_code=404, detail="Contractor not found")
        lic = (c_row["license_number"] or "").strip()
        rows = conn.execute(
            "SELECT id, permit_number, permit_type_name, property_address, status, created_at "
            "FROM permits "
            "WHERE contractor_id = %s OR (contractor_id IS NULL AND %s <> '' AND LOWER(contractor_license) = LOWER(%s)) "
            "ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            (contractor_id, lic, lic, limit + 1, offset),
        ).fetchall()
    rows = cut_page(response, rows, limit, offset)
    return [
        {
            "id": r["id"],
            "permit_number": r["permit_number"],
            "permit_type_name": r["permit_type_name"],
            "property_address": r["property_address"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


def add_contractor(body: ContractorIn, user: dict) -> dict:
    """Add a contractor license to the registry."""
    lic = body.license_number.strip()
    biz = body.business_name.strip()
    if not lic or not biz:
        raise HTTPException(status_code=400, detail="License number and business name are required")
    status = body.status.strip().lower()
    if status not in CONTRACTOR_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid contractor status")
    lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD")
    ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD")
    bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD")

    with pool.connection() as conn:
        exists = conn.execute(
            "SELECT id FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)",
            (lic,),
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail=f"License number {lic} already exists")
        try:
            row = returned_row(conn.execute(
                "INSERT INTO contractor_licenses "
                "(license_number, business_name, license_type, contact_name, email, phone, address, "
                " license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
                " bond_amount, bond_expires_at, status, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                f"RETURNING {_CONTRACTOR_COLS}",
                (
                    lic,
                    biz,
                    body.license_type.strip() or "General Contractor",
                    body.contact_name.strip(),
                    body.email.strip(),
                    body.phone.strip(),
                    body.address.strip(),
                    lic_exp,
                    body.insurance_carrier.strip(),
                    body.insurance_policy_no.strip(),
                    ins_exp,
                    body.bond_amount.strip(),
                    bond_exp,
                    status,
                    body.notes.strip(),
                ),
            ))
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail=f"License number {lic} already exists") from exc
    record_audit(user["username"], "permits.contractor_create", "contractor_licenses", str(row["id"]), f"{lic} ({biz})")
    return row_to_contractor(row, city_today())


@router.post("/contractors", status_code=201)
def create_contractor(body: ContractorIn, user: dict = Depends(require_permission("permits.manage"))):
    return add_contractor(body, user)


def edit_contractor(contractor_id: int, body: ContractorPatch, user: dict) -> dict:
    """Change a contractor license. Fields left as None stay."""
    if body.status is not None and body.status.strip().lower() not in CONTRACTOR_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid contractor status")
    with pool.connection() as conn, conn.transaction():
        cur = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s FOR UPDATE").format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD") if body.license_expires_at is not None else cur["license_expires_at"]
        ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD") if body.insurance_expires_at is not None else cur["insurance_expires_at"]
        bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD") if body.bond_expires_at is not None else cur["bond_expires_at"]
        try:
            row = conn.execute(
                "UPDATE contractor_licenses SET "
                "license_number = COALESCE(%s, license_number), "
                "business_name = COALESCE(%s, business_name), "
                "license_type = COALESCE(%s, license_type), "
                "contact_name = COALESCE(%s, contact_name), "
                "email = COALESCE(%s, email), "
                "phone = COALESCE(%s, phone), "
                "address = COALESCE(%s, address), "
                "license_expires_at = %s, "
                "insurance_carrier = COALESCE(%s, insurance_carrier), "
                "insurance_policy_no = COALESCE(%s, insurance_policy_no), "
                "insurance_expires_at = %s, "
                "bond_amount = COALESCE(%s, bond_amount), "
                "bond_expires_at = %s, "
                "status = COALESCE(%s, status), "
                "notes = COALESCE(%s, notes), "
                "updated_at = now() "
                "WHERE id = %s "
                f"RETURNING {_CONTRACTOR_COLS}",
                (
                    body.license_number.strip() if body.license_number is not None else None,
                    body.business_name.strip() if body.business_name is not None else None,
                    body.license_type.strip() if body.license_type is not None else None,
                    body.contact_name.strip() if body.contact_name is not None else None,
                    body.email.strip() if body.email is not None else None,
                    body.phone.strip() if body.phone is not None else None,
                    body.address.strip() if body.address is not None else None,
                    lic_exp,
                    body.insurance_carrier.strip() if body.insurance_carrier is not None else None,
                    body.insurance_policy_no.strip() if body.insurance_policy_no is not None else None,
                    ins_exp,
                    body.bond_amount.strip() if body.bond_amount is not None else None,
                    bond_exp,
                    body.status.strip().lower() if body.status is not None else None,
                    body.notes.strip() if body.notes is not None else None,
                    contractor_id,
                ),
            ).fetchone()
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="Contractor license number already exists") from None
        record_audit(user["username"], "permits.contractor_update", "contractor_licenses", str(contractor_id), f"Updated contractor #{contractor_id}", conn=conn)
    return row_to_contractor(row, city_today())


@router.patch("/contractors/{contractor_id}")
def update_contractor(
    contractor_id: int,
    body: ContractorPatch,
    user: dict = Depends(require_permission("permits.manage")),
):
    return edit_contractor(contractor_id, body, user)


@router.delete("/contractors/{contractor_id}")
def delete_contractor(contractor_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting contractors")
    with pool.connection() as conn, conn.transaction():
        lic_row = conn.execute(
            "SELECT coi_object_key FROM contractor_licenses WHERE id = %s FOR UPDATE",
            (contractor_id,),
        ).fetchone()
        if not lic_row:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        doc_keys = [
            r["object_key"]
            for r in conn.execute(
                "SELECT object_key FROM contractor_documents WHERE contractor_id = %s AND object_key <> '' FOR UPDATE",
                (contractor_id,),
            ).fetchall()
        ]
        keys = ([lic_row["coi_object_key"]] if lic_row["coi_object_key"] else []) + doc_keys
        row = conn.execute(
            "DELETE FROM contractor_licenses WHERE id = %s RETURNING id, license_number, business_name",
            (contractor_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Contractor license not found")
    if keys:
        remove_storage_objects(keys)
    record_audit(user["username"], "permits.contractor_delete", "contractor_licenses", str(contractor_id), f"Deleted {row['license_number']} ({row['business_name']})")
    return {"deleted": True, "id": contractor_id}


async def _store_contractor_coi_doc(  # noqa: C901
    contractor_id: int,
    file: UploadFile,
    doc_category: str,
    supersede_existing: bool,
    user: dict,
    *,
    max_docs: int | None = None,
    set_pending_status: bool = False,
    reject_suspended: bool = False,
) -> dict:
    require_not_demo_mode("Uploading contractor documents")
    data = await file.read(MAX_PERMIT_DOC_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_PERMIT_DOC_BYTES:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_PERMIT_DOC_BYTES // (1024 * 1024)} MB limit")
    orig_name = os.path.basename(file.filename or "coi.pdf")
    safe_name = _SAFE_FILENAME_RE.sub("_", orig_name) or "coi.pdf"
    ctype = validate_document_upload(orig_name, data)
    obj_key = tenant_object_key(f"contractors/{contractor_id}/{uuid.uuid4().hex[:12]}_{safe_name}")

    def _persist() -> dict:
        with pool.connection() as conn:
            exists = conn.execute("SELECT id FROM contractor_licenses WHERE id = %s", (contractor_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Contractor license not found")

        client = document_storage()
        with staged_object(client, document_bucket(), obj_key, io.BytesIO(data), length=len(data), content_type=ctype):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                locked = conn.execute(
                    "SELECT status FROM contractor_licenses WHERE id = %s FOR UPDATE",
                    (contractor_id,),
                ).fetchone()
                if not locked:
                    raise HTTPException(status_code=404, detail="Contractor license not found")
                locked_status = (locked["status"] or "").strip().lower()
                if reject_suspended and locked_status in ("revoked", "suspended"):
                    raise HTTPException(
                        status_code=403,
                        detail=f"Your contractor registration is {locked_status} and cannot be updated online; please contact City Hall for reinstatement.",
                    )
                if max_docs is not None:
                    doc_cnt = returned_row(conn.execute(
                        "SELECT COUNT(*) FROM contractor_documents WHERE contractor_id = %s",
                        (contractor_id,),
                    ))[0]
                    if doc_cnt >= max_docs:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Maximum of {max_docs} uploaded documents per contractor reached",
                        )
                max_round = returned_row(conn.execute(
                    "SELECT COALESCE(MAX(revision_round), 0) FROM contractor_documents WHERE contractor_id = %s AND doc_category = %s",
                    (contractor_id, doc_category),
                ))[0]
                next_round = int(max_round or 0) + 1
                if supersede_existing:
                    conn.execute(
                        "UPDATE contractor_documents SET is_superseded = TRUE "
                        "WHERE contractor_id = %s AND doc_category = %s AND COALESCE(is_superseded, FALSE) = FALSE",
                        (contractor_id, doc_category),
                    )
                conn.execute(
                    "INSERT INTO contractor_documents "
                    "(contractor_id, doc_category, title, filename, content_type, size_bytes, object_key, uploaded_by, revision_round, is_superseded) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE)",
                    (contractor_id, doc_category, orig_name, orig_name, ctype, len(data), obj_key, user["username"], next_round),
                )
                sync_contractor_active_coi(conn, contractor_id)
                if set_pending_status:
                    row = conn.execute(
                        sql.SQL(
                            "UPDATE contractor_licenses SET status = 'pending', updated_at = now() "
                            "WHERE id = %s RETURNING {}"
                        ).format(sql.SQL(_CONTRACTOR_COLS)),
                        (contractor_id,),
                    ).fetchone()
                else:
                    row = conn.execute(
                        sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
                        (contractor_id,),
                    ).fetchone()
                c = row_to_contractor(row, city_today(conn))
                attach_contractor_documents(conn, [c])
                record_audit(user["username"], "permits.contractor_coi_upload", "contractor_licenses", str(contractor_id), f"Contractor #{contractor_id}: {orig_name} (v{next_round})", conn=conn)
        return c

    return await run_in_threadpool(_persist)


@router.post("/contractors/{contractor_id}/coi", status_code=201)
async def upload_contractor_coi(
    contractor_id: int,
    file: UploadFile = File(...),
    supersede_existing: bool = Form(True),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Uploading contractor COI")
    # audit-exempt: _store_contractor_coi_doc calls record_audit()
    return await _store_contractor_coi_doc(contractor_id, file, "Certificate of Insurance", supersede_existing, user)


@router.post("/contractors/{contractor_id}/documents", status_code=201)
async def upload_contractor_document(
    contractor_id: int,
    file: UploadFile = File(...),
    doc_category: str = Form("Certificate of Insurance", max_length=120),
    supersede_existing: bool = Form(True),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Uploading contractor documents")
    # audit-exempt: _store_contractor_coi_doc calls record_audit()
    return await _store_contractor_coi_doc(
        contractor_id, file, doc_category.strip() or "Certificate of Insurance", supersede_existing, user
    )


@router.get("/contractors/{contractor_id}/documents/{doc_id}/accessibility")
def check_contractor_document(contractor_id: int, doc_id: int, _: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT filename, object_key FROM contractor_documents WHERE id = %s AND contractor_id = %s",
            (doc_id, contractor_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    return stored_file_problems(row["object_key"], row["filename"])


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
