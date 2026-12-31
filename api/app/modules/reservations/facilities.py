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

from ...messages.told import who_is_told
from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...values.civic_time import city_today
from ...db import pool
from ...values.field_errors import field_error
from ...values.money import format_cents, require_plain_amount
from ...db.rows import Row
from . import queries
from .models import FacilityIn, FacilityPatch
from .reservations import is_open, tell_cancelled


def require_capacity(typed: str, field: str) -> None:
    """How many people fit, or nothing."""
    if typed.strip() and not re.fullmatch(r"[1-9][0-9]{0,5}", typed.strip()):
        raise field_error("Enter how many people fit as a whole number, such as 60", field)


def facility_fees(r: Row) -> dict[str, str]:
    """What it costs, as text. No hourly fee means that it is only rented by the day."""
    return {
        "daily_fee": format_cents(r["daily_fee_cents"]),
        "hourly_fee": format_cents(r["hourly_fee_cents"]),
        "deposit_amount": format_cents(r["deposit_amount_cents"] or None),
    }


def facility_dict(r: Row) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "description": r["description"],
        **facility_fees(r),
        "capacity": r["capacity"],
        "rules": r["rules"],
        "is_active": bool(r["is_active"]),
        "sort_order": r["sort_order"],
    }


def _cleaned(body: FacilityIn | FacilityPatch) -> dict:
    """The columns that were sent, with no spaces around the texts and the fees in cents."""
    sent = body.model_dump(exclude_none=True)
    values = {name: value.strip() if isinstance(value, str) else value for name, value in sent.items()}
    for field, column in (("daily_fee", "daily_fee_cents"), ("hourly_fee", "hourly_fee_cents"), ("deposit_amount", "deposit_amount_cents")):
        if field in values:
            typed = values.pop(field)
            values[column] = require_plain_amount(typed, field) if typed or field != "hourly_fee" else None
    return values


def list_facilities() -> list[dict]:
    with pool.connection() as conn:
        return [facility_dict(r) for r in queries.all_facilities(conn)]


def create_facility(body: FacilityIn, user: dict) -> dict:
    require_not_demo_mode("Creating facilities")
    values = _cleaned(body)
    name = values["name"]
    require_capacity(body.capacity, "capacity")
    with pool.connection() as conn:
        try:
            with conn.transaction():
                row = queries.insert_facility(conn, values, queries.FACILITY_COLS)
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Facility '{name}' already exists") from None
        record_audit(user["username"], "calendar.facility_create", "reservable_facilities", str(row["id"]), f"Created facility {row['name']}", conn=conn)
    return facility_dict(row)


def update_facility(facility_id: int, body: FacilityPatch, actor: str) -> dict:
    changes = _cleaned(body)
    with pool.connection() as conn:
        try:
            with conn.transaction():
                stored = queries.lock_facility(conn, facility_id)
                # A capacity saved before it was checked must not stop other changes.
                if stored and "capacity" in changes and changes["capacity"] != stored["capacity"]:
                    require_capacity(changes["capacity"], "capacity")
                row = queries.update_facility(conn, facility_id, changes, shown=facility_fees)
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="A facility with that name already exists") from None
        if not row:
            raise HTTPException(status_code=404, detail="Facility not found")
        record_audit(actor, "calendar.facility_update", "reservable_facilities", facility_id, f"Updated facility {row['name']}", conn=conn)
    return facility_dict(row)


def delete_facility(facility_id: int, actor: str) -> str:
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
        record_audit(actor, "calendar.facility_delete", "reservable_facilities", facility_id, f"Deleted facility {facility['name']}", conn=conn)
    return facility["name"]
