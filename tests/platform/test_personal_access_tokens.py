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
from tests.support.accounts import make_user, token_browser


def _make_request(
    method: str = "GET",
    path: str = "/api/me",
    headers: dict[str, str] | None = None,
    client: tuple[str, int] | None = ("127.0.0.1", 12345),
) -> Request:
    raw_headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()]
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "query_string": b"",
        "headers": raw_headers,
        "client": client,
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
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "Bearer"})) is None
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "Basic dh_pat_abc123"})) is None
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "Bearer other_tok"})) is None
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "Bearer dh_pat_abc123"})) == "dh_pat_abc123"
    assert tokens.extract_bearer_token(_make_request(headers={"Authorization": "bearer dh_pat_xyz"})) == "dh_pat_xyz"


def test_known_permission_labels_skip_blank_wildcard_and_keep_catalog_labels(monkeypatch):
    monkeypatch.setattr(
        tokens,
        "_permissions_catalog_provider",
        lambda: [
            {"key": "", "label": "Blank"},
            {"key": "*", "label": "All"},
            {"key": "agendas.view", "label": "View Agendas"},
        ],
    )
    labels = tokens._all_known_permission_labels()
    assert "" not in labels
    assert "*" not in labels
    assert labels["agendas.view"] == "View Agendas"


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
    admin = {"permissions": ["*"]}
    with pytest.raises(HTTPException) as exc:
        tokens.validate_token_scopes(user, [])
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        tokens.validate_token_scopes(admin, ["*"])
    assert exc.value.status_code == 400
    assert "Wildcard" in exc.value.detail

    with pytest.raises(HTTPException) as exc:
        tokens.validate_token_scopes(user, ["tokens.use"])
    assert exc.value.status_code == 400
    assert "permission scope:" in exc.value.detail

    with pytest.raises(HTTPException) as exc:
        tokens.validate_token_scopes(user, ["permits.manage", "users.manage"])
    assert exc.value.status_code == 400
    assert "permission scopes:" in exc.value.detail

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
    assert tokens.token_status({"revoked_at": None, "expires_at": now}, now) == "expired"
    assert tokens.token_status({"revoked_at": None, "expires_at": now - timedelta(seconds=1)}, now) == "expired"
    assert tokens.token_status({"revoked_at": None, "expires_at": now + timedelta(days=1)}, now) == "active"


def test_platform_support_cannot_manage_personal_access_tokens():
    from app.auth.token_routes import _own_local_account

    with pytest.raises(HTTPException) as exc:
        _own_local_account({"id": 1, "is_platform_support": True})
    assert exc.value.status_code == 400
    assert _own_local_account({"id": 42, "is_platform_support": False}) == 42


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

    from app.saving.ask_first import HEADER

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


def _seed_pat_user_pair(conn):
    from app.auth.passwords import hash_password

    alice_id = conn.execute(
        "INSERT INTO users (username, password_hash, role, permissions, is_default_password, email_verified) "
        "VALUES ('alice_pat', %s, 'admin_staff', '[\"tokens.use\", \"agendas.view\"]'::jsonb, FALSE, TRUE) RETURNING id",
        (hash_password("AlicePass123!"),),
    ).fetchone()["id"]
    bob_id = conn.execute(
        "INSERT INTO users (username, password_hash, role, permissions, is_default_password, email_verified) "
        "VALUES ('bob_pat', %s, 'admin_staff', '[\"tokens.use\", \"agendas.view\"]'::jsonb, FALSE, TRUE) RETURNING id",
        (hash_password("BobPass123!"),),
    ).fetchone()["id"]
    alice = {"id": alice_id, "username": "alice_pat"}
    bob = {"id": bob_id, "username": "bob_pat"}

    a1, _ = tokens.create_token(conn, alice, name="A1", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
    a2, _ = tokens.create_token(conn, alice, name="A2", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
    a_rev, _ = tokens.create_token(conn, alice, name="ARev", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
    a_exp, _ = tokens.create_token(conn, alice, name="AExp", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
    b1, _ = tokens.create_token(conn, bob, name="B1", scopes=["agendas.view"], access_mode="read", expires_in_days=30)

    old_revoked_at = datetime.now(UTC) - timedelta(days=2)
    conn.execute("UPDATE personal_access_tokens SET revoked_at = %s WHERE id = %s", (old_revoked_at, a_rev["id"]))
    conn.execute("UPDATE personal_access_tokens SET expires_at = now() - interval '1 hour' WHERE id = %s", (a_exp["id"],))
    return alice, bob, a1, a2, a_rev, a_exp, b1, old_revoked_at


@pytest.mark.db
def test_token_queries_scoping_and_revocation(api_client, monkeypatch):
    from app.db import pool

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    with pool.connection() as conn:
        alice, bob, a1, a2, a_rev, a_exp, b1, _ = _seed_pat_user_pair(conn)
        alice_id, bob_id = alice["id"], bob["id"]

        # list_tokens / find_token_with_user / find_active_token_for_user / count_active_tokens isolation
        assert {t["id"] for t in tokens.list_tokens(conn, alice_id)} == {a1["id"], a2["id"], a_rev["id"], a_exp["id"]}
        assert tokens.find_token_with_user(conn, b1["id"])["id"] == b1["id"]
        assert tokens.find_token_with_user(conn, 999999) is None
        assert tokens.find_active_token_for_user(conn, alice_id, a2["id"])["id"] == a2["id"]
        assert tokens.find_active_token_for_user(conn, alice_id, b1["id"]) is None
        assert tokens.count_active_tokens(conn, alice_id) == 2

        # admin_revoke_token affects only the targeted active token
        assert tokens.admin_revoke_token(conn, a_rev["id"]) is None
        assert tokens.admin_revoke_token(conn, a2["id"])["id"] == a2["id"]
        assert tokens.count_active_tokens(conn, alice_id) == 1
        assert tokens.count_active_tokens(conn, bob_id) == 1

        # revoke_token affects only the caller's targeted unrevoked token
        assert tokens.revoke_token(conn, alice_id, a_rev["id"]) is None
        assert tokens.revoke_token(conn, alice_id, b1["id"]) is None
        assert tokens.count_active_tokens(conn, bob_id) == 1

    # _touch_last_used updates only the targeted token (runs on its own connection)
    tokens._touch_last_used(a1["id"], "10.0.0.1")
    with pool.connection() as conn:
        row_a1 = conn.execute("SELECT last_used_at, last_used_ip FROM personal_access_tokens WHERE id = %s", (a1["id"],)).fetchone()
        row_b1 = conn.execute("SELECT last_used_at FROM personal_access_tokens WHERE id = %s", (b1["id"],)).fetchone()
        assert row_a1["last_used_at"] is not None and row_a1["last_used_ip"] == "10.0.0.1"
        assert row_b1["last_used_at"] is None


@pytest.mark.db
def test_token_self_service_revoke_and_limits(api_client, monkeypatch):
    import json

    from app.saving.ask_first import HEADER
    from app.db import pool

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    with pool.connection() as conn:
        alice, bob, a1, a2, a_rev, a_exp, _b1, old_revoked_at = _seed_pat_user_pair(conn)
        alice_id, bob_id = alice["id"], bob["id"]
        tokens.admin_revoke_token(conn, a2["id"])

    # Self-service DELETE skips ask_first for an already-revoked token, asks for an active one
    assert api_client.post("/api/login", json={"username": "alice_pat", "password": "AlicePass123!"}).status_code == 200
    assert api_client.delete(f"/api/my-account/tokens/{a_rev['id']}").status_code == 200
    ask = api_client.delete(f"/api/my-account/tokens/{a1['id']}")
    assert ask.status_code == 409
    q = ask.json()["question"]
    assert api_client.delete(
        f"/api/my-account/tokens/{a1['id']}",
        headers={HEADER: json.dumps({q["key"]: {"seen": q["seen"]}})},
    ).status_code == 200
    with pool.connection() as conn:
        assert tokens.count_active_tokens(conn, alice_id) == 0
        assert tokens.count_active_tokens(conn, bob_id) == 1

    # revoke-all returns immediately with 0 when none are active
    empty_revoke = api_client.post("/api/my-account/tokens/revoke-all")
    assert empty_revoke.status_code == 200 and empty_revoke.json() == {"ok": True, "revoked": 0}

    # Re-create an active token for Alice, verify revoke-all leaves expired, already-revoked, and Bob's untouched
    with pool.connection() as conn:
        tokens.create_token(conn, alice, name="A3", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
    ask_all = api_client.post("/api/my-account/tokens/revoke-all")
    assert ask_all.status_code == 409
    q_all = ask_all.json()["question"]
    done_all = api_client.post(
        "/api/my-account/tokens/revoke-all",
        headers={HEADER: json.dumps({q_all["key"]: {"seen": q_all["seen"]}})},
    )
    assert done_all.status_code == 200 and done_all.json() == {"ok": True, "revoked": 1}
    with pool.connection() as conn:
        assert tokens.count_active_tokens(conn, bob_id) == 1
        assert conn.execute("SELECT revoked_at FROM personal_access_tokens WHERE id = %s", (a_exp["id"],)).fetchone()["revoked_at"] is None
        assert conn.execute("SELECT revoked_at FROM personal_access_tokens WHERE id = %s", (a_rev["id"],)).fetchone()["revoked_at"] == old_revoked_at

        # Enforces MAX_ACTIVE_TOKENS_PER_USER exactly at the limit
        for i in range(tokens.MAX_ACTIVE_TOKENS_PER_USER):
            tokens.create_token(conn, alice, name=f"Cap{i}", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
        with pytest.raises(HTTPException) as exc:
            tokens.create_token(conn, alice, name="Over", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
        assert exc.value.status_code == 409


@pytest.mark.db
def test_authenticate_token_checks_account_state_and_throttles_last_used(api_client, monkeypatch):
    from app.auth.passwords import hash_password
    from app.db import pool

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    with pool.connection() as conn:
        uid = conn.execute(
            "INSERT INTO users (username, password_hash, role, permissions, is_default_password, email_verified) "
            "VALUES ('carol_pat', %s, 'admin_staff', '[\"tokens.use\", \"agendas.view\"]'::jsonb, FALSE, TRUE) RETURNING id",
            (hash_password("CarolPass123!"),),
        ).fetchone()["id"]
        carol = {"id": uid, "username": "carol_pat"}
        tok, raw = tokens.create_token(conn, carol, name="C1", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
        exp_tok, exp_raw = tokens.create_token(conn, carol, name="CExp", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
        conn.execute("UPDATE personal_access_tokens SET expires_at = now() - interval '1 hour' WHERE id = %s", (exp_tok["id"],))

    req = _make_request("GET", "/api/me", {"Authorization": f"Bearer {raw}"})
    assert tokens.authenticate_token(req, "dh_pat_wrong") is None
    assert tokens.authenticate_token(req, exp_raw) is None

    # First use records client IP; missing request.client records empty string instead of crashing
    assert tokens.authenticate_token(req, raw) is not None
    with pool.connection() as conn:
        assert conn.execute("SELECT last_used_ip FROM personal_access_tokens WHERE id = %s", (tok["id"],)).fetchone()["last_used_ip"] == "127.0.0.1"
        conn.execute("UPDATE personal_access_tokens SET last_used_at = NULL, last_used_ip = 'stale' WHERE id = %s", (tok["id"],))
    no_client_req = _make_request("GET", "/api/me", {"Authorization": f"Bearer {raw}"}, client=None)
    assert tokens.authenticate_token(no_client_req, raw) is not None
    with pool.connection() as conn:
        assert conn.execute("SELECT last_used_ip FROM personal_access_tokens WHERE id = %s", (tok["id"],)).fetchone()["last_used_ip"] == ""

    # Within 1 minute (and at the exact 1-minute boundary), last_used_ip is NOT rewritten
    fixed_now = datetime.now(UTC)
    with pool.connection() as conn:
        conn.execute(
            "UPDATE personal_access_tokens SET last_used_at = %s, last_used_ip = '10.1.1.1' WHERE id = %s",
            (fixed_now - timedelta(minutes=1), tok["id"]),
        )
    monkeypatch.setattr(
        tokens,
        "datetime",
        type("FrozenDateTime", (datetime,), {"now": classmethod(lambda cls, tz=None: fixed_now)}),
    )
    assert tokens.authenticate_token(req, raw) is not None
    with pool.connection() as conn:
        assert conn.execute("SELECT last_used_ip FROM personal_access_tokens WHERE id = %s", (tok["id"],)).fetchone()["last_used_ip"] == "10.1.1.1"
    monkeypatch.undo()
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")

    # Default password requires changing password before PAT works
    with pool.connection() as conn:
        conn.execute("UPDATE users SET is_default_password = TRUE WHERE id = %s", (uid,))
    with pytest.raises(HTTPException) as exc:
        tokens.authenticate_token(req, raw)
    assert exc.value.status_code == 403

    # Losing tokens.use revokes access immediately
    with pool.connection() as conn:
        conn.execute("UPDATE users SET is_default_password = FALSE, permissions = '[\"agendas.view\"]'::jsonb WHERE id = %s", (uid,))
    assert tokens.authenticate_token(req, raw) is None

    # Deactivated user is rejected immediately
    with pool.connection() as conn:
        conn.execute("UPDATE users SET permissions = '[\"tokens.use\", \"agendas.view\"]'::jsonb, is_active = FALSE WHERE id = %s", (uid,))
    assert tokens.authenticate_token(req, raw) is None


@pytest.mark.db
def test_admin_pat_cannot_bypass_scopes_or_session_only_routes(api_client, monkeypatch):
    from app.db import pool

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    assert api_client.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200
    admin_id = api_client.get("/api/me").json()["id"]
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO user_addresses (user_id, label, line1, city, state, zip_code, connection) "
            "VALUES (%s, 'Home', '123 Main St', 'Test', 'MN', '55000', 'owner')",
            (admin_id,),
        )
        conn.execute("UPDATE users SET phone = '555-0100' WHERE id = %s", (admin_id,))
        _read_tok, read_raw = tokens.create_token(
            conn, {"id": admin_id, "username": "admin"}, name="Read Scoped", scopes=["agendas.view"], access_mode="read", expires_in_days=30,
        )
        _rw_tok, rw_raw = tokens.create_token(
            conn, {"id": admin_id, "username": "admin"}, name="RW Scoped", scopes=["agendas.view"], access_mode="read_write", expires_in_days=30,
        )

    api_client.post("/api/logout")
    read_headers = {"Authorization": f"Bearer {read_raw}"}
    rw_headers = {"Authorization": f"Bearer {rw_raw}"}

    # /api/me works for PAT identity check without exposing saved contact details
    pat_me = api_client.get("/api/me", headers=read_headers)
    assert pat_me.status_code == 200
    assert pat_me.json().get("addresses", []) == []
    assert pat_me.json().get("phone", "") == ""

    # Admin-only endpoints reject scoped admin PATs (both read and read_write)
    for hdrs in (read_headers, rw_headers):
        assert api_client.get("/api/users", headers=hdrs).status_code == 403
        assert api_client.get("/api/audit", headers=hdrs).status_code == 403
        assert api_client.get("/api/my-account/summary", headers=hdrs).status_code == 403
        assert api_client.put("/api/my-account/profile", json={"first_name": "X"}, headers=hdrs).status_code == 403
        assert api_client.post("/api/my-account/addresses", json={}, headers=hdrs).status_code == 403
        assert api_client.post(
            "/api/change-password",
            json={"current_password": "admin", "new_password": "NewStrongPassword!9"},
            headers=hdrs,
        ).status_code == 403
    assert api_client.patch("/api/modules/admin/agendas", json={"enabled": False}, headers=rw_headers).status_code == 403
    assert api_client.post("/api/auth/totp/setup", headers=rw_headers).status_code == 403


@pytest.mark.db
def test_pat_revoked_on_password_and_account_security_events(api_client, monkeypatch):
    from app.auth.passwords import hash_password
    from app.db import pool

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    with pool.connection() as conn:
        uid = conn.execute(
            "INSERT INTO users (username, password_hash, role, permissions, email, is_default_password, email_verified) "
            "VALUES ('eve_pat', %s, 'admin_staff', '[\"tokens.use\", \"agendas.view\"]'::jsonb, 'eve@example.com', FALSE, TRUE) RETURNING id",
            (hash_password("EvePass123!"),),
        ).fetchone()["id"]
        eve = {"id": uid, "username": "eve_pat"}
        t1, _ = tokens.create_token(conn, eve, name="T1", scopes=["agendas.view"], access_mode="read", expires_in_days=30)

    # Password change revokes active PATs
    assert api_client.post("/api/login", json={"username": "eve_pat", "password": "EvePass123!"}).status_code == 200
    assert api_client.post(
        "/api/change-password",
        json={"current_password": "EvePass123!", "new_password": "EveNewPass456!"},
    ).status_code == 200
    with pool.connection() as conn:
        assert tokens.count_active_tokens(conn, uid) == 0
        assert conn.execute("SELECT revoked_at FROM personal_access_tokens WHERE id = %s", (t1["id"],)).fetchone()["revoked_at"] is not None
        tokens.create_token(conn, eve, name="T2", scopes=["agendas.view"], access_mode="read", expires_in_days=30)

    # Admin reset-password revokes active PATs
    api_client.post("/api/logout")
    assert api_client.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200
    assert api_client.post(f"/api/users/{uid}/reset-password").status_code == 200
    with pool.connection() as conn:
        assert tokens.count_active_tokens(conn, uid) == 0
        tokens.create_token(conn, eve, name="T3", scopes=["agendas.view"], access_mode="read", expires_in_days=30)

    # Admin disabling user revokes active PATs
    assert api_client.patch(f"/api/users/{uid}", json={"is_active": False}).status_code == 200
    with pool.connection() as conn:
        assert tokens.count_active_tokens(conn, uid) == 0


@pytest.mark.db
def test_pat_revoked_on_self_service_reset_and_totp_enable(api_client, monkeypatch):
    import secrets
    from datetime import UTC, datetime

    from app.auth import passwords as auth_passwords, two_factor as auth_two_factor
    from app.auth.config import session_token_hash
    from app.db import pool

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    with pool.connection() as conn:
        uid = conn.execute(
            "INSERT INTO users (username, password_hash, role, permissions, email, is_default_password, email_verified) "
            "VALUES ('grace_pat', %s, 'admin_staff', '[\"tokens.use\", \"agendas.view\"]'::jsonb, 'grace@example.com', FALSE, TRUE) RETURNING id",
            (auth_passwords.hash_password("GracePass123!"),),
        ).fetchone()["id"]
        tokens.create_token(conn, {"id": uid, "username": "grace_pat"}, name="Reset PAT", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
        raw_reset = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO password_reset_tokens (user_id, token_hash, email, expires_at) "
            "VALUES (%s, %s, 'grace@example.com', now() + interval '30 minutes')",
            (uid, session_token_hash(raw_reset)),
        )

    reset = api_client.post("/api/password-reset/confirm", json={"token": raw_reset, "new_password": "GraceNewPass456!"})
    assert reset.status_code == 200, reset.text
    with pool.connection() as conn:
        assert tokens.count_active_tokens(conn, uid) == 0

    # Enabling TOTP 2FA revokes active PATs on the account
    assert api_client.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200
    admin_id = api_client.get("/api/me").json()["id"]
    with pool.connection() as conn:
        tokens.create_token(conn, {"id": admin_id, "username": "admin"}, name="Totp PAT", scopes=["agendas.view"], access_mode="read", expires_in_days=30)
        assert tokens.count_active_tokens(conn, admin_id) >= 1

    setup = api_client.post("/api/auth/totp/setup")
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    code = auth_two_factor._totp_code(secret, int(datetime.now(UTC).timestamp()) // 30)
    enabled = api_client.post("/api/auth/totp/enable", json={"code": code, "password": "admin"})
    assert enabled.status_code == 200, enabled.text
    with pool.connection() as conn:
        assert tokens.count_active_tokens(conn, admin_id) == 0


@pytest.mark.db
def test_admin_pat_cannot_override_finalized_agendas_or_residency_verification(api_client, monkeypatch):
    from app.ai_assistant.catalog import all_tools, check_tool_access
    from app.auth.sessions import can_manage_infra
    from app.db import pool
    from tests.support.agendas import HELD, finalize, make_agenda
    from tests.support.pdf_files import small_pdf
    from tests.support.questions import agree

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    assert api_client.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200
    admin_id = api_client.get("/api/me").json()["id"]

    # can_manage_infra and admin_only assistant tools reject admin PATs
    assert can_manage_infra({"id": admin_id, "role": "admin", "auth_method": "pat"}) is False
    admin_tool = next(t for t in all_tools() if t.admin_only)
    assert check_tool_access(admin_tool.name, {"id": admin_id, "role": "admin", "permissions": ["*"], "auth_method": "pat"}) is not None

    # Create a saved address for residency verification checks
    with pool.connection() as conn:
        addr_id = conn.execute(
            "INSERT INTO user_addresses (user_id, label, line1, city, state, zip_code, connection) "
            "VALUES (%s, 'VerifyHome', '456 Oak St', 'Test', 'MN', '55000', 'owner') RETURNING id",
            (admin_id,),
        ).fetchone()["id"]
        _tok, rw_raw = tokens.create_token(
            conn, {"id": admin_id, "username": "admin"}, name="Agenda RW",
            scopes=["agendas.manage"], access_mode="read_write", expires_in_days=30,
        )

    # Create, finalize, and approve minutes for an agenda as the session admin
    agenda = make_agenda(api_client, "PAT Finality Guard", meeting_date=HELD)
    aid = agenda["id"]
    finalize(api_client, aid)
    minutes_ok = agree(api_client, "PATCH", f"/api/agendas/{aid}", json={"minutes_status": "approved", "minutes_notes": "Approved text."})
    assert minutes_ok.status_code == 200, minutes_ok.text

    api_client.post("/api/logout")
    rw_headers = {"Authorization": f"Bearer {rw_raw}"}

    # Residency verification routes reject PATs
    assert api_client.post(f"/api/my-account/addresses/{addr_id}/verification", headers=rw_headers).status_code == 403
    assert api_client.delete(f"/api/my-account/addresses/{addr_id}/verification", headers=rw_headers).status_code == 403

    # Scoped admin PAT cannot perform admin-only finalized agenda / approved minutes overrides
    assert api_client.delete(f"/api/agendas/{aid}", headers=rw_headers).status_code == 403
    reopen = api_client.patch(f"/api/agendas/{aid}", json={"status": ""}, headers=rw_headers)
    assert reopen.status_code == 403 and "off the website" in reopen.json()["detail"].lower()
    assert api_client.patch(f"/api/agendas/{aid}", json={"minutes_notes": "Tampered"}, headers=rw_headers).status_code == 403
    replace_pdf = api_client.post(
        f"/api/agendas/{aid}/packet-pdf",
        headers=rw_headers,
        files={"file": ("override.pdf", small_pdf(), "application/pdf")},
    )
    assert replace_pdf.status_code == 409 and "administrator" in replace_pdf.json()["detail"].lower()


@pytest.mark.db
def test_pat_forwarded_ip_and_audit_note(api_client, monkeypatch):
    from app.audit import record_event
    from app.auth.passwords import hash_password
    from app.db import pool
    from tests.support.agendas import make_agenda

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    with pool.connection() as conn:
        uid = conn.execute(
            "INSERT INTO users (username, password_hash, role, permissions, is_default_password, email_verified) "
            "VALUES ('frank_pat', %s, 'admin_staff', '[\"tokens.use\", \"agendas.manage\"]'::jsonb, FALSE, TRUE) RETURNING id",
            (hash_password("FrankPass123!"),),
        ).fetchone()["id"]
        frank = {"id": uid, "username": "frank_pat"}
        tok, raw = tokens.create_token(
            conn, frank, name="Valid", scopes=["agendas.manage"], access_mode="read_write",
            expires_in_days=7,
        )

    # Behind trusted loopback proxy, X-Forwarded-For is recorded as last_used_ip
    fwd_req = _make_request("GET", "/api/me", {"Authorization": f"Bearer {raw}", "X-Forwarded-For": "203.0.113.42"})
    assert tokens.authenticate_token(fwd_req, raw) is not None
    with pool.connection() as conn:
        assert conn.execute("SELECT last_used_ip FROM personal_access_tokens WHERE id = %s", (tok["id"],)).fetchone()["last_used_ip"] == "203.0.113.42"

    # Without the app's own way to find it, the address of the connection counts, if there is one
    with monkeypatch.context() as alone:
        alone.setattr(tokens, "_client_ip_provider", None)
        for client, address in ((("198.51.100.7", 12345), "198.51.100.7"), (None, "")):
            with pool.connection() as conn:
                conn.execute("UPDATE personal_access_tokens SET last_used_at = NULL WHERE id = %s", (tok["id"],))
            assert tokens.authenticate_token(_make_request(client=client), raw) is not None
            with pool.connection() as conn:
                row = conn.execute("SELECT last_used_ip FROM personal_access_tokens WHERE id = %s", (tok["id"],)).fetchone()
            assert row["last_used_ip"] == address

    # What a request with the token does carries its prefix in the audit log. What happens outside a request does not.
    api_client.post("/api/logout")
    monkeypatch.setitem(api_client.headers, "Authorization", f"Bearer {raw}")
    make_agenda(api_client)
    record_event("system", "agenda.created", "agendas", "1", "Outside a request")
    with pool.connection() as conn:
        summaries = [row["summary"] for row in conn.execute(
            "SELECT summary FROM core_audit_log WHERE action = 'agenda.created' ORDER BY id"
        ).fetchall()]
    assert len(summaries) == 2
    assert summaries[0].endswith(f" [PAT {tok['token_prefix']}…]")
    assert summaries[1] == "Outside a request"


@pytest.mark.db
@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/api/my-account/tokens"), ("POST", "/api/my-account/tokens"), ("DELETE", "/api/my-account/tokens/1"),
    ("POST", "/api/my-account/tokens/revoke-all"), ("GET", "/api/admin/tokens"), ("DELETE", "/api/admin/tokens/1"),
])
def test_nothing_is_done_with_tokens_while_they_are_switched_off(admin_client, monkeypatch, method, path):
    monkeypatch.delenv("ENABLE_EXPERIMENTAL_FEATURES", raising=False)
    refused = admin_client.request(method, path, json={"name": "t", "scopes": ["agendas.view"]} if method == "POST" else None)
    assert (refused.status_code, refused.json()["detail"]) == (404, "Personal access tokens are disabled on this server.")


def test_a_token_lasts_ninety_days_unless_another_time_is_chosen(api_client, monkeypatch):
    from app.db import pool

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    assert api_client.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200
    made = api_client.post("/api/my-account/tokens", json={"name": "Script", "scopes": ["agendas.view"], "access_mode": "read"})
    assert made.status_code == 201, made.text
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT round(extract(epoch FROM expires_at - now()) / 86400) AS days FROM personal_access_tokens WHERE id = %s", (made.json()["token"]["id"],),
        ).fetchone()
    assert row["days"] == 90


def test_a_read_only_token_reads_but_changes_nothing(api_client, monkeypatch):
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    reads, writes = (token_browser(make_user("admin_staff"), "agendas.view", "agendas.manage", access_mode=mode) for mode in ("read", "read_write"))
    todo = {"json": {"title": "Fix the sign"}}
    assert reads.get("/api/agendas/backlog").status_code == 200
    refused = reads.post("/api/agendas/backlog", **todo)
    assert (refused.status_code, refused.json()["detail"]) == (403, "This personal access token is read-only.")
    assert writes.post("/api/agendas/backlog", **todo).status_code == 201
