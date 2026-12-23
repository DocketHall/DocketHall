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
from psycopg import sql

from ..storage import remove_storage_objects
from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..db import pool
from .models import (
    ParcelIn,
)
from ..rows import returned_row

router = APIRouter()


@router.get("/parcels")
def list_parcels(
    q: str = "",
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    is_mgr = has_permission(user, "permits.manage")
    like = f"%{q.strip()}%"
    with pool.connection() as conn:
        if q.strip():
            if is_mgr:
                rows = conn.execute(
                    "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude "
                    "FROM permit_parcels "
                    "WHERE parcel_id ILIKE %s OR address ILIKE %s OR owner_name ILIKE %s OR building_name ILIKE %s "
                    "ORDER BY parcel_id ASC LIMIT 100",
                    (like, like, like, like),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude "
                    "FROM permit_parcels "
                    "WHERE parcel_id ILIKE %s OR address ILIKE %s OR building_name ILIKE %s "
                    "ORDER BY parcel_id ASC LIMIT 100",
                    (like, like, like),
                ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude "
                "FROM permit_parcels ORDER BY parcel_id ASC LIMIT 100"
            ).fetchall()
    return [
        {
            "id": r["id"], "parcel_id": r["parcel_id"], "address": r["address"], "building_name": r["building_name"],
            "suite_name": r["suite_name"], "owner_name": r["owner_name"] if is_mgr else "", "lot": r["lot"], "block": r["block"],
            "section": r["section"], "notes": r["notes"] if is_mgr else "", "zoning_district": r["zoning_district"] or "",
            "latitude": r["latitude"], "longitude": r["longitude"],
        }
        for r in rows
    ]


def save_parcel(body: ParcelIn, user: dict) -> dict:
    """Add a parcel, or change the sent fields of the one with this parcel ID."""
    pid = body.parcel_id.strip()
    if not pid:
        raise HTTPException(status_code=400, detail="Parcel ID is required")
    cols = ("address", "building_name", "suite_name", "owner_name", "lot", "block", "section", "notes", "zoning_district", "latitude", "longitude")
    values = {c: (v.strip() if isinstance(v := getattr(body, c), str) else v) for c in cols}
    # Saving a parcel ID that already exists changes only the fields that were sent.
    sent = [c for c in cols if c in body.model_fields_set and not (c in ("latitude", "longitude") and values[c] is None)]
    updates = sql.SQL(", ").join(
        sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c)) for c in (sent or ["parcel_id"])
    )
    with pool.connection() as conn:
        row = returned_row(conn.execute(
            sql.SQL(
                "INSERT INTO permit_parcels (parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (parcel_id) DO UPDATE SET {} "
                "RETURNING id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude"
            ).format(updates),
            (pid, *(values[c] for c in cols)),
        ))
    record_audit(user["username"], "permits.parcel_upserted", "permit_parcels", str(row["id"]), f"Parcel {pid}")
    return {
        "id": row["id"], "parcel_id": row["parcel_id"], "address": row["address"], "building_name": row["building_name"],
        "suite_name": row["suite_name"], "owner_name": row["owner_name"], "lot": row["lot"], "block": row["block"],
        "section": row["section"], "notes": row["notes"], "zoning_district": row["zoning_district"] or "",
        "latitude": row["latitude"], "longitude": row["longitude"],
    }


@router.post("/parcels", status_code=201)
def create_or_update_parcel(body: ParcelIn, user: dict = Depends(require_permission("permits.manage"))):
    return save_parcel(body, user)


@router.delete("/parcels/{parcel_pk}")
def delete_parcel(
    parcel_pk: int,
    delete_surveys: bool = False,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting parcels")
    orphaned_keys: list[str] = []
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM permit_parcels WHERE id = %s FOR UPDATE", (parcel_pk,)).fetchone():
            raise HTTPException(status_code=404, detail="Parcel not found")
        survey_keys = [
            r["object_key"]
            for r in conn.execute("SELECT object_key FROM property_surveys WHERE property_id = %s", (parcel_pk,)).fetchall()
        ]
        if survey_keys and not delete_surveys:
            raise HTTPException(
                status_code=409,
                detail=f"This parcel has {len(survey_keys)} survey record(s), which would be deleted with it.",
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
            + (f" and {len(survey_keys)} survey record(s)" if survey_keys else ""),
            conn=conn,
        )
        # A survey uploaded on a permit shares its stored file with the permit document, which stays.
        orphaned_keys = [
            r["k"]
            for r in conn.execute(
                "SELECT k FROM unnest(%s::text[]) AS k WHERE k <> '' "
                "AND NOT EXISTS (SELECT 1 FROM permit_documents d WHERE d.object_key = k) "
                "AND NOT EXISTS (SELECT 1 FROM property_surveys s WHERE s.object_key = k)",
                (survey_keys,),
            ).fetchall()
        ]
    if orphaned_keys:
        remove_storage_objects(orphaned_keys)
    return {"deleted": True, "id": parcel_pk}
