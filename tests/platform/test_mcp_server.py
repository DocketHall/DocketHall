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

"""Tests for the experimental PAT-backed MCP server."""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.ai_assistant.streaming import Places
from app.answers.refused import answer_refusals
from app.refusals import Refusal
from app.saving.ask_first import AskFirst
from app.auth import tokens
from app.mcp import protocol, routes
from app.registry.module_parts import AssistantTool


def _make_request(method: str = "POST", path: str = "/api/mcp", headers: dict[str, str] | None = None) -> Request:
    raw_headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()]
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "scheme": "http",
    }
    return Request(scope)


def _fake_tool(
    name: str,
    *,
    changes_data: bool = False,
    admin_only: bool = False,
    permissions: tuple[str, ...] = (),
) -> AssistantTool:
    return AssistantTool(
        name=name,
        description=f"Test tool {name}",
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search text"},
                "limit": {"type": "INTEGER"},
                "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
            },
            "required": ["query"],
        },
        permissions=permissions,
        admin_only=admin_only,
        changes_data=changes_data,
        handler=(None if changes_data else lambda call: ({"ok": True}, None)),
        action=(lambda args, user: ({"ok": True}, None)) if changes_data else None,
    )


def test_mcp_use_permission_excluded_from_token_scopes():
    user = {"permissions": ["agendas.view", "tokens.use", "mcp.use"]}
    scope_keys = {entry["key"] for entry in tokens.available_scopes_for(user)}
    assert "tokens.use" not in scope_keys
    assert "mcp.use" not in scope_keys

    with pytest.raises(Refusal) as exc:
        tokens.validate_token_scopes(user, ["mcp.use"])
    assert exc.value.status_code == 400


def test_gemini_schema_to_json_schema_converts_nested_types():
    src = {
        "type": "OBJECT",
        "properties": {
            "query": {"type": "STRING"},
            "nested": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {"flag": {"type": "BOOLEAN"}},
                },
            },
        },
        "required": ["query"],
    }
    converted = protocol.gemini_schema_to_json_schema(src)
    assert converted == {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "nested": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"flag": {"type": "boolean"}},
                },
            },
        },
        "required": ["query"],
    }

    passthrough = {"type": ["STRING", "NULL"], "items": ["STRING"]}
    assert protocol.gemini_schema_to_json_schema(passthrough) == passthrough


def test_authenticate_token_enforce_http_method_false_allows_read_only_on_post(monkeypatch):
    monkeypatch.setattr(tokens, "tokens_enabled", lambda: True)
    fake_row = {
        "token_id": 1,
        "token_name": "MCP Read",
        "token_prefix": "dh_pat_abc1234",
        "scopes": ["permits.manage"],
        "access_mode": "read",
        "expires_at": datetime.now(UTC) + timedelta(days=30),
        "last_used_at": datetime.now(UTC),
        "id": 7,
        "username": "alice",
        "role": "admin_staff",
        "permissions": ["tokens.use", "mcp.use"],
        "email": "alice@example.gov",
        "is_default_password": False,
        "email_verified": True,
        "first_name": "Alice",
        "last_name": "Smith",
    }
    mock_conn = MagicMock()
    mock_conn.execute.return_value.fetchone.return_value = fake_row
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value = mock_conn
    mock_ctx.__exit__.return_value = False
    monkeypatch.setattr(tokens.pool, "reading", lambda: mock_ctx)

    req = _make_request("POST", "/api/mcp", {"Authorization": "Bearer dh_pat_secret"})
    with pytest.raises(Refusal) as exc:
        tokens.authenticate_token(req, "dh_pat_secret")
    assert exc.value.status_code == 403

    user = tokens.authenticate_token(req, "dh_pat_secret", enforce_http_method=False)
    assert user is not None
    assert user["mcp_allowed"] is True
    assert user["token_access_mode"] == "read"
    assert user["permissions"] == ["permits.manage"]


def test_authenticate_token_sets_mcp_allowed_false_without_live_permission(monkeypatch):
    monkeypatch.setattr(tokens, "tokens_enabled", lambda: True)
    fake_row = {
        "token_id": 2,
        "token_name": "No MCP",
        "token_prefix": "dh_pat_def5678",
        "scopes": ["permits.manage"],
        "access_mode": "read_write",
        "expires_at": datetime.now(UTC) + timedelta(days=30),
        "last_used_at": datetime.now(UTC),
        "id": 8,
        "username": "bob",
        "role": "admin_staff",
        "permissions": ["tokens.use"],
        "email": "bob@example.gov",
        "is_default_password": False,
        "email_verified": True,
        "first_name": "Bob",
        "last_name": "Jones",
    }
    mock_conn = MagicMock()
    mock_conn.execute.return_value.fetchone.return_value = fake_row
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value = mock_conn
    mock_ctx.__exit__.return_value = False
    monkeypatch.setattr(tokens.pool, "reading", lambda: mock_ctx)

    req = _make_request("POST", "/api/mcp", {"Authorization": "Bearer dh_pat_secret"})
    user = tokens.authenticate_token(req, "dh_pat_secret", enforce_http_method=False)
    assert user is not None
    assert user["mcp_allowed"] is False


def test_access_mode_and_admin_only_write_rules(monkeypatch):
    tools_map = {
        "search_permits": _fake_tool("search_permits", permissions=("permits.manage",)),
        "update_permit": _fake_tool("update_permit", changes_data=True, permissions=("permits.manage",)),
        "list_users": _fake_tool("list_users", admin_only=True),
        "toggle_module": _fake_tool("toggle_module", admin_only=True, changes_data=True),
    }
    monkeypatch.setattr(protocol, "all_tools", lambda: list(tools_map.values()))
    monkeypatch.setattr(protocol, "find_tool", lambda name: ("", tools_map[name]) if name in tools_map else None)
    monkeypatch.setattr(protocol, "check_tool_access", lambda name, user: None)
    monkeypatch.setattr(protocol, "_external_search_available", lambda: False)

    read_user = {"role": "admin_staff", "token_access_mode": "read", "permissions": ["permits.manage"]}
    assert [t["name"] for t in protocol.list_mcp_tools(read_user)] == ["search_permits"]
    assert protocol.check_mcp_tool_access("update_permit", read_user) == "This personal access token is read-only."

    admin_rw_user = {"role": "admin", "token_access_mode": "read_write", "permissions": ["permits.manage"]}
    assert [t["name"] for t in protocol.list_mcp_tools(admin_rw_user)] == [
        "search_permits",
        "update_permit",
    ]
    assert "not available over MCP" in (protocol.check_mcp_tool_access("list_users", admin_rw_user) or "")
    assert "not available over MCP" in (protocol.check_mcp_tool_access("toggle_module", admin_rw_user) or "")
    assert "Unknown or unauthorized tool" in (protocol.check_mcp_tool_access("no_such_tool", admin_rw_user) or "")


def test_external_search_availability_requires_non_demo_and_configured_urls(monkeypatch):
    monkeypatch.setattr(protocol, "is_demo_mode", lambda: True)
    monkeypatch.setattr(protocol, "load_external_search_urls", lambda: ["https://example.gov"])
    assert protocol._external_search_available() is False

    monkeypatch.setattr(protocol, "is_demo_mode", lambda: False)
    monkeypatch.setattr(protocol, "load_external_search_urls", lambda: [])
    assert protocol._external_search_available() is False

    monkeypatch.setattr(protocol, "load_external_search_urls", lambda: ["https://example.gov"])
    assert protocol._external_search_available() is True


def test_call_mcp_tool_handles_ask_first_and_errors(monkeypatch, caplog):
    write_tool = _fake_tool("dangerous_write", changes_data=True, permissions=("permits.manage",))
    read_tool = _fake_tool("read_tool", changes_data=False, permissions=("permits.manage",))
    tools = {"dangerous_write": write_tool, "read_tool": read_tool}
    monkeypatch.setattr(protocol, "find_tool", lambda name: ("", tools[name]) if name in tools else None)
    monkeypatch.setattr(protocol, "check_tool_access", lambda name, user: None)

    executed = []

    def raise_ask_first(name, args, user):
        executed.append(name)
        raise AskFirst({"key": "k", "seen": "deadbeef01234567", "title": "Are you sure?"}, "Confirmation required")

    monkeypatch.setattr(protocol, "execute_tool", raise_ask_first)

    user = {"username": "alice", "token_prefix": "dh_pat_abc", "token_access_mode": "read_write"}
    resp = protocol.call_mcp_tool("dangerous_write", {}, user)
    assert resp["isError"] is True
    payload = json.loads(resp["content"][0]["text"])
    assert payload["confirmation_required"] is True
    assert payload["question"] == {"key": "k", "title": "Are you sure?"}
    assert "seen" not in payload["question"]

    executed.clear()
    read_only_user = {"username": "alice", "token_prefix": "dh_pat_abc", "token_access_mode": "read"}
    denied_resp = protocol.call_mcp_tool("dangerous_write", {}, read_only_user)
    assert denied_resp["isError"] is True
    assert "read-only" in json.loads(denied_resp["content"][0]["text"])["error"]
    assert executed == []

    monkeypatch.setattr(protocol, "execute_tool", lambda name, args, u: ({"ok": False, "error": "boom"}, None))
    caplog.clear()
    with caplog.at_level("INFO", logger=protocol.logger.name):
        fail_resp = protocol.call_mcp_tool("read_tool", {}, read_only_user)
    assert fail_resp["isError"] is True
    assert json.loads(fail_resp["content"][0]["text"])["error"] == "boom"
    assert not any("mcp.tool_call" in rec.message for rec in caplog.records)

    monkeypatch.setattr(protocol, "execute_tool", lambda name, args, u: ({"ok": True, "value": 1}, None))
    ok_resp = protocol.call_mcp_tool("read_tool", {}, read_only_user)
    assert ok_resp["isError"] is False


def test_handle_jsonrpc_message_lifecycle(monkeypatch):
    user = {"username": "alice", "token_access_mode": "read", "permissions": ["permits.manage"]}
    assert protocol.handle_jsonrpc_message({"jsonrpc": "2.0", "method": "notifications/initialized"}, user) is None

    init_resp = protocol.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, user)
    assert init_resp is not None
    assert init_resp["result"]["protocolVersion"] == protocol.PROTOCOL_VERSION
    assert init_resp["result"]["serverInfo"]["name"] == protocol.SERVER_NAME

    ping_resp = protocol.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "ping"}, user)
    assert ping_resp == {"jsonrpc": "2.0", "id": 2, "result": {}}

    bad_resp = protocol.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 3, "method": "unknown/method"}, user)
    assert bad_resp is not None
    assert bad_resp["error"]["code"] == protocol.METHOD_NOT_FOUND

    assert protocol.handle_jsonrpc_message(["not-a-dict"], user)["error"]["code"] == protocol.INVALID_REQUEST
    assert protocol.handle_jsonrpc_message({"jsonrpc": "1.0", "id": 4, "method": "ping"}, user)["error"]["code"] == protocol.INVALID_REQUEST
    bad_method = protocol.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 5, "method": ""}, user)
    assert bad_method is not None and bad_method["id"] == 5 and bad_method["error"]["code"] == protocol.INVALID_REQUEST
    bad_params = protocol.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 6, "method": "ping", "params": []}, user)
    assert bad_params is not None and bad_params["error"]["code"] == protocol.INVALID_PARAMS

    read_tool = _fake_tool("search_permits", permissions=("permits.manage",))
    monkeypatch.setattr(protocol, "all_tools", lambda: [read_tool])
    monkeypatch.setattr(protocol, "find_tool", lambda name: ("", read_tool) if name == "search_permits" else None)
    monkeypatch.setattr(protocol, "check_tool_access", lambda name, u: None)
    monkeypatch.setattr(protocol, "_external_search_available", lambda: False)
    monkeypatch.setattr(protocol, "execute_tool", lambda name, args, u: ({"ok": True, "args": args}, None))

    list_resp = protocol.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 7, "method": "tools/list"}, user)
    assert list_resp is not None and [t["name"] for t in list_resp["result"]["tools"]] == ["search_permits"]

    missing_name = protocol.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "  "}}, user)
    assert missing_name is not None and missing_name["error"]["code"] == protocol.INVALID_PARAMS

    bad_args = protocol.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "search_permits", "arguments": "bad"}},
        user,
    )
    assert bad_args is not None and bad_args["error"]["code"] == protocol.INVALID_PARAMS

    call_resp = protocol.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "search_permits"}},
        user,
    )
    assert call_resp is not None and call_resp["result"]["isError"] is False
    assert json.loads(call_resp["result"]["content"][0]["text"]) == {"ok": True, "args": {}}


def test_mcp_routes_auth_gates(monkeypatch):
    from fastapi import FastAPI

    app = FastAPI()
    answer_refusals(app)
    app.include_router(routes.router)
    client = TestClient(app)

    monkeypatch.setattr(routes, "tokens_enabled", lambda: False)
    assert client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401
    assert (
        client.post(
            "/api/mcp",
            headers={"Authorization": "Bearer dh_pat_disabled"},
            json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        ).status_code
        == 404
    )

    monkeypatch.setattr(routes, "tokens_enabled", lambda: True)
    assert client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401

    monkeypatch.setattr(routes, "authenticate_token", lambda req, tok, enforce_http_method=False: None)
    assert (
        client.post(
            "/api/mcp",
            headers={"Authorization": "Bearer dh_pat_invalid"},
            json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        ).status_code
        == 401
    )

    monkeypatch.setattr(
        routes,
        "authenticate_token",
        lambda req, tok, enforce_http_method=False: {"id": 1, "username": "bob", "mcp_allowed": False},
    )
    assert (
        client.post(
            "/api/mcp",
            headers={"Authorization": "Bearer dh_pat_valid"},
            json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        ).status_code
        == 403
    )

    monkeypatch.setattr(
        routes,
        "authenticate_token",
        lambda req, tok, enforce_http_method=False: {
            "id": 1,
            "username": "alice",
            "mcp_allowed": True,
            "token_access_mode": "read",
            "permissions": [],
        },
    )
    ok_resp = client.post(
        "/api/mcp",
        headers={"Authorization": "Bearer dh_pat_valid"},
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json() == {"jsonrpc": "2.0", "id": 1, "result": {}}

    notif_resp = client.post(
        "/api/mcp",
        headers={"Authorization": "Bearer dh_pat_valid"},
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert notif_resp.status_code == 202

    assert client.get("/api/mcp").status_code == 405
    assert client.delete("/api/mcp").status_code == 405


def test_mcp_ignores_x_confirmed_header(monkeypatch):
    from fastapi import FastAPI
    from app.saving.ask_first import HEADER, HeadersMiddleware, ask_first

    app = FastAPI()
    answer_refusals(app)
    app.add_middleware(HeadersMiddleware)
    app.include_router(routes.router)
    client = TestClient(app)

    monkeypatch.setattr(routes, "tokens_enabled", lambda: True)
    monkeypatch.setattr(
        routes,
        "authenticate_token",
        lambda req, tok, enforce_http_method=False: {
            "id": 1,
            "username": "alice",
            "token_prefix": "dh_pat_abc",
            "mcp_allowed": True,
            "token_access_mode": "read_write",
            "permissions": ["permits.manage"],
        },
    )

    def _confirming_action(_args, _user):
        ask_first("danger", "Proceed?", button="Yes", danger=True)
        return {"ok": True}, None

    tool = AssistantTool(
        name="risky_tool",
        description="Needs confirmation",
        parameters={"type": "OBJECT", "properties": {}},
        permissions=("permits.manage",),
        changes_data=True,
        action=_confirming_action,
    )
    from app.ai_assistant import executor

    monkeypatch.setattr(protocol, "find_tool", lambda name: ("", tool) if name == "risky_tool" else None)
    monkeypatch.setattr(protocol, "check_tool_access", lambda name, user: None)
    monkeypatch.setattr(executor, "find_tool", lambda name: ("", tool) if name == "risky_tool" else None)
    monkeypatch.setattr(executor, "check_tool_access", lambda name, user: None)

    import hashlib
    seen = hashlib.sha256(json.dumps(["danger", "Proceed?", []]).encode()).hexdigest()[:16]
    resp = client.post(
        "/api/mcp",
        headers={
            "Authorization": "Bearer dh_pat_valid",
            HEADER: json.dumps({"danger": {"seen": seen}}),
        },
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "risky_tool", "arguments": {}}},
    )
    assert resp.status_code == 200
    result = resp.json()["result"]
    assert result["isError"] is True
    body = json.loads(result["content"][0]["text"])
    assert body["confirmation_required"] is True
    assert "seen" not in body["question"]


def _app_with_signed_in_token():
    from fastapi import FastAPI

    app = FastAPI()
    answer_refusals(app)
    app.include_router(routes.router)
    app.dependency_overrides[routes._require_mcp_user] = lambda: {"id": 1, "username": "alice", "permissions": []}
    return app


def test_others_are_answered_while_an_mcp_tool_runs(monkeypatch):
    app = _app_with_signed_in_token()
    tool_started, other_answered = threading.Event(), threading.Event()

    def slow_tool(_message, _user):
        tool_started.set()
        return {"answered_meanwhile": other_answered.wait(5)}

    monkeypatch.setattr(routes, "handle_jsonrpc_message", slow_tool)

    @app.get("/other")
    def other():
        other_answered.set()
        return {}

    # Entered, so that both requests share one event loop, as they do on the server.
    with TestClient(app) as client, ThreadPoolExecutor(1) as visitors:
        call = visitors.submit(client.post, "/api/mcp", json={})
        assert tool_started.wait(5)
        assert client.get("/other").status_code == 200
        assert call.result().json() == {"answered_meanwhile": True}


def test_only_so_many_mcp_calls_run_at_once(monkeypatch):
    client = TestClient(_app_with_signed_in_token(), raise_server_exceptions=False)
    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}

    monkeypatch.setattr(routes, "MCP_PLACES", Places(0, a_city=0))
    refused = client.post("/api/mcp", json=ping)
    assert refused.status_code == 429
    assert refused.headers["Retry-After"] == "5"

    # The place is given back, also after a call that failed.
    monkeypatch.setattr(routes, "MCP_PLACES", Places(1, a_city=1))
    with monkeypatch.context() as broken:
        broken.setattr(routes, "handle_jsonrpc_message", MagicMock(side_effect=RuntimeError))
        assert client.post("/api/mcp", json=ping).status_code == 500
    assert client.post("/api/mcp", json=ping).status_code == 200
    assert client.post("/api/mcp", json=ping).status_code == 200


def test_mcp_leaves_request_threads_for_everyone_else():
    assert routes.MCP_PLACES.a_city < routes.MCP_PLACES.total <= 10


def test_mcp_is_off_while_the_city_has_the_assistant_off(monkeypatch):
    from app.ai_assistant import access

    monkeypatch.setattr(routes, "tokens_enabled", lambda: True)
    monkeypatch.setattr(routes, "authenticate_token", lambda *_, **__: {"id": 1, "mcp_allowed": True})
    request = _make_request(headers={"Authorization": "Bearer dh_pat_secret"})
    monkeypatch.setattr(access, "is_module_enabled", lambda _module: True)
    assert routes._require_mcp_user(request)["id"] == 1
    monkeypatch.setattr(access, "is_module_enabled", lambda _module: False)
    with pytest.raises(Refusal) as refused:
        routes._require_mcp_user(request)
    assert refused.value.status_code == 403
