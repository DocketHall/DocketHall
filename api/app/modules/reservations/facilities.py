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

"""The facilities staff offer for rent: listing, adding, changing and deleting them."""
from __future__ import annotations

import re

from fastapi import HTTPException
from psycopg.errors import UniqueViolation

from ...civic_time import city_today
from ...db import pool
from ...field_errors import field_error
from ...money import require_fee, require_plain_amount
from ...rows import Conn, Row
from . import queries
from .models import FacilityIn, FacilityPatch


def require_capacity(typed: str, field: str) -> None:
    """How many people fit, or nothing."""
    if typed.strip() and not re.fullmatch(r"[1-9][0-9]{0,5}", typed.strip()):
        raise field_error("Enter how many people fit as a whole number, such as 60", field)


_CHECKS = {
    "daily_fee": require_fee, "hourly_fee": require_plain_amount, "deposit_amount": require_plain_amount,
    "capacity": require_capacity,
}


def facility_dict(r: Row) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "description": r["description"],
        "daily_fee": r["daily_fee"],
        "hourly_fee": r["hourly_fee"],
        "deposit_amount": r["deposit_amount"],
        "capacity": r["capacity"],
        "rules": r["rules"],
        "is_active": bool(r["is_active"]),
        "sort_order": r["sort_order"],
    }


def _cleaned(body: FacilityIn | FacilityPatch) -> dict:
    """The columns that were sent, with no spaces around the texts."""
    sent = body.model_dump(exclude_none=True)
    return {name: value.strip() if isinstance(value, str) else value for name, value in sent.items()}


def list_facilities() -> list[dict]:
    """For staff, each with the number of its reservations, which are deleted with it."""
    with pool.connection() as conn:
        counts = queries.reservation_counts(conn, city_today(conn))
        rows = queries.all_facilities(conn)
    none = {"reservations": 0, "upcoming": 0}
    return [
        {
            **facility_dict(r),
            "reservation_count": counts.get(r["id"], none)["reservations"],
            "upcoming_reservation_count": counts.get(r["id"], none)["upcoming"],
        }
        for r in rows
    ]


def _name_in_use(conn: Conn, name: str) -> bool:
    """Names that differ only in capitals would look like one facility listed twice."""
    taken = conn.execute("SELECT 1 FROM reservable_facilities WHERE LOWER(name) = LOWER(%s)", (name,)).fetchone()
    return taken is not None


def create_facility(body: FacilityIn) -> dict:
    values = _cleaned(body)
    name = values["name"]
    if not name:
        raise HTTPException(status_code=400, detail="Facility name is required")
    for field, check in _CHECKS.items():
        check(getattr(body, field), field)
    values["daily_fee"] = values["daily_fee"] or "$0.00"
    with pool.connection() as conn:
        if _name_in_use(conn, name):
            raise HTTPException(status_code=409, detail=f"Facility '{name}' already exists")
        try:
            with conn.transaction():
                row = queries.insert_facility(conn, values, queries.FACILITY_COLS)
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Facility '{name}' already exists") from None
    return facility_dict(row)


def _check_changed(body: FacilityPatch, stored: Row) -> None:
    for field, check in _CHECKS.items():
        new = getattr(body, field)
        # A fee or capacity saved before it was checked must not stop other changes.
        if new is not None and new.strip() != stored[field]:
            check(new, field)


def update_facility(facility_id: int, body: FacilityPatch) -> dict:
    changes = _cleaned(body)
    if changes.get("name") == "":
        raise HTTPException(status_code=400, detail="Facility name cannot be empty")
    with pool.connection() as conn:
        try:
            with conn.transaction():
                stored = queries.lock_facility(conn, facility_id)
                if stored:
                    _check_changed(body, stored)
                    # Two that already differ only in capitals can still be edited.
                    name = changes.get("name", stored["name"])
                    if name.lower() != stored["name"].lower() and _name_in_use(conn, name):
                        raise HTTPException(status_code=409, detail="A facility with that name already exists")
                row = queries.update_facility(conn, facility_id, changes)
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="A facility with that name already exists") from None
    if not row:
        raise HTTPException(status_code=404, detail="Facility not found")
    return facility_dict(row)


def delete_facility(facility_id: int) -> str:
    """Delete a facility that nobody has paid for. Returns its name."""
    with pool.connection() as conn, conn.transaction():
        facility = queries.lock_facility(conn, facility_id)
        if not facility:
            raise HTTPException(status_code=404, detail="Facility not found")
        if queries.has_paid_reservation(conn, facility_id):
            raise HTTPException(
                status_code=409, detail="Cannot delete a facility with paid reservations; deactivate it instead"
            )
        queries.delete_facility(conn, facility_id)
    return facility["name"]
