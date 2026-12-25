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

"""Password and two factor."""

from __future__ import annotations

import secrets
import uuid

import pytest

SUPPORT = {"username": "support@host.example", "password": "Host-Support-Passw0rd"}

@pytest.fixture()
def support_client(anon_client, monkeypatch):
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", SUPPORT["username"])
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", SUPPORT["password"])
    res = anon_client.post("/api/login", json=SUPPORT)
    assert res.status_code == 200, res.text
    return anon_client

@pytest.fixture()
def db(api_client):
    from app.db import pool

    def run(query, params=()):
        with pool.connection() as conn:
            cur = conn.execute(query, params)
            return cur.fetchall() if cur.description else None

    return run

def _new_user(admin, **fields):
    email = f"staff_{uuid.uuid4().hex[:8]}@example.com"
    res = admin.post("/api/users", json={"email": email, "username": email, "role": "non_admin_staff", **fields})
    assert res.status_code in (200, 201), res.text
    listed = admin.get("/api/users").json()
    return next(u for u in listed if u["email"] == email)

def _reset_link(db, user_id, email):
    from app.auth.config import session_token_hash

    token = secrets.token_urlsafe(32)
    db(
        "INSERT INTO password_reset_tokens (token_hash, user_id, email, expires_at) "
        "VALUES (%s, %s, %s, now() + interval '1 hour')",
        (session_token_hash(token), user_id, email),
    )
    return token


def test_extending_a_support_session_does_not_count_as_confirming_the_password(support_client, monkeypatch):
    from app.auth import config as auth_config, platform_support as auth_platform_support

    assert support_client.put("/api/backup/policy", json={}).status_code == 200
    token = support_client.cookies.get(auth_config.SESSION_COOKIE)
    old = auth_platform_support.platform_token_auth_time(token) - 3600
    stale = auth_platform_support.issue_platform_token(auth_time=old)
    support_client.cookies.clear()
    support_client.cookies.set(auth_config.SESSION_COOKIE, stale)
    assert support_client.put("/api/backup/policy", json={}).status_code in (401, 403)

    res = support_client.post("/api/session/extend")
    assert res.status_code == 200, res.text
    extended = res.cookies.get(auth_config.SESSION_COOKIE)
    assert auth_platform_support.platform_token_auth_time(extended) == old
    support_client.cookies.clear()
    support_client.cookies.set(auth_config.SESSION_COOKIE, extended)
    assert support_client.put("/api/backup/policy", json={}).status_code in (401, 403)
    support_client.cookies.clear()
    support_client.cookies.set(auth_config.SESSION_COOKIE, stale)
    assert support_client.get("/api/me").status_code == 401


def test_support_session_time_cannot_be_edited(support_client):
    from app.auth import config as auth_config

    parts = support_client.cookies.get(auth_config.SESSION_COOKIE).split(".")
    parts[3] = str(int(parts[3]) + 5)
    support_client.cookies.clear()
    support_client.cookies.set(auth_config.SESSION_COOKIE, ".".join(parts))
    assert support_client.get("/api/me").status_code == 401


def test_me_reports_who_may_manage_infrastructure(admin_client, applicant_client, support_client):
    # The support_client fixture turns managed hosting on.
    assert support_client.get("/api/me").json()["can_manage_infra"] is True
    assert admin_client.get("/api/me").json()["can_manage_infra"] is False
    assert applicant_client.get("/api/me").json()["can_manage_infra"] is False


def test_self_hosted_admin_may_manage_infrastructure(admin_client):
    assert admin_client.get("/api/me").json()["can_manage_infra"] is True


def test_non_ascii_login_is_refused_normally(anon_client, monkeypatch):
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", SUPPORT["username"])
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", SUPPORT["password"])
    for creds in ({"username": "josé", "password": "x"}, {"username": SUPPORT["username"], "password": "contraseña"}):
        assert anon_client.post("/api/login", json=creds).status_code == 401


def test_reset_link_stops_working_when_the_email_changes(admin_client, anon_client, db):
    user = _new_user(admin_client)
    token = _reset_link(db, user["id"], user["email"])
    db("UPDATE users SET email = %s WHERE id = %s", (f"new_{user['email']}", user["id"]))
    res = anon_client.post(
        "/api/password-reset/confirm", json={"token": token, "new_password": "Correct-Horse-Battery-9"}
    )
    assert res.status_code == 400 and "changed" in res.json()["detail"]


def test_changing_an_email_removes_unused_reset_links(admin_client, db):
    user = _new_user(admin_client)
    _reset_link(db, user["id"], user["email"])
    res = admin_client.patch(f"/api/users/{user['id']}", json={"email": f"new_{user['email']}"})
    assert res.status_code == 200, res.text
    assert db("SELECT count(*) FROM password_reset_tokens WHERE user_id = %s", (user["id"],))[0][0] == 0


def test_confirming_the_password_unlocks_user_management_for_a_stale_session(admin_client, db):
    user = _new_user(admin_client)
    db("UPDATE sessions SET reauthenticated_at = now() - interval '2 days'")
    blocked = admin_client.patch(f"/api/users/{user['id']}", json={"is_active": False})
    assert blocked.status_code in (401, 403)
    assert admin_client.post("/api/reauth", json={"password": "wrong"}).status_code in (400, 401, 403)
    assert admin_client.patch(f"/api/users/{user['id']}", json={"is_active": False}).status_code == blocked.status_code
    assert admin_client.post("/api/reauth", json={"password": "admin"}).status_code == 200
    done = admin_client.patch(f"/api/users/{user['id']}", json={"is_active": False})
    assert done.status_code == 200, done.text


def test_two_factor_setup_offers_a_qr_code_and_the_list_shows_who_uses_it(admin_client):
    res = admin_client.post("/api/auth/totp/setup")
    assert res.status_code == 200, res.text
    assert "<svg" in res.json()["qr_svg"] and res.json()["secret"]
    assert all(u["totp_enabled"] is False for u in admin_client.get("/api/users").json())


def test_on_a_shared_server_only_the_main_citys_administrators_may_manage_infrastructure(monkeypatch):
    from app.auth.sessions import can_manage_infra
    from app.tenancy import tenant_context

    monkeypatch.setenv("MULTI_TENANT", "true")
    monkeypatch.delenv("MANAGED_HOSTING", raising=False)
    admin = {"role": "admin"}
    with tenant_context("default", "public"):
        assert can_manage_infra(admin) is True
    with tenant_context("oakridge", "tenant_oakridge"):
        assert can_manage_infra(admin) is False
        assert can_manage_infra({**admin, "is_platform_support": True}) is True
