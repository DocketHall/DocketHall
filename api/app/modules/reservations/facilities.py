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

from ...told import who_is_told
from ...ask_first import ask_to_delete
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...civic_time import city_today
from ...db import pool
from ...field_errors import field_error
from ...money import require_plain_amount
from ...rows import Row
from . import queries
from .models import FacilityIn, FacilityPatch
from .reservations import is_open, tell_cancelled


def require_capacity(typed: str, field: str) -> None:
    """How many people fit, or nothing."""
    if typed.strip() and not re.fullmatch(r"[1-9][0-9]{0,5}", typed.strip()):
        raise field_error("Enter how many people fit as a whole number, such as 60", field)


_CHECKS = {
    "daily_fee": require_plain_amount, "hourly_fee": require_plain_amount, "deposit_amount": require_plain_amount,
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
    with pool.connection() as conn:
        return [facility_dict(r) for r in queries.all_facilities(conn)]


def create_facility(body: FacilityIn, user: dict) -> dict:
    require_not_demo_mode("Creating facilities")
    values = _cleaned(body)
    name = values["name"]
    for field, check in _CHECKS.items():
        check(getattr(body, field), field)
    values["daily_fee"] = values["daily_fee"] or "$0.00"
    with pool.connection() as conn:
        try:
            with conn.transaction():
                row = queries.insert_facility(conn, values, queries.FACILITY_COLS)
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Facility '{name}' already exists") from None
    record_audit(user["username"], "calendar.facility_create", "reservable_facilities", str(row["id"]), f"Created facility {row['name']}")
    return facility_dict(row)


def _check_changed(body: FacilityPatch, stored: Row) -> None:
    for field, check in _CHECKS.items():
        new = getattr(body, field)
        # A fee or capacity saved before it was checked must not stop other changes.
        if new is not None and new.strip() != stored[field]:
            check(new, field)


def update_facility(facility_id: int, body: FacilityPatch) -> dict:
    changes = _cleaned(body)
    with pool.connection() as conn:
        try:
            with conn.transaction():
                stored = queries.lock_facility(conn, facility_id)
                if stored:
                    _check_changed(body, stored)
                row = queries.update_facility(conn, facility_id, changes)
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="A facility with that name already exists") from None
    if not row:
        raise HTTPException(status_code=404, detail="Facility not found")
    return facility_dict(row)


def delete_facility(facility_id: int) -> str:
    """Delete a facility that nobody has paid for, and tell those with a reservation still to come. Returns its name."""
    with pool.connection() as conn, conn.transaction():
        facility = queries.lock_facility(conn, facility_id)
        if not facility:
            raise HTTPException(status_code=404, detail="Facility not found")
        if queries.has_paid_reservation(conn, facility_id):
            raise HTTPException(
                status_code=409, detail="Cannot delete a facility with paid reservations; deactivate it instead"
            )
        booked = queries.reservations_of(conn, facility_id)
        coming = [r for r in booked if is_open(r, city_today(conn))]
        ask_to_delete(f"the facility “{facility['name']}”", because=[
            f"Its reservations are deleted with it: {len(booked)}, of which {len(coming)} still to come." if booked else "",
            who_is_told(conn, [r["requester_email"] for r in coming], "that their reservation is cancelled"),
        ])
        tell_cancelled(conn, coming)
        queries.delete_facility(conn, facility_id)
    return facility["name"]
