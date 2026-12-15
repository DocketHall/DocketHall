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



from ..ai_tools_ext import (
    execute_ext_tool,
)
from ..auth import is_demo_mode
from ..db import pool
from ..external_search import search_external_websites
from .declarations import *  # noqa: F401,F403
from .tool_helpers import *  # noqa: F401,F403

from .exec_agendas_cms import execute_agendas_cms_tool
from .exec_ops_permits import execute_ops_permits_tool
from .exec_search_records import execute_search_records_tool

def _execute_tool(name: str, args: dict, user: dict) -> tuple[dict, dict | None]:
    """Execute a validated tool call after enforcing module and permission checks."""
    denied = _check_tool_access(name, user)
    if denied:
        return {"ok": False, "error": denied}, None

    if name == "search_external_website":
        if is_demo_mode():
            return {"ok": False, "error": "External website search is disabled in Demo Mode."}, None
        ext_urls = _load_external_search_urls()
        if not ext_urls:
            return {"ok": False, "error": "No external websites are configured."}, None
        q = str(args.get("query") or "").strip()
        site_url = str(args.get("site_url") or "").strip()
        return search_external_websites(q, ext_urls, site_url), None
    if name == "read_record_file":
        from .exec_search_records import read_record_file_tool

        return read_record_file_tool(args, user)
    if name == "read_permit_document":
        from .exec_ops_permits import read_permit_document_tool

        return read_permit_document_tool(args, user)
    username = user["username"]
    with pool.connection() as conn:
        for handler in (
            execute_agendas_cms_tool,
            execute_ops_permits_tool,
            execute_search_records_tool,
        ):
            res = handler(conn, name, args, user, username)
            if res is not None:
                return res
        ext_res = execute_ext_tool(conn, name, args, user)
        if ext_res is not None:
            return ext_res

    return {"ok": False, "error": f"Unknown tool: {name}"}, None
