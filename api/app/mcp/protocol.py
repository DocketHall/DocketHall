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

"""MCP Streamable HTTP JSON-RPC 2.0 dispatch reusing the AI assistant tool catalog."""
from __future__ import annotations

import json
import logging
from typing import Any

from ..ai_assistant.catalog import all_tools, check_tool_access, find_tool
from ..ai_assistant.conversation import STAFF_LIMITS, fit_result
from ..ai_assistant.executor import execute_tool
from ..ai_assistant.providers import load_external_search_urls
from ..saving.ask_first import AskFirst
from ..auth.config import is_demo_mode

logger = logging.getLogger(__name__)

PROTOCOL_VERSION = "2025-03-26"
SERVER_NAME = "DocketHall"
SERVER_VERSION = "0.1.0"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602


def jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def gemini_schema_to_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert an AssistantTool parameter schema (uppercase Gemini types) to JSON Schema."""
    converted: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "type" and isinstance(value, str):
            converted[key] = value.lower()
        elif key == "properties" and isinstance(value, dict):
            converted[key] = {
                prop_name: gemini_schema_to_json_schema(prop_schema)
                if isinstance(prop_schema, dict)
                else prop_schema
                for prop_name, prop_schema in value.items()
            }
        elif key == "items" and isinstance(value, dict):
            converted[key] = gemini_schema_to_json_schema(value)
        else:
            converted[key] = value
    return converted


def check_mcp_tool_access(name: str, user: dict) -> str | None:
    """Return None if `user` may invoke `name` over MCP, else a denial reason."""
    found = find_tool(name)
    if not found:
        return f"Unknown or unauthorized tool: {name}"
    _module_id, tool = found
    if tool.admin_only:
        return f"Administrator tool '{name}' is not available over MCP without an explicit permission scope."
    if tool.changes_data and user.get("token_access_mode") != "read_write":
        return "This personal access token is read-only."
    return check_tool_access(name, user)


def _external_search_available() -> bool:
    return (not is_demo_mode()) and bool(load_external_search_urls())


def list_mcp_tools(user: dict) -> list[dict[str, Any]]:
    has_ext = _external_search_available()
    tools: list[dict[str, Any]] = []
    for tool in all_tools():
        if tool.name == "search_external_website" and not has_ext:
            continue
        if check_mcp_tool_access(tool.name, user) is not None:
            continue
        tools.append({
            "name": tool.name,
            "description": tool.description,
            "inputSchema": gemini_schema_to_json_schema(tool.parameters),
        })
    return tools


def _tool_response(payload: dict[str, Any], *, is_error: bool) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, default=str)}],
        "isError": is_error,
    }


def call_mcp_tool(name: str, arguments: dict[str, Any], user: dict) -> dict[str, Any]:
    denied = check_mcp_tool_access(name, user)
    if denied:
        return _tool_response({"ok": False, "error": denied}, is_error=True)

    found = find_tool(name)
    if found and found[1].changes_data:
        logger.info(
            "mcp.tool_call user=%s token=%s tool=%s",
            user.get("username", ""),
            user.get("token_prefix", ""),
            name,
        )

    try:
        result, _meta = execute_tool(name, arguments, user)
    except AskFirst as exc:
        safe_question = {k: v for k, v in exc.question.items() if k != "seen"}
        return _tool_response(
            {
                "ok": False,
                "error": str(exc.detail),
                "confirmation_required": True,
                "question": safe_question,
                "hint": "This action requires confirmation in the DocketHall web app.",
            },
            is_error=True,
        )

    fitted = fit_result(result, STAFF_LIMITS.result)
    return _tool_response(fitted, is_error=fitted.get("ok") is False)


def _dispatch_tools_call(req_id: Any, params: dict[str, Any], user: dict) -> dict[str, Any]:
    name = params.get("name")
    if not isinstance(name, str) or not name.strip():
        return jsonrpc_error(req_id, INVALID_PARAMS, "Tool name must be a non-empty string.")
    arguments = params.get("arguments")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return jsonrpc_error(req_id, INVALID_PARAMS, "Tool arguments must be an object.")
    return jsonrpc_result(req_id, call_mcp_tool(name.strip(), arguments, user))


def handle_jsonrpc_message(message: Any, user: dict) -> dict[str, Any] | None:
    """Handle one JSON-RPC 2.0 message. Returns None for notifications."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return jsonrpc_error(None, INVALID_REQUEST, "Invalid JSON-RPC 2.0 request.")
    method = message.get("method")
    if not isinstance(method, str) or not method:
        return jsonrpc_error(message.get("id"), INVALID_REQUEST, "Request method must be a string.")
    if "id" not in message:
        return None
    req_id = message["id"]
    params = message.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return jsonrpc_error(req_id, INVALID_PARAMS, "Request params must be an object.")

    if method == "initialize":
        return jsonrpc_result(
            req_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        )
    if method == "ping":
        return jsonrpc_result(req_id, {})
    if method == "tools/list":
        return jsonrpc_result(req_id, {"tools": list_mcp_tools(user)})
    if method == "tools/call":
        return _dispatch_tools_call(req_id, params, user)
    return jsonrpc_error(req_id, METHOD_NOT_FOUND, f"Method not found: {method}")
