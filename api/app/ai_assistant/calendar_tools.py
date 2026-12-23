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
from typing import cast

from fastapi import HTTPException

from ..auth.roles import has_permission
from ..civic_time import city_today
from .tool_helpers import (
    find_active_facility,
    require_screen_limits,
)
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import audit
from ..auth import config as auth_config
from ..blog_utils import validate_optional_email
from ..money import require_fee, require_plain_amount
from ..city_calendar import rentals
from ..city_calendar.events import delete_event, insert_event, update_event
from ..city_calendar.routes import (
    FacilityIn,
    PublicReservationIn,
    compute_reservation_fee,
    find_reservation_conflict,
    parse_hhmm_minutes,
)


def _create_calendar_event(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    title = str(args.get("title") or "").strip()
    ev_date = date.fromisoformat(str(args["event_date"]).strip())
    start_time = str(args.get("start_time") or "").strip()
    location = str(args.get("location") or "").strip()
    desc = str(args.get("description") or "").strip()
    row = insert_event(conn, {
        "title": title,
        "event_date": ev_date,
        "start_time": start_time,
        "location": location,
        "description": desc,
        "is_public": bool(args.get("is_public")),
        "created_by": username,
    })
    return (
        {"ok": True, "event_id": row["id"], "title": title, "event_date": ev_date.isoformat()},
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
                {"id": r["id"], "title": r["title"], "event_date": r["event_date"].isoformat() if r["event_date"] else None, "start_time": r["start_time"], "location": r["location"], "category": r["category"], "description": (r["description"] or "")[:200]}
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


def _delete_calendar_event(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Deleting calendar events is disabled in demo mode"}, None
    eid = int(args["event_id"])
    title = delete_event(conn, eid)
    if title is None:
        return {"ok": False, "error": f"Calendar event #{eid} not found"}, None
    audit.record_audit(username, "calendar.event_deleted", "calendar_events", eid, f"Deleted calendar event '{title}' via AI assistant", conn=conn)
    return (
        {"ok": True, "deleted_event_id": eid},
        {"tool": name, "summary": f"Deleted calendar event '{title}'", "route": "/app/calendar-manage"},
    )


def _update_calendar_event(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    eid = int(args["event_id"])
    changes: dict = {}
    for k in ("title", "start_time", "location", "description"):
        if args.get(k) is not None:
            changes[k] = str(args[k]).strip()
    if args.get("event_date"):
        changes["event_date"] = date.fromisoformat(str(args["event_date"]).strip())
    if args.get("is_public") is not None:
        changes["is_public"] = bool(args["is_public"])
    if not changes:
        return {"ok": False, "error": "No fields provided"}, None
    row = update_event(conn, eid, changes)
    if not row:
        return {"ok": False, "error": f"Calendar event #{eid} not found"}, None
    return (
        {"ok": True, "event_id": row["id"], "title": row["title"], "event_date": row["event_date"].isoformat()},
        {"tool": name, "summary": f"Updated calendar event '{row['title']}'", "route": "/app/calendar-manage"},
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
