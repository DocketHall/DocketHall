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

from ....registry.file_use import remove_unused_files
from ....text.search_words import each_word
from ....saving.ask_first import ask_to_delete
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....values.civic_time import city_today
from ....db import pool
from ....answers.paging import Limit, Offset, PAGE_SIZE, Search, cut_page
from .. import queries
from . import document_routes as contractor_document_routes, self_routes as contractor_self_routes
from .licenses import (
    _CONTRACTOR_COLS,
    attach_contractor_documents,
    check_contractor_compliance,
    row_to_contractor,
)
from .changes import add_contractor, edit_contractor
from ..licensing_staff import require_licensing_staff
from ..renewals.bills import bills_that_stay, contractor_bill_start
from ..models import ContractorIn, ContractorPatch
from ....answers import DeletedOut
from ..staff_answers import ContractorCheckOut, ContractorOut, ContractorPermitOut, RegisteredContractorOut

router = APIRouter()

@router.get("/contractors/check", response_model=ContractorCheckOut, response_model_exclude_unset=True)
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


@router.get("/contractors", response_model=list[ContractorOut], response_model_exclude_unset=True)
def list_contractors(
    response: Response,
    q: Search = "",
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


@router.get("/contractors/registered", response_model=list[RegisteredContractorOut], response_model_exclude_unset=True)
def list_registered_contractors(
    response: Response,
    q: Search = "",
    _: dict = Depends(require_permission("permits.submit", "permits.manage")),
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
):
    """Lightweight directory of active registered contractors (including whether COI is on file) for permit applications."""
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM contractor_licenses "
                "WHERE status = 'active' "
                "AND concat_ws(' ', license_number, business_name) ILIKE ALL(%s) "
                "ORDER BY business_name ASC, id ASC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (each_word(q), limit + 1, offset),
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


@router.get(
    "/contractors/{contractor_id}/permits",
    response_model=list[ContractorPermitOut], response_model_exclude_unset=True,
)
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


@router.post("/contractors", status_code=201, response_model=ContractorOut, response_model_exclude_unset=True)
def create_contractor(body: ContractorIn, user: dict = Depends(require_licensing_staff)):
    # audit-exempt: add_contractor calls record_audit()
    return add_contractor(body, user)


@router.patch("/contractors/{contractor_id}", response_model=ContractorOut, response_model_exclude_unset=True)
def update_contractor(
    contractor_id: int,
    body: ContractorPatch,
    user: dict = Depends(require_licensing_staff),
):
    # audit-exempt: edit_contractor calls record_audit()
    return edit_contractor(contractor_id, body, user)


@router.delete("/contractors/{contractor_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_contractor(contractor_id: int, user: dict = Depends(require_licensing_staff)):
    require_not_demo_mode("Deleting contractors")
    with pool.connection() as conn, conn.transaction():
        lic_row = conn.execute(
            "SELECT coi_object_key, license_number, business_name FROM contractor_licenses WHERE id = %s FOR UPDATE",
            (contractor_id,),
        ).fetchone()
        if not lic_row:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        ask_to_delete(
            f"the registration of {lic_row['business_name']} (license {lic_row['license_number']})",
            because=["Its documents are deleted too. Permits that name this contractor stay.", bills_that_stay(conn, contractor_bill_start(contractor_id))],
        )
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
        record_audit(user["username"], "permits.contractor_delete", "contractor_licenses", str(contractor_id), f"Deleted {row['license_number']} ({row['business_name']})", conn=conn)
    remove_unused_files(keys)
    return {"deleted": True, "id": contractor_id}


router.include_router(contractor_document_routes.router)
