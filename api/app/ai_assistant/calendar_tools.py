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

"""Assistant tools for the city calendar and facility reservations."""
from __future__ import annotations

import secrets
from datetime import date
from psycopg import sql
from fastapi import HTTPException

from ..auth.roles import has_permission
from ..civic_time import city_today
from .tool_helpers import (
    _find_active_facility,
)
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import audit
from ..auth import config as auth_config
from ..blog_utils import validate_optional_email
from ..money import require_fee, require_plain_amount
from ..city_calendar.routes import _compute_reservation_fee, _find_reservation_conflict, _parse_hhmm_minutes


def _create_calendar_event(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    title = str(args.get("title") or "").strip()
    ev_date = date.fromisoformat(str(args["event_date"]).strip())
    start_time = str(args.get("start_time") or "").strip()
    location = str(args.get("location") or "").strip()
    desc = str(args.get("description") or "").strip()
    row = conn.execute(
        "INSERT INTO calendar_events (title, event_date, start_time, location, description, is_public, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (title, ev_date, start_time, location, desc, bool(args.get("is_public")), username),
    ).fetchone()
    return (
        {"ok": True, "event_id": row[0], "title": title, "event_date": ev_date.isoformat()},
        {"tool": name, "summary": f"Created calendar event: {title} ({ev_date.isoformat()})", "route": "/app/calendar-manage"},
    )


def _list_calendar_events(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    from_raw = str(args.get("from_date") or "").strip()
    from_d = date.fromisoformat(from_raw) if from_raw else None
    like = f"%{q}%"
    pub_and = "" if has_permission(user, "calendar.manage") else " AND is_public = TRUE"
    if from_d is not None:
        rows = conn.execute(
            "SELECT id, title, event_date, start_time, location, category, description "
            "FROM calendar_events "
            "WHERE (%s = '' OR title ILIKE %s OR location ILIKE %s OR description ILIKE %s) "
            f"AND event_date >= %s{pub_and} ORDER BY event_date ASC, id ASC LIMIT 20",
            (q, like, like, like, from_d),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, title, event_date, start_time, location, category, description "
            "FROM calendar_events "
            f"WHERE (%s = '' OR title ILIKE %s OR location ILIKE %s OR description ILIKE %s){pub_and} "
            "ORDER BY event_date ASC, id ASC LIMIT 20",
            (q, like, like, like),
        ).fetchall()
    return (
        {
            "ok": True,
            "events": [
                {"id": r[0], "title": r[1], "event_date": r[2].isoformat() if r[2] else None, "start_time": r[3], "location": r[4], "category": r[5], "description": (r[6] or "")[:200]}
                for r in rows
            ],
        },
        None,
    )


def _list_facility_reservations(call: ToolCall) -> ToolResult:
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
                    "id": r[10],
                    "reservation_number": r[0],
                    "contact_verified": r[11],
                    "facility_name": r[1],
                    "event_date": r[2].isoformat() if r[2] else None,
                    "start_time": r[3],
                    "end_time": r[4],
                    "event_title": wrap_untrusted(r[5]),
                    "requester_name": wrap_untrusted(r[6]),
                    "status": r[7],
                    "payment_status": r[8],
                    "fee_amount": r[9],
                }
                for r in rows
            ],
        },
        None,
    )


def _list_facilities(call: ToolCall) -> ToolResult:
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
                    "id": r[0],
                    "name": r[1],
                    "description": (r[2] or "")[:200],
                    "daily_fee": r[3],
                    "hourly_fee": r[4],
                    "capacity": r[5],
                }
                for r in rows
            ],
        },
        None,
    )


def _create_facility(call: ToolCall) -> ToolResult:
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
        return {"ok": False, "error": exc.detail[0]["msg"]}, None
    existing = conn.execute("SELECT id, name FROM reservable_facilities WHERE LOWER(name) = LOWER(%s)", (fac_name,)).fetchone()
    if existing:
        return {
            "ok": False,
            "error": f"A facility named '{existing[1]}' already exists. Change it, or make it active again, in Calendar Settings.",
        }, None
    row = conn.execute(
        "INSERT INTO reservable_facilities (name, description, daily_fee, hourly_fee, capacity, is_active) "
        "VALUES (%s, %s, %s, %s, %s, TRUE) RETURNING id",
        (fac_name, desc, dfee, hfee, cap),
    ).fetchone()
    return (
        {"ok": True, "facility_id": row[0], "name": fac_name},
        {"tool": name, "summary": f"Created reservable facility '{fac_name}'", "route": "/app/preferences-calendar"},
    )


def _create_facility_reservation(call: ToolCall) -> ToolResult:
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
    fac = _find_active_facility(conn, fname_req)
    if not fac:
        return {
            "ok": False,
            "error": f"Active facility matching '{fname_req}' not found. Ask the user if they would like to create it first.",
        }, None
    rental_mode = "hourly" if (st_time or en_time) else "full_day"
    st_min = 0
    en_min = 0
    if rental_mode == "hourly":
        if not (fac[3] or "").strip():
            return {"ok": False, "error": f"{fac[1]} is only available for full-day rentals."}, None
        if not st_time or not en_time:
            return {"ok": False, "error": "Both start_time and end_time (HH:MM) are required for hourly rentals."}, None
        try:
            st_min = _parse_hhmm_minutes(st_time, "Start time")
            en_min = _parse_hhmm_minutes(en_time, "End time")
        except HTTPException as exc:
            return {"ok": False, "error": str(exc.detail)}, None
        if en_min <= st_min:
            return {"ok": False, "error": "End time must be after start time."}, None
        st_time = f"{st_min // 60:02d}:{st_min % 60:02d}"
        en_time = f"{en_min // 60:02d}:{en_min % 60:02d}"
    conn.execute("SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE", (fac[0],))
    conflict = _find_reservation_conflict(
        conn, fac[0], ev_date, rental_mode, st_time, en_time, include_pending=True
    )
    if conflict:
        return {"ok": False, "error": f"Cannot reserve: {fac[1]} {conflict[1]}"}, None
    deposit = (fac[4] if len(fac) > 4 else "") or ""
    fee_amt = _compute_reservation_fee(rental_mode, st_min, en_min, fac[2] or "", fac[3] or "", deposit)
    year = city_today(conn).year
    temp_num = f"RES-{year}-{secrets.token_hex(6).upper()}"
    row = conn.execute(
        "INSERT INTO facility_reservations "
        "(reservation_number, facility_id, facility_name, event_date, event_title, requester_name, "
        "requester_email, requester_phone, notes, fee_amount, rental_mode, start_time, end_time, status) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending') RETURNING id",
        (temp_num, fac[0], fac[1], ev_date, ev_title, req_name, req_email, req_phone, notes, fee_amt, rental_mode, st_time, en_time),
    ).fetchone()
    rid = row[0]
    rnum = f"RES-{year}-{rid:04d}-{secrets.token_hex(4).upper()}"
    conn.execute("UPDATE facility_reservations SET reservation_number = %s WHERE id = %s", (rnum, rid))
    return (
        {"ok": True, "reservation_id": rid, "reservation_number": rnum, "facility_name": fac[1], "event_date": ev_date.isoformat(), "status": "pending"},
        {"tool": name, "summary": f"Created reservation request {rnum} for {fac[1]} on {ev_date.isoformat()}", "route": "/app/calendar-manage"},
    )


def _delete_calendar_event(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Deleting calendar events is disabled in demo mode"}, None
    eid = int(args["event_id"])
    row = conn.execute("DELETE FROM calendar_events WHERE id = %s RETURNING title", (eid,)).fetchone()
    if not row:
        return {"ok": False, "error": f"Calendar event #{eid} not found"}, None
    audit.record_audit(username, "calendar.event_deleted", "calendar_events", eid, f"Deleted calendar event '{row[0]}' via AI assistant", conn=conn)
    return (
        {"ok": True, "deleted_event_id": eid},
        {"tool": name, "summary": f"Deleted calendar event '{row[0]}'", "route": "/app/calendar-manage"},
    )


def _update_calendar_event(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    eid = int(args["event_id"])
    sets, params = [], []
    for k in ("title", "start_time", "location", "description"):
        if args.get(k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
            params.append(str(args[k]).strip())
    if args.get("event_date"):
        sets.append(sql.SQL("event_date = %s"))
        params.append(date.fromisoformat(str(args["event_date"]).strip()))
    if args.get("is_public") is not None:
        sets.append(sql.SQL("is_public = %s"))
        params.append(bool(args["is_public"]))
    if not sets:
        return {"ok": False, "error": "No fields provided"}, None
    params.append(eid)
    row = conn.execute(
        sql.SQL("UPDATE calendar_events SET {} WHERE id = %s RETURNING id, title, event_date").format(
            sql.SQL(", ").join(sets)
        ),
        tuple(params),
    ).fetchone()
    if not row:
        return {"ok": False, "error": f"Calendar event #{eid} not found"}, None
    return (
        {"ok": True, "event_id": row[0], "title": row[1], "event_date": row[2].isoformat()},
        {"tool": name, "summary": f"Updated calendar event '{row[1]}'", "route": "/app/calendar-manage"},
    )


TOOLS: dict[str, ToolHandler] = {
    "create_calendar_event": _create_calendar_event,
    "list_calendar_events": _list_calendar_events,
    "list_facility_reservations": _list_facility_reservations,
    "list_facilities": _list_facilities,
    "create_facility": _create_facility,
    "create_facility_reservation": _create_facility_reservation,
    "delete_calendar_event": _delete_calendar_event,
    "update_calendar_event": _update_calendar_event,
}
