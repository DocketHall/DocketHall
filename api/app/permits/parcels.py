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

from ..agendas import _remove_storage_objects
from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..db import pool
from .models import (
    ParcelIn,
)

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
            "id": r[0], "parcel_id": r[1], "address": r[2], "building_name": r[3],
            "suite_name": r[4], "owner_name": r[5] if is_mgr else "", "lot": r[6], "block": r[7],
            "section": r[8], "notes": r[9] if is_mgr else "", "zoning_district": r[10] or "",
            "latitude": r[11], "longitude": r[12],
        }
        for r in rows
    ]


@router.post("/parcels", status_code=201)
def create_or_update_parcel(body: ParcelIn, user: dict = Depends(require_permission("permits.manage"))):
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
        row = conn.execute(
            sql.SQL(
                "INSERT INTO permit_parcels (parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (parcel_id) DO UPDATE SET {} "
                "RETURNING id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude"
            ).format(updates),
            (pid, *(values[c] for c in cols)),
        ).fetchone()
    record_audit(user["username"], "permits.parcel_upserted", "permit_parcels", str(row[0]), f"Parcel {pid}")
    return {
        "id": row[0], "parcel_id": row[1], "address": row[2], "building_name": row[3],
        "suite_name": row[4], "owner_name": row[5], "lot": row[6], "block": row[7],
        "section": row[8], "notes": row[9], "zoning_district": row[10] or "",
        "latitude": row[11], "longitude": row[12],
    }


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
            r[0]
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
            f"Deleted parcel {row[1] or ''} ({row[2] or ''})".strip()
            + (f" and {len(survey_keys)} survey record(s)" if survey_keys else ""),
            conn=conn,
        )
        # A survey uploaded on a permit shares its stored file with the permit document, which stays.
        orphaned_keys = [
            r[0]
            for r in conn.execute(
                "SELECT k FROM unnest(%s::text[]) AS k WHERE k <> '' "
                "AND NOT EXISTS (SELECT 1 FROM permit_documents d WHERE d.object_key = k) "
                "AND NOT EXISTS (SELECT 1 FROM property_surveys s WHERE s.object_key = k)",
                (survey_keys,),
            ).fetchall()
        ]
    if orphaned_keys:
        _remove_storage_objects(orphaned_keys)
    return {"deleted": True, "id": parcel_pk}
