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

import secrets
from datetime import date
from typing import cast

from fastapi import HTTPException

from ...dates import long_date, parse_date
from ...email_addresses import validate_optional_email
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
from .reservation_rules import compute_reservation_fee, find_reservation_conflict, parse_hhmm_minutes, require_bookable_hours
from .reservations import edit_reservation, other_requests


def find_active_facility(conn: Conn, name: str) -> Row | None:
    """Look up an active reservable facility by its exact name; a near match could book the wrong place."""
    return conn.execute(
        "SELECT id, name, daily_fee, hourly_fee, deposit_amount FROM reservable_facilities "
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


def _read_hours(day: date, start: str, end: str) -> tuple[int, int] | str:
    """The minutes of the day an hourly rental starts and ends, or why it cannot be booked."""
    if not start or not end:
        return "Both start_time and end_time (HH:MM) are required for hourly rentals."
    try:
        st_min = parse_hhmm_minutes(start, "Start time")
        en_min = parse_hhmm_minutes(end, "End time")
        if en_min <= st_min:
            return "End time must be after start time."
        require_bookable_hours(day, st_min, en_min)
    except HTTPException as exc:
        # require_bookable_hours raises a list of field errors, the others the usual string.
        return exc.detail[0]["msg"] if isinstance(exc.detail, list) else str(exc.detail)
    return st_min, en_min


def create_facility_reservation_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    fname_req = str(args.get("facility_name") or "").strip()
    ev_date = parse_date(str(args["event_date"]), "event_date must be a valid YYYY-MM-DD date")
    if ev_date < city_today(conn):
        return {"ok": False, "error": "Reservation date cannot be in the past."}, None
    ev_title = str(args.get("event_title") or "Park / Facility Reservation").strip()
    req_name = str(args.get("requester_name") or username).strip() or username
    st_time = str(args.get("start_time") or "").strip()
    en_time = str(args.get("end_time") or "").strip()
    try:
        req_email = validate_optional_email(str(args.get("requester_email") or ""))
    except ValueError:
        return ({"ok": False, "error": "Please enter a valid requester email address"}, None)
    req_phone = str(args.get("requester_phone") or "").strip()
    notes = str(args.get("notes") or "").strip()
    fac = find_active_facility(conn, fname_req)
    if not fac:
        return {
            "ok": False,
            "error": f"Active facility matching '{fname_req}' not found. Ask the user if they would like to create it first.",
        }, None
    rental_mode = "hourly" if (st_time or en_time) else "full_day"
    st_min = 0
    en_min = 0
    if rental_mode == "hourly":
        if not (fac["hourly_fee"] or "").strip():
            return {"ok": False, "error": f"{fac['name']} is only available for full-day rentals."}, None
        read = _read_hours(ev_date, st_time, en_time)
        if isinstance(read, str):
            return {"ok": False, "error": read}, None
        st_min, en_min = read
        st_time = f"{st_min // 60:02d}:{st_min % 60:02d}"
        en_time = f"{en_min // 60:02d}:{en_min % 60:02d}"
    queries.lock_facility(conn, fac["id"])
    conflict = find_reservation_conflict(
        conn, fac["id"], ev_date, rental_mode, st_time, en_time, include_pending=True
    )
    if conflict:
        return {"ok": False, "error": f"Cannot reserve: {fac['name']} {conflict[1]}"}, None
    deposit = fac["deposit_amount"] or ""
    fee_amt = compute_reservation_fee(rental_mode, st_min, en_min, fac["daily_fee"] or "", fac["hourly_fee"] or "", deposit)
    year = city_today(conn).year
    entered = {
        "event_title": ev_title, "requester_name": req_name, "requester_email": req_email,
        "requester_phone": req_phone, "notes": notes,
    }
    require_screen_limits(PublicReservationIn, facility_id=fac["id"], event_date=ev_date.isoformat(), **entered)
    rid = queries.insert_reservation(conn, {
        "reservation_number": f"RES-{year}-{secrets.token_hex(6).upper()}",
        "facility_id": fac["id"],
        "facility_name": fac["name"],
        "event_date": ev_date,
        **entered,
        "fee_amount": fee_amt,
        "rental_mode": rental_mode,
        "start_time": st_time,
        "end_time": en_time,
        "status": "pending",
    })["id"]
    rnum = queries.number_reservation(conn, rid, year)["reservation_number"]
    return (
        {"ok": True, "reservation_id": rid, "reservation_number": rnum, "facility_name": fac["name"], "event_date": ev_date.isoformat(), "status": "pending"},
        {"tool": name, "summary": f"Created reservation request {rnum} for {fac['name']} on {long_date(ev_date)}", "route": "/app/calendar-manage"},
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
        {"summary": f"Set reservation {row['reservation_number']} to {row['status']}", "route": "/app/calendar-manage"},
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
