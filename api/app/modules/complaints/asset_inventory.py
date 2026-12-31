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

"""City equipment, when it is next due for maintenance, and the work orders for what is due."""
from __future__ import annotations

import secrets
from datetime import date, timedelta

from fastapi import HTTPException
from psycopg.errors import UniqueViolation

from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...values.civic_time import city_today
from ...values.dates import parse_optional_date
from ...db import pool
from ...values.field_errors import field_error
from ...db.rows import Row
from ...saving.writes import NOW
from ...schema_changes.unique_names import first_free
from . import work_order_queries as queries
from .models import AssetIn, AssetPatch, WorkOrderIn
from .work_orders import create_work_order_row
from ...values.dates import long_date
from ...text.words import counted

_DATES = ("installed_date", "warranty_expires", "last_maintained_at")


def _compute_next_due(interval_days: int, last_maint: date | None, installed: date | None, today: date) -> date | None:
    if interval_days <= 0:
        return None
    anchor = last_maint or installed or today
    return anchor + timedelta(days=interval_days)


def _read_date(body: AssetIn | AssetPatch, field: str) -> date | None:
    return parse_optional_date(getattr(body, field), field=field)


def _refuse_future_dates(dates: dict, today: date) -> None:
    """The next maintenance is worked out from these, so a day still to come would hide what is due."""
    for field, label in (("last_maintained_at", "Last Maintained"), ("installed_date", "Installed Date")):
        if dates.get(field) and dates[field] > today:
            raise field_error(f"{label} cannot be a date in the future", field)


def _row_to_asset(r: Row, today: date) -> dict:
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


def list_assets(category: str, status: str, due_only: bool) -> dict:
    """The assets that match, and counts of them all."""
    with pool.connection() as conn:
        rows = queries.assets(conn)
    today = city_today()
    everything = [_row_to_asset(r, today) for r in rows]
    summary = {
        "total": len(everything),
        "operational": sum(1 for a in everything if a["status"] == "operational"),
        "needs_attention": sum(1 for a in everything if a["status"] in ("needs_maintenance", "out_of_service")),
        "pm_due": sum(1 for a in everything if a["is_pm_due"]),
        # Those the button would make an order for: one with an unfinished order has it already.
        "pm_to_order": sum(1 for a in everything if a["is_pm_due"] and not a["open_work_orders"]),
    }
    category, status = category.strip().lower(), status.strip().lower()
    items = [
        a for a in everything
        if (not category or a["category"].lower() == category)
        and (not status or a["status"] == status)
        and (not due_only or a["is_pm_due"])
    ]
    return {"summary": summary, "items": items}


def add_asset(body: AssetIn, actor: str) -> dict:
    name = body.name
    dates = {field: _read_date(body, field) for field in _DATES}
    today = city_today()
    _refuse_future_dates(dates, today)
    tag = body.asset_tag.strip()
    with pool.connection() as conn, conn.transaction():
        try:
            asset_id = queries.insert_asset(conn, {
                "asset_tag": tag or f"AST-TMP-{secrets.token_hex(4).upper()}",
                "name": name,
                "category": body.category.strip() or "Streets & Sidewalks",
                "location": body.location.strip(),
                "status": body.status,
                "condition": body.condition,
                "manufacturer": body.manufacturer.strip(),
                "model_serial": body.model_serial.strip(),
                **dates,
                "maintenance_interval_days": body.maintenance_interval_days,
                "next_maintenance_due": _compute_next_due(
                    body.maintenance_interval_days, dates["last_maintained_at"], dates["installed_date"], today
                ),
                "notes": body.notes.strip(),
            })
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail=f"Asset tag '{tag}' already exists") from exc
        if not tag:
            queries.set_asset_tag(conn, asset_id, first_free(conn, "municipal_assets", "asset_tag", f"AST-{asset_id:04d}"))
        row = queries.asset(conn, asset_id)
        record_audit(actor, "complaints.asset_create", "municipal_assets", asset_id, f"Created asset {row['asset_tag']} ({row['name']})", conn=conn)
    return _row_to_asset(row, today)


def _asset_changes(body: AssetPatch) -> dict:
    """The columns to change. Fields left out keep their value, and an empty date is cleared."""
    changes = {name: value.strip() if isinstance(value, str) else value for name, value in body if value is not None}
    changes |= {field: _read_date(body, field) for field in _DATES if field in changes}
    if not changes.get("asset_tag"):
        changes.pop("asset_tag", None)
    return changes


def edit_asset(asset_id: int, body: AssetPatch, user: dict) -> dict:
    changes = _asset_changes(body)
    with pool.connection() as conn, conn.transaction():
        _refuse_future_dates(changes, city_today(conn))
        saved = queries.lock_maintenance(conn, asset_id)
        if not saved:
            raise HTTPException(status_code=404, detail="Asset not found")
        after = {name: changes.get(name, saved[name]) for name in saved.keys()}  # noqa: SIM118 - a row iterates over its values
        next_due = _compute_next_due(
            int(after["maintenance_interval_days"] or 0), after["last_maintained_at"], after["installed_date"], city_today(conn)
        )
        try:
            queries.update_asset(conn, asset_id, {**changes, "next_maintenance_due": next_due, "updated_at": NOW})
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail="Asset tag already exists") from exc
        row = queries.asset(conn, asset_id)
        record_audit(user["username"], "complaints.asset_update", "municipal_assets", str(asset_id), f"Updated asset #{asset_id}", conn=conn)
    return _row_to_asset(row, city_today())


def delete_asset(asset_id: int, user: dict) -> None:
    with pool.connection() as conn, conn.transaction():
        tag = queries.delete_asset(conn, asset_id)
        if tag is None:
            raise HTTPException(status_code=404, detail="Asset not found")
        ask_to_delete(f"asset {tag}", because=["Its work orders are kept."])
        record_audit(
            user["username"],
            "complaints.asset_delete",
            "municipal_assets",
            str(asset_id),
            f"Deleted asset {tag}",
            conn=conn,
        )


def order_due_maintenance(user: dict) -> list[dict]:
    """Create a work order for each asset with maintenance due today or earlier."""
    with pool.connection() as conn, conn.transaction():
        created = [
            create_work_order_row(
                conn,
                WorkOrderIn(
                    category=a["category"] or "Preventive Maintenance",
                    asset_id=a["asset_tag"],
                    asset_record_id=a["id"],
                    location=a["location"],
                    description=f"Scheduled preventive maintenance for {a['name']} ({a['asset_tag']}) — due {long_date(a['next_maintenance_due'])}.",
                    priority="normal",
                ),
            )
            for a in queries.lock_due_assets(conn)
        ]
        record_audit(
            user["username"],
            "complaints.pm_generate",
            "municipal_assets",
            "pm_batch",
            f"Generated {counted(len(created), 'preventive maintenance work order')}",
            conn=conn,
        )
    return created
