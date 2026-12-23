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

"""What the assistant's tools for this module do. ``reservations_tools.py`` says who may use each."""
from __future__ import annotations

import secrets
from datetime import date
from typing import cast

from fastapi import HTTPException

from ..email_addresses import validate_optional_email
from ..city_calendar import rentals
from ..city_calendar.routes import (
    FacilityIn,
    PublicReservationIn,
    ReservationPatch,
    compute_reservation_fee,
    edit_reservation,
    find_reservation_conflict,
    parse_hhmm_minutes,
)
from ..civic_time import city_today
from ..db import pool
from ..money import require_fee, require_plain_amount
from ..rows import Conn, Row
from ..tool_call import ToolCall, ToolResult
from ..tool_helpers import (
    require_screen_limits,
    text_arg,
)
from ..untrusted_text import wrap_untrusted


def find_active_facility(conn: Conn, name: str) -> Row | None:
    """Look up an active reservable facility by its exact name; a near match could book the wrong place."""
    return conn.execute(
        "SELECT id, name, daily_fee, hourly_fee, deposit_amount FROM reservable_facilities "
        "WHERE is_active = TRUE AND LOWER(trim(name)) = LOWER(trim(%s)) ORDER BY id LIMIT 1",
        (name,),
    ).fetchone()


def list_facility_reservations_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    like = f"%{q}%"
    rows = conn.execute(
        "SELECT reservation_number, facility_name, event_date, start_time, end_time, event_title, requester_name, status, payment_status, fee_amount, id, contact_verified "
        "FROM facility_reservations "
        "WHERE (%s = '' OR reservation_number ILIKE %s OR facility_name ILIKE %s OR event_title ILIKE %s OR requester_name ILIKE %s) "
        "AND ((%s = '' AND status <> 'unconfirmed') OR LOWER(status) = %s) ORDER BY event_date DESC, id DESC LIMIT 20",
        (q, like, like, like, like, st_f, st_f),
    ).fetchall()
    return (
        {
            "ok": True,
            "reservations": [
                {
                    "id": r["id"],
                    "reservation_number": r["reservation_number"],
                    "contact_verified": r["contact_verified"],
                    "facility_name": r["facility_name"],
                    "event_date": r["event_date"].isoformat() if r["event_date"] else None,
                    "start_time": r["start_time"],
                    "end_time": r["end_time"],
                    "event_title": wrap_untrusted(r["event_title"]),
                    "requester_name": wrap_untrusted(r["requester_name"]),
                    "status": r["status"],
                    "payment_status": r["payment_status"],
                    "fee_amount": r["fee_amount"],
                }
                for r in rows
            ],
        },
        None,
    )


def list_facilities_tool(call: ToolCall) -> ToolResult:
    conn = call.conn
    rows = conn.execute(
        "SELECT id, name, description, daily_fee, hourly_fee, capacity, is_active "
        "FROM reservable_facilities WHERE is_active = TRUE ORDER BY sort_order ASC, id ASC"
    ).fetchall()
    return (
        {
            "ok": True,
            "facilities": [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "description": (r["description"] or "")[:200],
                    "daily_fee": r["daily_fee"],
                    "hourly_fee": r["hourly_fee"],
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
    if not fac_name:
        return {"ok": False, "error": "Facility name is required"}, None
    desc = str(args.get("description") or "").strip()
    dfee = str(args.get("daily_fee") or "$0.00").strip() or "$0.00"
    hfee = str(args.get("hourly_fee") or "").strip()
    cap = str(args.get("capacity") or "").strip()
    try:
        require_fee(dfee, "daily_fee")
        require_plain_amount(hfee, "hourly_fee")
    except HTTPException as exc:
        # require_fee and require_plain_amount raise a list of field errors, not the usual string.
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
    row = rentals.insert_facility(conn, {**values, "is_active": True})
    return (
        {"ok": True, "facility_id": row["id"], "name": fac_name},
        {"tool": name, "summary": f"Created reservable facility '{fac_name}'", "route": "/app/preferences-calendar"},
    )


def create_facility_reservation_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    fname_req = str(args.get("facility_name") or "").strip()
    ev_date = date.fromisoformat(str(args["event_date"]).strip())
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
        if not st_time or not en_time:
            return {"ok": False, "error": "Both start_time and end_time (HH:MM) are required for hourly rentals."}, None
        try:
            st_min = parse_hhmm_minutes(st_time, "Start time")
            en_min = parse_hhmm_minutes(en_time, "End time")
        except HTTPException as exc:
            return {"ok": False, "error": str(exc.detail)}, None
        if en_min <= st_min:
            return {"ok": False, "error": "End time must be after start time."}, None
        st_time = f"{st_min // 60:02d}:{st_min % 60:02d}"
        en_time = f"{en_min // 60:02d}:{en_min % 60:02d}"
    conn.execute("SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE", (fac["id"],))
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
    rid = rentals.insert_reservation(conn, {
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
    rnum = rentals.number_reservation(conn, rid, year)["reservation_number"]
    return (
        {"ok": True, "reservation_id": rid, "reservation_number": rnum, "facility_name": fac["name"], "event_date": ev_date.isoformat(), "status": "pending"},
        {"tool": name, "summary": f"Created reservation request {rnum} for {fac['name']} on {ev_date.isoformat()}", "route": "/app/calendar-manage"},
    )


def decide_facility_reservation_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    status = text_arg(args, "status").lower()
    row = edit_reservation(
        int(args["reservation_id"]),
        ReservationPatch.model_validate({
            "status": "declined" if status == "denied" else status,
            "staff_notes": text_arg(args, "staff_notes") or None,
        }),
        user,
    )
    return (
        {"ok": True, "reservation_id": row["id"], "reservation_number": row["reservation_number"], "status": row["status"]},
        {"summary": f"Set reservation {row['reservation_number']} to {row['status']}", "route": "/app/calendar-manage"},
    )


def name_facility(args: dict, planned: list[dict]) -> dict:
    """The arguments with the facility's exact name. One that is proposed at the same time need not exist yet."""
    wanted = str(args.get("facility_name") or "").strip()
    with pool.connection() as conn:
        facility = find_active_facility(conn, wanted)
        available = [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM reservable_facilities WHERE is_active = TRUE ORDER BY sort_order, id"
            ).fetchall()
        ]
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
