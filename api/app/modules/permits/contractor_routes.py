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

"""The contractor registry: licence checks, the lists and staff changes."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from psycopg import sql
from psycopg.errors import UniqueViolation

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...civic_time import city_today
from ...dates import parse_optional_date
from ...db import pool
from ...mail import send_direct_email
from ...paging import PAGE_SIZE, Limit, Offset, cut_page
from ...rows import returned_row
from ...storage import remove_storage_objects
from . import contractor_document_routes, contractor_self_routes, queries
from .contractors import (
    _CONTRACTOR_COLS,
    approval_email,
    attach_contractor_documents,
    check_contractor_compliance,
    contractor_update_summary,
    refuse_approving_expired_license,
    refuse_blank_names,
    row_to_contractor,
)
from .licensing_staff import require_licensing_staff
from .revocation import follow_contractor_status
from .models import CONTRACTOR_STATUSES, ContractorIn, ContractorPatch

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
    _: dict = Depends(require_licensing_staff),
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
            "insurance_expired": bool(c["insurance_expires_at"]) and c["insurance_expires_at"] < today.isoformat(),
        })
    return out


# Included here because /contractors/mine must be registered before /contractors/{contractor_id}.
router.include_router(contractor_self_routes.router)


@router.get("/contractors/{contractor_id}/permits")
def list_contractor_permits(
    contractor_id: int,
    response: Response,
    limit: Limit = 50,
    offset: Offset = 0,
    _: dict = Depends(require_licensing_staff),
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
        refuse_approving_expired_license(conn, lic_exp, becomes=status)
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
def create_contractor(body: ContractorIn, user: dict = Depends(require_licensing_staff)):
    return add_contractor(body, user)


def edit_contractor(contractor_id: int, body: ContractorPatch, user: dict) -> dict:
    """Change a contractor license. Fields left as None stay."""
    new_status = body.status.strip().lower() if body.status is not None else None
    if new_status is not None and new_status not in CONTRACTOR_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid contractor status")
    refuse_blank_names(body.license_number, body.business_name)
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
        refuse_approving_expired_license(conn, lic_exp, was=cur["status"], becomes=new_status or cur["status"])
        try:
            row = returned_row(conn.execute(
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
                "license_checked = license_checked OR %s, "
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
                    new_status,
                    new_status not in (None, "pending"),
                    body.notes.strip() if body.notes is not None else None,
                    contractor_id,
                ),
            ))
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="Contractor license number already exists") from None
        follow_contractor_status(conn, contractor_id, new_status or cur["status"], actor=user["username"])
        contractor = row_to_contractor(row, city_today(conn))
        if cur["status"] == "pending" and row["status"] == "active" and row["email"]:
            subject, text = approval_email(contractor)
            send_direct_email([row["email"]], subject, text, link_path="/app/my-account/contractor", conn=conn)
        record_audit(user["username"], "permits.contractor_update", "contractor_licenses", str(contractor_id), contractor_update_summary(contractor_id, cur["status"], row["status"]), conn=conn)
    return contractor


@router.patch("/contractors/{contractor_id}")
def update_contractor(
    contractor_id: int,
    body: ContractorPatch,
    user: dict = Depends(require_licensing_staff),
):
    return edit_contractor(contractor_id, body, user)


@router.delete("/contractors/{contractor_id}")
def delete_contractor(contractor_id: int, user: dict = Depends(require_licensing_staff)):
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


router.include_router(contractor_document_routes.router)
