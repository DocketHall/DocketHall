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

"""AI Assistant tool execution handlers."""
from __future__ import annotations

from fastapi import HTTPException

from .. import audit
from ..ask_first import AskFirst
from ..db import pool
from ..field_errors import error_text
from ..rows import Conn
from ..tool_call import ToolCall, ToolResult
from .catalog import check_tool_access, find_tool
from .proposals import with_defaults

_ENTITY_ID_KEYS = (
    ("item_id", "agenda_items"),
    ("deleted_item_id", "agenda_items"),
    ("agenda_id", "agendas"),
    ("permit_id", "permits"),
    ("complaint_id", "complaints"),
    ("notice_id", "city_notices"),
    ("event_id", "calendar_events"),
    ("post_id", "blog_posts"),
    ("page_id", "city_pages"),
    ("record_id", "repository_documents"),
    ("section_id", "code_sections"),
    ("chapter_id", "code_chapters"),
    ("contractor_id", "contractor_licenses"),
    ("reservation_id", "facility_reservations"),
    ("facility_id", "reservable_facilities"),
    ("account_id", "utility_accounts"),
    ("bill_id", "municipal_bills"),
    ("citation_id", "municipal_bills"),
    ("request_id", "public_records_requests"),
    ("todo_id", "agenda_items"),
    ("comment_id", "blog_comments"),
    ("entry_id", "city_directory_entries"),
    ("faq_id", "city_faqs"),
    ("photo_id", "photo_items"),
    ("album_id", "photo_albums"),
    ("id", "ai_tool"),
)


def run_table_tool(conn: Conn, name: str, args: dict, user: dict, username: str) -> ToolResult | None:
    """Run a tool's handler in the caller's transaction, or return None when there is no such tool."""
    found = find_tool(name)
    handler = found[1].handler if found else None
    return handler(ToolCall(conn, name, args, user, username)) if handler else None


def _record_ai_tool_audit(conn: Conn, name: str, result_obj: dict, action_card: dict | None, username: str) -> None:
    found = find_tool(name)
    if (found and found[1].records_own_audit) or not action_card or not result_obj.get("ok"):
        return

    target_type = "ai_tool"
    target_id = ""
    for key, tbl in _ENTITY_ID_KEYS:
        val = result_obj.get(key)
        if val is not None and val != "":
            target_type = tbl
            target_id = str(val)
            break
    summary = str(action_card.get("summary") or name)[:500]
    audit.record_audit(username, f"ai.{name}", target_type, target_id, summary, conn=conn)


def execute_tool(name: str, args: dict, user: dict) -> tuple[dict, dict | None]:
    """Execute a validated tool call after enforcing module and permission checks."""
    denied = check_tool_access(name, user)
    if denied:
        return {"ok": False, "error": denied}, None
    args = with_defaults(name, args)

    found = find_tool(name)
    if found and found[1].action:
        return found[1].action(args, user)
    try:
        return _execute_in_transaction(name, args, user)
    except AskFirst:
        raise
    except HTTPException as exc:
        return {"ok": False, "error": error_text(exc)}, None


def _execute_in_transaction(name: str, args: dict, user: dict) -> tuple[dict, dict | None]:
    username = user["username"]
    with pool.connection() as conn, conn.transaction():
        res = run_table_tool(conn, name, args, user, username)
        if res is not None:
            _record_ai_tool_audit(conn, name, res[0], res[1], username)
            return res

    return {"ok": False, "error": f"Unknown tool: {name}"}, None
