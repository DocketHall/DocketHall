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

from ..saving.ask_first import AskFirst
from ..db import pool
from ..values.field_errors import error_text
from ..db.rows import Conn
from ..registry.tool_call import ToolCall, ToolResult
from .catalog import check_tool_access, find_tool
from .proposals import with_defaults


def run_table_tool(conn: Conn, name: str, args: dict, user: dict, username: str) -> ToolResult | None:
    """Run a tool that only reads on this connection, or return None when no such tool reads this way."""
    found = find_tool(name)
    handler = found[1].handler if found else None
    return handler(ToolCall(conn, name, args, user, username)) if handler else None


def execute_tool(name: str, args: dict, user: dict) -> ToolResult:
    """Execute a validated tool call after enforcing module and permission checks."""
    denied = check_tool_access(name, user)
    if denied:
        return {"ok": False, "error": denied}, None
    args = with_defaults(name, args)

    found = find_tool(name)
    if found and found[1].action:
        return found[1].action(args, user)
    try:
        with pool.connection() as conn, conn.transaction():
            done = run_table_tool(conn, name, args, user, user["username"])
    except AskFirst:
        raise
    except HTTPException as exc:
        return {"ok": False, "error": error_text(exc)}, None
    return done or ({"ok": False, "error": f"Unknown tool: {name}"}, None)
