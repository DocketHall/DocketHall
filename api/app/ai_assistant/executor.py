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

from ..auth.config import is_demo_mode
from ..db import pool
from ..external_search import search_external_websites
from .providers import (
    load_external_search_urls,
)
from .tool_helpers import (
    check_tool_access,
)

from .proposals import with_defaults
from .rest_actions import REST_ACTIONS, run_rest_action
from .. import audit
from ..docs import search_guides
from ..tool_call import ToolCall, ToolHandler, ToolResult, dispatch
from . import (
    admin_tools,
    agenda_tools,
    billing_tools,
    calendar_tools,
    codification_tools,
    complaint_tools,
    permit_tools,
    records_tools,
    website_tools,
)
from .agenda_tools import add_agenda_item_attachment_tool, delete_agenda_item_tool
from .permit_tools import read_permit_document_tool
from .records_tools import read_record_file_tool
from ..registry import find_assistant_tool
from ..rows import Conn

_SELF_AUDITED_TOOLS = {
    "create_form",
    "update_form",
    "record_bill_payment",
    "update_user_role",
    "toggle_module",
}

_ENTITY_ID_KEYS = (
    ("item_id", "agenda_items"),
    ("deleted_item_id", "agenda_items"),
    ("agenda_id", "agendas"),
    ("permit_id", "permits"),
    ("complaint_id", "complaints"),
    ("notice_id", "public_notices"),
    ("event_id", "calendar_events"),
    ("post_id", "blog_posts"),
    ("page_id", "city_pages"),
    ("record_id", "records"),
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
    ("entry_id", "directory_entries"),
    ("photo_id", "photo_items"),
    ("album_id", "photo_albums"),
    ("id", "ai_tool"),
)


# Every tool that runs inside one database transaction, gathered from the subject files.
_TABLE_TOOLS: dict[str, ToolHandler] = {
    name: handler
    for module in (
        admin_tools,
        agenda_tools,
        billing_tools,
        calendar_tools,
        codification_tools,
        complaint_tools,
        permit_tools,
        records_tools,
        website_tools,
    )
    for name, handler in module.TOOLS.items()
}


def run_table_tool(conn: Conn, name: str, args: dict, user: dict, username: str) -> ToolResult | None:
    """Run a table tool in the caller's transaction, or return None when there is no such tool."""
    call = ToolCall(conn, name, args, user, username)
    found = None if name in _TABLE_TOOLS else find_assistant_tool(name)
    return found[1].handler(call) if found else dispatch(_TABLE_TOOLS, call)


def _record_ai_tool_audit(conn: Conn, name: str, result_obj: dict, action_card: dict | None, username: str) -> None:
    if name in _SELF_AUDITED_TOOLS or not action_card or not result_obj.get("ok"):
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


def execute_tool(name: str, args: dict, user: dict) -> tuple[dict, dict | None]:  # noqa: C901
    """Execute a validated tool call after enforcing module and permission checks."""
    denied = check_tool_access(name, user)
    if denied:
        return {"ok": False, "error": denied}, None
    args = with_defaults(name, args)

    if name == "search_external_website":
        if is_demo_mode():
            return {"ok": False, "error": "External website search is disabled in Demo Mode."}, None
        ext_urls = load_external_search_urls()
        if not ext_urls:
            return {"ok": False, "error": "No external websites are configured."}, None
        q = str(args.get("query") or "").strip()
        site_url = str(args.get("site_url") or "").strip()
        return search_external_websites(q, ext_urls, site_url), None
    if name == "search_help":
        return {"ok": True, "guides": search_guides(user, str(args.get("query") or ""))}, None
    if name == "read_record_file":
        return read_record_file_tool(args, user)
    if name == "read_permit_document":
        return read_permit_document_tool(args)
    if name == "add_agenda_item_attachment":
        return add_agenda_item_attachment_tool(args, user)
    if name == "delete_agenda_item":
        return delete_agenda_item_tool(args, user)
    if name in REST_ACTIONS:
        return run_rest_action(name, args, user)
    try:
        return _execute_in_transaction(name, args, user)
    except HTTPException as exc:
        return {"ok": False, "error": str(exc.detail)}, None


def _execute_in_transaction(name: str, args: dict, user: dict) -> tuple[dict, dict | None]:
    username = user["username"]
    with pool.connection() as conn, conn.transaction():
        res = run_table_tool(conn, name, args, user, username)
        if res is not None:
            _record_ai_tool_audit(conn, name, res[0], res[1], username)
            return res

    return {"ok": False, "error": f"Unknown tool: {name}"}, None
