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

"""What the assistant's tools for this module do. ``tools.py`` says who may use each."""
from __future__ import annotations

from typing import cast

from fastapi import HTTPException

from ...dates import in_words
from ...civic_time import city_today
from ...db import pool
from ...money import require_fee, require_plain_amount, shown_fee
from ...rows import Conn, Row
from ...tool_call import ToolCall, ToolResult
from ...tool_helpers import (
    require_screen_limits,
    text_arg,
)
from ...untrusted_text import wrap_untrusted
from . import queries
from .facilities import require_capacity
from .models import RESERVATION_STATUSES, FacilityIn, PublicReservationIn, ReservationPatch
from .reservation_requests import enter_request
from .reservations import edit_reservation, other_requests
from ...words import in_sentence


def find_active_facility(conn: Conn, name: str) -> Row | None:
    """Look up an active reservable facility by its exact name; a near match could book the wrong place."""
    return conn.execute(
        "SELECT id, name FROM reservable_facilities "
        "WHERE is_active = TRUE AND LOWER(trim(name)) = LOWER(trim(%s)) ORDER BY id LIMIT 1",
        (name,),
    ).fetchone()


def _facilities_in_order(conn: Conn) -> list[Row]:
    """The active facilities in the order staff gave them, oldest first where two have the same place."""
    return sorted(queries.active_facilities(conn), key=lambda r: (r["sort_order"], r["id"]))


def _asked_status(args: dict) -> str:
    """The status as it is stored. People, and so the model, also say "denied"."""
    status = text_arg(args, "status").lower()
    return "declined" if status == "denied" else status


def list_facility_reservations_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = _asked_status(args)
    if st_f == "all":
        st_f = ""
    if st_f and st_f not in RESERVATION_STATUSES:
        return {"ok": False, "error": f"Unknown status '{st_f}'. Use one of: {', '.join(RESERVATION_STATUSES)}"}, None
    rows = queries.search_reservations(conn, q, st_f, limit=20)
    today = city_today(conn)
    return (
        {
            "ok": True,
            "reservations": [
                {
                    "id": r["id"],
                    "reservation_number": r["reservation_number"],
                    "contact_verified": r["contact_verified"],
                    "other_requests": other_requests(conn, r, today),
                    "facility_name": r["facility_name"],
                    "event_date": r["event_date"].isoformat() if r["event_date"] else None,
                    "start_time": r["start_time"],
                    "end_time": r["end_time"],
                    "event_title": wrap_untrusted(r["event_title"]),
                    "requester_name": wrap_untrusted(r["requester_name"]),
                    "status": r["status"],
                    "payment_status": r["payment_status"],
                    "fee_amount": shown_fee(r["fee_amount"]),
                }
                for r in rows
            ],
        },
        None,
    )


def list_facilities_tool(call: ToolCall) -> ToolResult:
    rows = _facilities_in_order(call.conn)
    return (
        {
            "ok": True,
            "facilities": [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "description": (r["description"] or "")[:200],
                    "daily_fee": shown_fee(r["daily_fee"]),
                    "hourly_fee": shown_fee(r["hourly_fee"]),
                    # Paid on top of the fee, and returned as the rules say.
                    "deposit_amount": shown_fee(r["deposit_amount"]),
                    "rules": (r["rules"] or "")[:500],
                    "capacity": r["capacity"],
                }
                for r in rows
            ],
        },
        None,
    )


def create_facility_tool(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    fac_name = str(args.get("name") or "").strip()
    desc = str(args.get("description") or "").strip()
    dfee = str(args.get("daily_fee") or "$0.00").strip() or "$0.00"
    hfee = str(args.get("hourly_fee") or "").strip()
    cap = str(args.get("capacity") or "").strip()
    try:
        require_fee(dfee, "daily_fee")
        require_plain_amount(hfee, "hourly_fee")
        require_capacity(cap, "capacity")
    except HTTPException as exc:
        # These raise a list of field errors, not the usual string.
        problems = cast("list[dict[str, str]]", exc.detail)
        return {"ok": False, "error": problems[0]["msg"]}, None
    existing = conn.execute("SELECT id, name FROM reservable_facilities WHERE LOWER(name) = LOWER(%s)", (fac_name,)).fetchone()
    if existing:
        return {
            "ok": False,
            "error": f"A facility named '{existing['name']}' already exists. Change it, or make it active again, in Calendar Settings.",
        }, None
    values = {"name": fac_name, "description": desc, "daily_fee": dfee, "hourly_fee": hfee, "capacity": cap}
    require_screen_limits(FacilityIn, **values)
    row = queries.insert_facility(conn, {**values, "is_active": True})
    return (
        {"ok": True, "facility_id": row["id"], "name": fac_name},
        {"tool": name, "summary": f"Created reservable facility '{fac_name}'", "route": "/app/preferences-calendar"},
    )


def create_facility_reservation_tool(call: ToolCall) -> ToolResult:
    """The public page's request, with its rules and its emails."""
    conn, name, args = call.conn, call.name, call.args
    wanted = text_arg(args, "facility_name")
    facility = find_active_facility(conn, wanted)
    if not facility:
        return {
            "ok": False,
            "error": f"Active facility matching '{wanted}' not found. Ask the user if they would like to create it first.",
        }, None
    fields = ("event_date", "event_title", "requester_name", "requester_email", "requester_phone", "start_time", "end_time", "notes")
    asked = {field: text_arg(args, field) for field in fields}
    hourly = bool(asked["start_time"] or asked["end_time"])
    wanted_time = {**asked, "facility_id": facility["id"], "rental_mode": "hourly" if hourly else "full_day"}
    require_screen_limits(PublicReservationIn, **wanted_time)
    made = enter_request(conn, PublicReservationIn.model_validate(wanted_time), actor=call.username)
    number, place = made["reservation_number"], made["facility_name"]
    return (
        {"ok": True, "reservation_id": made["id"], "reservation_number": number, "facility_name": place, "event_date": made["event_date"], "status": made["status"]},
        {"tool": name, "summary": f"Created reservation request {number} for {place} on {in_words(made['event_date'])}", "route": "/app/calendar-manage"},
    )


def decide_facility_reservation_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    row = edit_reservation(
        int(args["reservation_id"]),
        ReservationPatch.model_validate({
            "status": _asked_status(args),
            "staff_notes": text_arg(args, "staff_notes") or None,
            "message_to_renter": text_arg(args, "message_to_renter"),
        }),
        user,
    )
    return (
        {
            "ok": True, "reservation_id": row["id"], "reservation_number": row["reservation_number"], "status": row["status"],
            "city_warning": row.get("city_conflict", ""),
            "other_requests": row.get("other_requests", ""),
        },
        {"summary": f"Set reservation {row['reservation_number']} to {in_sentence('reservation_status', row['status'])}", "route": "/app/calendar-manage"},
    )


def name_facility(args: dict, planned: list[dict]) -> dict:
    """The arguments with the facility's exact name. One that is proposed at the same time need not exist yet."""
    wanted = str(args.get("facility_name") or "").strip()
    with pool.connection() as conn:
        facility = find_active_facility(conn, wanted)
        available = [r["name"] for r in _facilities_in_order(conn)]
    if facility:
        return {**args, "facility_name": facility["name"]}
    new = {str(p["args"].get("name") or "").strip().lower() for p in planned if p["tool"] == "create_facility"}
    if wanted.lower() not in new:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Active reservable facility '{wanted}' does not exist yet. "
                f"Available facilities: {available or 'none'}. Use one of these exact names, or "
                f"ask the user whether they would like to create '{wanted}' as a new reservable facility first."
            ),
        )
    return args
