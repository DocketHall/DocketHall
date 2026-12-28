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

"""Tests for Personal Access Tokens (experimental gate, scoping, auth boundaries, lifecycle)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.auth import sessions, tokens
from app.auth.config import session_token_hash


def _make_request(method: str = "GET", path: str = "/api/me", headers: dict[str, str] | None = None) -> Request:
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


def test_generate_token_format_and_hash_only():
    raw, prefix, digest = tokens.generate_token()
    assert raw.startswith(tokens.TOKEN_PREFIX)
    assert prefix == raw[: tokens.TOKEN_DISPLAY_PREFIX_LEN]
    assert digest == session_token_hash(raw)
    assert raw not in digest
    assert raw != prefix


def test_extract_bearer_token_matches_only_pat_prefix():
    assert tokens.extract_bearer_token(_make_request()) is None
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "Basic abc"})) is None
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "Bearer other_tok"})) is None
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "Bearer dh_pat_abc123"})) == "dh_pat_abc123"
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "bearer dh_pat_xyz"})) == "dh_pat_xyz"


def test_intersect_permissions_never_escalates_or_returns_wildcard():
    # Admin user gets only concrete scopes requested, never '*'
    assert tokens.intersect_permissions(["*"], ["permits.manage", "agendas.view", "*"]) == [
        "agendas.view",
        "permits.manage",
    ]
    # Downgraded user loses revoked permissions immediately
    assert tokens.intersect_permissions(["agendas.view"], ["permits.manage", "agendas.view"]) == ["agendas.view"]
    # User with none of the token scopes gets empty list
    assert tokens.intersect_permissions(["complaints.log"], ["permits.manage"]) == []


def test_validate_token_scopes_rejects_empty_wildcard_and_unheld():
    user = {"permissions": ["agendas.view", "complaints.log", "tokens.use"]}
    with pytest.raises(HTTPException) as exc:
        tokens.validate_token_scopes(user, [])
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        tokens.validate_token_scopes(user, ["*"])
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        tokens.validate_token_scopes(user, ["tokens.use"])
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        tokens.validate_token_scopes(user, ["permits.manage"])
    assert exc.value.status_code == 400

    assert tokens.validate_token_scopes(user, ["complaints.log", "agendas.view", "agendas.view"]) == [
        "agendas.view",
        "complaints.log",
    ]


def test_user_may_use_tokens_requires_permission():
    assert tokens.user_may_use_tokens({"permissions": []}) is False
    assert tokens.user_may_use_tokens({"permissions": ["agendas.view"]}) is False
    assert tokens.user_may_use_tokens({"permissions": ["tokens.use"]}) is True
    assert tokens.user_may_use_tokens({"permissions": ["*"]}) is True


def test_authenticate_token_fails_closed_when_experimental_disabled(monkeypatch):
    monkeypatch.delenv("ENABLE_EXPERIMENTAL_FEATURES", raising=False)
    req = _make_request(headers={"Authorization": "Bearer dh_pat_secret"})
    assert tokens.authenticate_token(req, "dh_pat_secret") is None


def test_current_user_does_not_fallback_to_cookie_on_invalid_pat(monkeypatch):
    monkeypatch.delenv("ENABLE_EXPERIMENTAL_FEATURES", raising=False)
    req = _make_request(headers={"Authorization": "Bearer dh_pat_invalid", "Cookie": "cg_session=valid_cookie"})
    assert sessions.current_user(req) is None


def test_pat_refused_for_reauth_and_session_only_and_infra_admin():
    pat_user = {"id": 1, "username": "alice", "role": "admin", "permissions": ["*"], "auth_method": "pat"}
    req = _make_request()
    with pytest.raises(HTTPException) as exc:
        sessions.verify_recent_reauth_for_user(req, pat_user)
    assert exc.value.status_code == 403

    monkeypatch_current = MagicMock(return_value=pat_user)
    orig = sessions.current_user
    sessions.current_user = monkeypatch_current
    try:
        with pytest.raises(HTTPException) as exc:
            sessions.require_session_authenticated(req)
        assert exc.value.status_code == 403
        with pytest.raises(HTTPException) as exc:
            sessions.require_infra_admin(req)
        assert exc.value.status_code == 403
    finally:
        sessions.current_user = orig


def test_token_status():
    now = datetime.now(UTC)
    assert tokens.token_status({"revoked_at": now, "expires_at": now + timedelta(days=1)}, now) == "revoked"
    assert tokens.token_status({"revoked_at": None, "expires_at": now - timedelta(seconds=1)}, now) == "expired"
    assert tokens.token_status({"revoked_at": None, "expires_at": now + timedelta(days=1)}, now) == "active"


def _assert_staff_without_pat_refused(api_client, pool):
    from app.auth.passwords import hash_password

    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash, role, is_default_password, email_verified) "
            "VALUES ('staff_no_pat', %s, 'admin_staff', FALSE, TRUE)",
            (hash_password("StaffPass123!"),),
        )
    api_client.post("/api/logout")
    assert api_client.post("/api/login", json={"username": "staff_no_pat", "password": "StaffPass123!"}).status_code == 200
    assert api_client.get("/api/my-account/tokens").status_code == 403
    assert api_client.post(
        "/api/my-account/tokens",
        json={"name": "Nope", "scopes": ["agendas.view"], "access_mode": "read", "expires_in_days": 30},
    ).status_code == 403


@pytest.mark.db
def test_pat_lifecycle_and_enforcement(api_client, monkeypatch):
    from app.db import pool

    # Disabled by default -> 404
    monkeypatch.delenv("ENABLE_EXPERIMENTAL_FEATURES", raising=False)
    r = api_client.post("/api/login", json={"username": "admin", "password": "admin"})
    assert r.status_code == 200
    assert api_client.get("/api/my-account/tokens").status_code == 404

    # Enabled -> visible on /api/me and routes work for admin (holds '*')
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    me = api_client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["personal_access_tokens_enabled"] is True

    # User without tokens.use is refused on self-service list/create
    _assert_staff_without_pat_refused(api_client, pool)

    # Log back in as admin (holds '*')
    api_client.post("/api/logout")
    assert api_client.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200

    # Requires recent reauth to create (fresh login already has reauthenticated_at = now())
    created = api_client.post(
        "/api/my-account/tokens",
        json={
            "name": "MCP Read Only",
            "scopes": ["agendas.view", "complaints.log"],
            "access_mode": "read",
            "expires_in_days": 30,
        },
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    secret = payload["secret"]
    token_id = payload["token"]["id"]
    assert secret.startswith("dh_pat_")

    # Database stores only hash, never plaintext token
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT token_hash, token_prefix FROM personal_access_tokens WHERE id = %s",
            (token_id,),
        ).fetchone()
    assert row is not None
    assert row["token_hash"] == session_token_hash(secret)
    assert secret not in row["token_prefix"]

    # Log out cookie session and use PAT Bearer header
    api_client.post("/api/logout")
    auth_headers = {"Authorization": f"Bearer {secret}"}
    pat_me = api_client.get("/api/me", headers=auth_headers)
    assert pat_me.status_code == 200
    assert pat_me.json()["auth_method"] == "pat"
    assert sorted(pat_me.json()["permissions"]) == ["agendas.view", "complaints.log"]

    # Read-only PAT cannot mutate (POST/PUT/DELETE)
    assert api_client.post("/api/my-account/addresses", json={}, headers=auth_headers).status_code == 403
    # PAT cannot manage tokens or extend session
    assert api_client.get("/api/my-account/tokens", headers=auth_headers).status_code == 403
    assert api_client.post("/api/session/extend", headers=auth_headers).status_code == 403

    # Re-login as admin and verify admin token-management view lists & revokes the token
    assert api_client.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200
    # PAT cannot access admin token-management endpoints either
    assert api_client.get("/api/admin/tokens", headers=auth_headers).status_code == 403
    listed = api_client.get("/api/admin/tokens")
    assert listed.status_code == 200
    assert any(t["id"] == token_id and t["username"] == "admin" and "token_hash" not in t for t in listed.json()["tokens"])

    from app.ask_first import HEADER

    first_admin_revoke = api_client.delete(f"/api/admin/tokens/{token_id}")
    assert first_admin_revoke.status_code == 409
    q = first_admin_revoke.json()["question"]
    confirmed = api_client.delete(
        f"/api/admin/tokens/{token_id}",
        headers={HEADER: __import__("json").dumps({q["key"]: {"seen": q["seen"]}})},
    )
    assert confirmed.status_code == 200

    # Revoked PAT is rejected immediately
    api_client.post("/api/logout")
    assert api_client.get("/api/me", headers=auth_headers).status_code == 401
