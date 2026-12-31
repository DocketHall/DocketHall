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

"""Parcel records."""

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation

from ....answers.paging import Search
from ....registry.file_use import remove_unused_files
from ....saving.ask_first import ask_to_delete, goes_too
from ....audit import record_audit
from ....auth.roles import has_permission
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from ....values.field_errors import field_error
from ....db.rows import Row
from ....saving.writes import insert_row, update_row
from .. import queries
from ..models import ParcelIn, ParcelPatch
from ....text.words import counted
from .property_links import link_permits_to_parcels
from ....answers import DeletedOut
from ..staff_answers import ParcelOut

router = APIRouter()

_COLUMNS = (
    "id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude"
)


@router.get("/parcels", response_model=list[ParcelOut], response_model_exclude_unset=True)
def list_parcels(
    q: Search = "",
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn:
        rows = queries.parcels_in_order(conn, q.strip(), by_owner=is_mgr)
    return [
        {
            "id": r["id"], "parcel_id": r["parcel_id"], "address": r["address"], "building_name": r["building_name"],
            "suite_name": r["suite_name"], "owner_name": r["owner_name"] if is_mgr else "", "lot": r["lot"], "block": r["block"],
            "section": r["section"], "notes": r["notes"] if is_mgr else "", "zoning_district": r["zoning_district"] or "",
            "latitude": r["latitude"], "longitude": r["longitude"],
        }
        for r in rows
    ]


def _parcel_answer(row: Row) -> dict:
    return {**row, "zoning_district": row["zoning_district"] or ""}


def _stripped(values: dict) -> dict:
    return {name: value.strip() if isinstance(value, str) else value for name, value in values.items()}


def add_parcel(body: ParcelIn, user: dict) -> dict:
    """Add a parcel. One that exists is refused, so that nobody replaces its owner or zoning by mistake."""
    try:
        with pool.connection() as conn, conn.transaction():
            row = insert_row(conn, "permit_parcels", _stripped(body.model_dump()), _COLUMNS)
            link_permits_to_parcels(conn)
            record_audit(user["username"], "permits.parcel_added", "permit_parcels", row["id"], f"Added parcel {row['parcel_id']}", conn=conn)
    except UniqueViolation:
        raise field_error(
            f"Parcel {body.parcel_id} already exists. To change it, open its property profile and select Edit Property.",
            "parcel_id", status_code=409,
        ) from None
    return _parcel_answer(row)


@router.post("/parcels", status_code=201, response_model=ParcelOut, response_model_exclude_unset=True)
def create_parcel(body: ParcelIn, user: dict = Depends(require_permission("permits.manage"))):
    return add_parcel(body, user)


@router.patch("/parcels/{parcel_pk}", response_model=ParcelOut, response_model_exclude_unset=True)
def update_parcel(parcel_pk: int, body: ParcelPatch, user: dict = Depends(require_permission("permits.manage"))):
    changes = _stripped(body.model_dump(exclude_none=True))
    if not changes:
        raise HTTPException(status_code=400, detail="No fields to update")
    with pool.connection() as conn, conn.transaction():
        row = update_row(conn, "permit_parcels", changes, {"id": parcel_pk}, _COLUMNS)
        if not row:
            raise HTTPException(status_code=404, detail="Parcel not found")
        link_permits_to_parcels(conn)
        record_audit(
            user["username"], "permits.parcel_updated", "permit_parcels", str(parcel_pk),
            f"Updated parcel {row['parcel_id']}: {', '.join(changes).replace('_', ' ')}", conn=conn,
        )
    return _parcel_answer(row)


@router.delete("/parcels/{parcel_pk}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_parcel(
    parcel_pk: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting parcels")
    with pool.connection() as conn, conn.transaction():
        parcel = conn.execute("SELECT parcel_id, address FROM permit_parcels WHERE id = %s FOR UPDATE", (parcel_pk,)).fetchone()
        if not parcel:
            raise HTTPException(status_code=404, detail="Parcel not found")
        survey_keys = [
            r["object_key"]
            for r in conn.execute("SELECT object_key FROM property_surveys WHERE property_id = %s", (parcel_pk,)).fetchall()
        ]
        ask_to_delete(
            f"parcel {parcel['parcel_id']}" + (f" ({parcel['address']})" if parcel["address"] else ""),
            because=[goes_too((len(survey_keys), "survey"))],
        )
        row = conn.execute("DELETE FROM permit_parcels WHERE id = %s RETURNING id, parcel_id, address", (parcel_pk,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Parcel not found")
        record_audit(
            user["username"],
            "permits.parcel_deleted",
            "permit_parcels",
            parcel_pk,
            f"Deleted parcel {row['parcel_id'] or ''} ({row['address'] or ''})".strip()
            + (f" and {counted(len(survey_keys), 'survey record')}" if survey_keys else ""),
            conn=conn,
        )
    # A survey uploaded on a permit shares its file with the permit's document, which stays.
    remove_unused_files(survey_keys)
    return {"deleted": True, "id": parcel_pk}
