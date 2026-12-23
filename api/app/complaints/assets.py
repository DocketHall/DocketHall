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

"""Municipal Asset Inventory & Preventive Maintenance Work Order endpoints."""

import secrets
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from ..dates import parse_optional_date
from ..civic_time import CITY_TODAY_SQL, city_today
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..db import pool
from .public import WorkOrderIn, create_work_order_row
from ..rows import returned_row

router = APIRouter()


class AssetIn(BaseModel):
    asset_tag: str = Field("", max_length=60)
    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field("Streets & Sidewalks", max_length=100)
    location: str = Field("", max_length=240)
    status: Literal["operational", "needs_maintenance", "out_of_service", "retired"] = "operational"
    condition: Literal["excellent", "good", "fair", "poor", "critical"] = "good"
    manufacturer: str = Field("", max_length=160)
    model_serial: str = Field("", max_length=160)
    installed_date: str = Field(default="", max_length=64)
    warranty_expires: str = Field(default="", max_length=64)
    maintenance_interval_days: int = Field(0, ge=0, le=3650)
    last_maintained_at: str = Field(default="", max_length=64)
    notes: str = Field("", max_length=2000)


class AssetPatch(BaseModel):
    asset_tag: str | None = Field(None, max_length=60)
    name: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=100)
    location: str | None = Field(None, max_length=240)
    status: Literal["operational", "needs_maintenance", "out_of_service", "retired"] | None = None
    condition: Literal["excellent", "good", "fair", "poor", "critical"] | None = None
    manufacturer: str | None = Field(None, max_length=160)
    model_serial: str | None = Field(None, max_length=160)
    installed_date: str | None = Field(default=None, max_length=64)
    warranty_expires: str | None = Field(default=None, max_length=64)
    maintenance_interval_days: int | None = Field(None, ge=0, le=3650)
    last_maintained_at: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(None, max_length=2000)


def _compute_next_due(interval_days: int, last_maint: date | None, installed: date | None, today: date) -> date | None:
    if interval_days <= 0:
        return None
    anchor = last_maint or installed or today
    return anchor + timedelta(days=interval_days)


def _row_to_asset(r, today: date) -> dict:
    next_due = r["next_maintenance_due"]
    is_pm_due = bool(next_due and next_due <= today and r["status"] != "retired")
    return {
        "id": r["id"],
        "asset_tag": r["asset_tag"],
        "name": r["name"],
        "category": r["category"],
        "location": r["location"],
        "status": r["status"],
        "condition": r["condition"],
        "manufacturer": r["manufacturer"],
        "model_serial": r["model_serial"],
        "installed_date": r["installed_date"].isoformat() if r["installed_date"] else "",
        "warranty_expires": r["warranty_expires"].isoformat() if r["warranty_expires"] else "",
        "maintenance_interval_days": int(r["maintenance_interval_days"] or 0),
        "last_maintained_at": r["last_maintained_at"].isoformat() if r["last_maintained_at"] else "",
        "next_maintenance_due": next_due.isoformat() if next_due else "",
        "is_pm_due": is_pm_due,
        "notes": r["notes"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "open_work_orders": int(r["open_work_orders"] or 0),
        "total_work_orders": int(r["total_work_orders"] or 0),
    }


_ASSET_SELECT = (
    "SELECT a.id, a.asset_tag, a.name, a.category, a.location, a.status, a.condition, "
    "a.manufacturer, a.model_serial, a.installed_date, a.warranty_expires, "
    "a.maintenance_interval_days, a.last_maintained_at, a.next_maintenance_due, "
    "a.notes, a.created_at, a.updated_at, "
    "COALESCE(SUM(CASE WHEN w.status IN ('open', 'assigned', 'in_progress') THEN 1 ELSE 0 END), 0) AS open_work_orders, "
    "COUNT(w.id) AS total_work_orders "
    "FROM municipal_assets a "
    "LEFT JOIN public_works_orders w ON w.asset_record_id = a.id "
)


@router.get("/assets")
def list_assets(
    category: str = Query("", max_length=100),
    status: str = Query("", max_length=32),
    due_only: bool = Query(False),
    _: dict = Depends(require_permission("complaints.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            _ASSET_SELECT + "GROUP BY a.id ORDER BY a.id DESC"
        ).fetchall()
    today = city_today()
    all_assets = [_row_to_asset(r, today) for r in rows]
    summary = {
        "total": len(all_assets),
        "operational": sum(1 for a in all_assets if a["status"] == "operational"),
        "needs_attention": sum(1 for a in all_assets if a["status"] in ("needs_maintenance", "out_of_service")),
        "pm_due": sum(1 for a in all_assets if a["is_pm_due"]),
    }

    items = all_assets
    if category.strip():
        items = [a for a in items if a["category"].lower() == category.strip().lower()]
    if status.strip():
        items = [a for a in items if a["status"] == status.strip().lower()]
    if due_only:
        items = [a for a in items if a["is_pm_due"]]
    return {"summary": summary, "items": items}


@router.post("/assets", status_code=201)
def create_asset(body: AssetIn, user: dict = Depends(require_permission("complaints.manage"))):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Asset name is required")
    inst_date = parse_optional_date(body.installed_date, "Invalid installed_date (expected YYYY-MM-DD)")
    war_date = parse_optional_date(body.warranty_expires, "Invalid warranty_expires (expected YYYY-MM-DD)")
    last_maint = parse_optional_date(body.last_maintained_at, "Invalid last_maintained_at (expected YYYY-MM-DD)")
    today = city_today()
    next_due = _compute_next_due(body.maintenance_interval_days, last_maint, inst_date, today)
    custom_tag = body.asset_tag.strip()
    tmp_tag = custom_tag or f"AST-TMP-{secrets.token_hex(4).upper()}"

    with pool.connection() as conn, conn.transaction():
        try:
            row = returned_row(conn.execute(
                "INSERT INTO municipal_assets "
                "(asset_tag, name, category, location, status, condition, manufacturer, model_serial, "
                "installed_date, warranty_expires, maintenance_interval_days, last_maintained_at, next_maintenance_due, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    tmp_tag,
                    name,
                    body.category.strip() or "Streets & Sidewalks",
                    body.location.strip(),
                    body.status,
                    body.condition,
                    body.manufacturer.strip(),
                    body.model_serial.strip(),
                    inst_date,
                    war_date,
                    body.maintenance_interval_days,
                    last_maint,
                    next_due,
                    body.notes.strip(),
                ),
            ))
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail=f"Asset tag '{custom_tag}' already exists") from exc
        if not custom_tag:
            conn.execute(
                "UPDATE municipal_assets SET asset_tag = %s WHERE id = %s",
                (f"AST-{row['id']:04d}", row["id"]),
            )
        full = conn.execute(_ASSET_SELECT + "WHERE a.id = %s GROUP BY a.id", (row["id"],)).fetchone()
    asset = _row_to_asset(full, today)
    record_audit(user["username"], "complaints.asset_create", "municipal_assets", str(asset["id"]), f"Created asset {asset['asset_tag']} ({asset['name']})")
    return asset


@router.patch("/assets/{asset_id}")
def update_asset(
    asset_id: int,
    body: AssetPatch,
    user: dict = Depends(require_permission("complaints.manage")),
):
    inst_date = parse_optional_date(body.installed_date, "Invalid installed_date (expected YYYY-MM-DD)") if body.installed_date is not None else None
    war_date = parse_optional_date(body.warranty_expires, "Invalid warranty_expires (expected YYYY-MM-DD)") if body.warranty_expires is not None else None
    last_maint = parse_optional_date(body.last_maintained_at, "Invalid last_maintained_at (expected YYYY-MM-DD)") if body.last_maintained_at is not None else None

    with pool.connection() as conn, conn.transaction():
        cur = conn.execute(
            "SELECT maintenance_interval_days, last_maintained_at, installed_date FROM municipal_assets WHERE id = %s FOR UPDATE",
            (asset_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Asset not found")
        next_interval = body.maintenance_interval_days if body.maintenance_interval_days is not None else int(cur["maintenance_interval_days"] or 0)
        next_last = last_maint if body.last_maintained_at is not None else cur["last_maintained_at"]
        next_inst = inst_date if body.installed_date is not None else cur["installed_date"]
        next_due = _compute_next_due(next_interval, next_last, next_inst, city_today(conn))

        try:
            conn.execute(
                "UPDATE municipal_assets SET "
                "asset_tag = COALESCE(NULLIF(%s, ''), asset_tag), "
                "name = COALESCE(%s, name), "
                "category = COALESCE(%s, category), "
                "location = COALESCE(%s, location), "
                "status = COALESCE(%s, status), "
                "condition = COALESCE(%s, condition), "
                "manufacturer = COALESCE(%s, manufacturer), "
                "model_serial = COALESCE(%s, model_serial), "
                "installed_date = CASE WHEN %s THEN %s ELSE installed_date END, "
                "warranty_expires = CASE WHEN %s THEN %s ELSE warranty_expires END, "
                "maintenance_interval_days = COALESCE(%s, maintenance_interval_days), "
                "last_maintained_at = CASE WHEN %s THEN %s ELSE last_maintained_at END, "
                "next_maintenance_due = %s, "
                "notes = COALESCE(%s, notes), "
                "updated_at = now() "
                "WHERE id = %s",
                (
                    body.asset_tag.strip() if body.asset_tag is not None else None,
                    body.name.strip() if body.name is not None else None,
                    body.category.strip() if body.category is not None else None,
                    body.location.strip() if body.location is not None else None,
                    body.status,
                    body.condition,
                    body.manufacturer.strip() if body.manufacturer is not None else None,
                    body.model_serial.strip() if body.model_serial is not None else None,
                    body.installed_date is not None,
                    inst_date,
                    body.warranty_expires is not None,
                    war_date,
                    body.maintenance_interval_days,
                    body.last_maintained_at is not None,
                    last_maint,
                    next_due,
                    body.notes.strip() if body.notes is not None else None,
                    asset_id,
                ),
            )
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail="Asset tag already exists") from exc
        full = conn.execute(_ASSET_SELECT + "WHERE a.id = %s GROUP BY a.id", (asset_id,)).fetchone()
        record_audit(user["username"], "complaints.asset_update", "municipal_assets", str(asset_id), f"Updated asset #{asset_id}", conn=conn)
    return _row_to_asset(full, city_today())


@router.delete("/assets/{asset_id}")
def delete_asset(asset_id: int, user: dict = Depends(require_permission("complaints.manage"))):
    require_not_demo_mode("Deleting municipal assets")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM municipal_assets WHERE id = %s RETURNING asset_tag",
            (asset_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Asset not found")
        record_audit(
            user["username"],
            "complaints.asset_delete",
            "municipal_assets",
            str(asset_id),
            f"Deleted asset {row['asset_tag']}",
            conn=conn,
        )
    return {"deleted": True, "id": asset_id}


@router.post("/assets/generate-pm-orders")
def generate_due_pm_work_orders(user: dict = Depends(require_permission("complaints.manage"))):
    """Create preventive-maintenance work orders for all assets with maintenance due today or earlier."""

    created: list[dict] = []
    with pool.connection() as conn, conn.transaction():
        due_rows = conn.execute(
            "SELECT a.id, a.asset_tag, a.name, a.category, a.location, a.next_maintenance_due "
            "FROM municipal_assets a "
            "WHERE a.maintenance_interval_days > 0 "
            "AND a.status != 'retired' "
            "AND a.next_maintenance_due IS NOT NULL "
            f"AND a.next_maintenance_due <= {CITY_TODAY_SQL} "
            "AND NOT EXISTS ("
            "  SELECT 1 FROM public_works_orders w "
            "  WHERE w.asset_record_id = a.id AND w.status IN ('open', 'assigned', 'in_progress')"
            ") "
            "ORDER BY a.next_maintenance_due ASC, a.id ASC "
            "FOR UPDATE OF a SKIP LOCKED"
        ).fetchall()
        for row in due_rows:
            aid = row["id"]
            tag = row["asset_tag"]
            name = row["name"]
            cat = row["category"]
            loc = row["location"]
            due_dt = row["next_maintenance_due"]
            wo = create_work_order_row(
                conn,
                WorkOrderIn(
                    category=cat or "Preventive Maintenance",
                    asset_id=tag,
                    asset_record_id=aid,
                    location=loc,
                    description=f"Scheduled preventive maintenance for {name} ({tag}) — due {due_dt.isoformat()}.",
                    priority="normal",
                ),
            )
            created.append(wo)

        record_audit(
            user["username"],
            "complaints.pm_generate",
            "municipal_assets",
            "pm_batch",
            f"Generated {len(created)} preventive maintenance work order(s)",
            conn=conn,
        )
    return {"created_count": len(created), "work_orders": created}
