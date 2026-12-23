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


"""What the assistant's tools for this module do. ``calendar_tools.py`` says who may use each."""
from __future__ import annotations

from datetime import date

from .. import audit
from ..auth import config as auth_config
from ..auth.roles import has_permission
from ..city_calendar.events import delete_event, insert_event, update_event
from ..tool_call import ToolCall, ToolResult


def create_calendar_event_tool(call: ToolCall) -> ToolResult:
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


def list_calendar_events_tool(call: ToolCall) -> ToolResult:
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


def delete_calendar_event_tool(call: ToolCall) -> ToolResult:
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


def update_calendar_event_tool(call: ToolCall) -> ToolResult:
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
