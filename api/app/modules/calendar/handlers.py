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


from ...values.dates import in_words, parse_optional_date
from ...auth.roles import has_permission
from ...values.civic_time import city_today, clock_in_words
from ...db import pool
from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import sent_args, sent_flags, text_arg
from .coming_up import meetings_and_events, next_meeting
from .editing import create_event, delete_event, update_event
from .models import CalendarEventIn, CalendarEventPatch


def create_calendar_event_tool(args: dict, user: dict) -> ToolResult:
    texts = {k: text_arg(args, k) for k in ("title", "event_date", "start_time", "location", "description")}
    event = create_event(CalendarEventIn.model_validate({**texts, "is_public": bool(args.get("is_public"))}), user["username"])
    return (
        {"ok": True, "event_id": event["id"], "title": event["title"], "event_date": event["event_date"], "rental_warning": event["rental_warning"]},
        {"summary": f"Created calendar event: {event['title']} ({in_words(event['event_date'])})", "route": "/app/calendar-manage"},
    )


def _told(r: dict) -> dict:
    return {
        "id": r["id"], "agenda_id": r["agenda_id"], "title": r["title"], "event_date": r["event_date"].isoformat(),
        "start_time": clock_in_words(r["start_time"]), "location": r["location"], "category": r["category"], "description": r["description"][:200],
    }


def list_calendar_events_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    from_raw = str(args.get("from_date") or "").strip()
    # Without words or a day, what is still to come: the list is cut at 20, and past events would fill it.
    from_d = parse_optional_date(from_raw, "from_date must be a valid YYYY-MM-DD date") or (None if q else city_today(conn))
    rows = meetings_and_events(conn, q, from_d, public_only=not has_permission(user, "calendar.manage"))
    upcoming = next_meeting(conn)
    return (
        {
            "ok": True,
            "next_meeting": _told(upcoming) if upcoming else None,
            "events": [_told(r) for r in rows],
        },
        None,
    )


def delete_calendar_event_tool(args: dict, user: dict) -> ToolResult:
    event_id = int(args["event_id"])
    with pool.connection() as conn:
        title = delete_event(conn, event_id, user["username"])
    return (
        {"ok": True, "deleted_event_id": event_id},
        {"summary": f"Deleted calendar event '{title}'", "route": "/app/calendar-manage"},
    )


def update_calendar_event_tool(args: dict, user: dict) -> ToolResult:
    changes = {**sent_args(args, "title", "start_time", "location", "description"), **sent_flags(args, "is_public")}
    if day := text_arg(args, "event_date"):
        changes["event_date"] = day
    event = update_event(int(args["event_id"]), CalendarEventPatch.model_validate(changes), user["username"])
    return (
        {"ok": True, "event_id": event["id"], "title": event["title"], "event_date": event["event_date"], "rental_warning": event["rental_warning"]},
        {"summary": f"Updated calendar event '{event['title']}'", "route": "/app/calendar-manage"},
    )
