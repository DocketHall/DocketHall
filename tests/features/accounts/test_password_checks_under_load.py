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

"""Checking a password is slow on purpose, so nothing waits for it, and what happened meanwhile still counts."""

import base64
import secrets
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest

from tests.support.accounts import PASSWORD, browser, make_user, sign_in, user_field
from tests.support.connections import holds_a_connection
from tests.support.payments import ok, sql

NEW = "Another-Long-Secret-7"


@pytest.fixture()
def while_hashing(monkeypatch):
    """Notes whether each slow step held a database connection. `during` runs in the middle of each one."""
    from app.sign_in import attempts, password_routes, registration, session_routes

    steps = SimpleNamespace(held=[], during=lambda: None)

    def slow(real):
        def step(*args):
            steps.held.append(holds_a_connection())
            steps.during()
            return real(*args)
        return step

    for module, name in (
        (session_routes, "verify_password"), (attempts, "verify_password"),
        (registration, "hash_password"), (password_routes, "hash_password"),
    ):
        monkeypatch.setattr(module, name, slow(getattr(module, name)))
    return steps


def _reset(user):
    from app.auth.session_queries import new_reset_token
    from app.db import pool

    with pool.connection() as conn:
        return new_reset_token(conn, user["id"], user["email"], timedelta(minutes=5))


@pytest.mark.parametrize("action", ["sign in", "unknown name", "register", "confirm", "change", "reset"])
def test_no_connection_is_held_while_a_password_is_hashed(api_client, while_hashing, action):
    user = make_user()
    client = sign_in(user["username"])
    token = _reset(user)
    while_hashing.held.clear()
    path, body, status = {
        "sign in": ("/api/login", {"username": user["username"], "password": PASSWORD}, 200),
        "unknown name": ("/api/login", {"username": "nobody", "password": PASSWORD}, 401),
        "register": ("/api/register", {"first_name": "Pat", "username": "new_person", "password": PASSWORD}, 201),
        "confirm": ("/api/reauth", {"password": PASSWORD}, 200),
        "change": ("/api/change-password", {"current_password": PASSWORD, "new_password": NEW}, 200),
        "reset": ("/api/password-reset/confirm", {"token": token, "new_password": NEW}, 200),
    }[action]
    ok(client.post(path, json=body), status)
    assert while_hashing.held and not any(while_hashing.held)


@pytest.mark.parametrize(("path", "body"), [
    ("/api/login", {"password": PASSWORD}),
    ("/api/reauth", {"password": PASSWORD}),
    ("/api/change-password", {"current_password": PASSWORD, "new_password": NEW}),
])
@pytest.mark.parametrize("meanwhile", ["is_active = FALSE", "password_hash = 'changed'"])
def test_an_account_disabled_or_changed_during_the_check_is_refused(api_client, while_hashing, path, body, meanwhile):
    user = make_user()
    client = browser() if path == "/api/login" else sign_in(user["username"])
    if path == "/api/login":
        body = {**body, "username": user["username"]}
    while_hashing.during = lambda: sql(f"UPDATE users SET {meanwhile} WHERE id = %s", user["id"])
    assert client.post(path, json=body).status_code in (400, 401)
    if path == "/api/login":
        assert sql("SELECT count(*) FROM sessions WHERE user_id = %s", user["id"])[0] == 0
    if "password_hash" in meanwhile:
        assert user_field(user["id"], "password_hash") == "changed"


def test_a_link_used_during_the_check_cannot_be_used_again(api_client, while_hashing):
    user = make_user()
    token = _reset(user)
    while_hashing.during = lambda: sql("UPDATE password_reset_tokens SET used_at = now()")
    assert browser().post("/api/password-reset/confirm", json={"token": token, "new_password": NEW}).status_code == 400
    assert user_field(user["id"], "password_hash") == user["password_hash"]


def test_a_code_used_during_the_check_cannot_be_used_again(api_client, while_hashing):
    from app.credentials import crypto
    from app.auth import two_factor

    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    user = make_user("admin", totp_secret=crypto.encrypt_secret(secret), totp_enabled=True)
    step = int(time.time()) // 30
    while_hashing.during = lambda: sql("UPDATE users SET totp_last_step = %s WHERE id = %s", step + 1, user["id"])
    body = {"username": user["username"], "password": PASSWORD, "totp_code": two_factor._totp_code(secret, step)}
    assert browser().post("/api/login", json=body).status_code == 401


def test_wrong_codes_lock_the_account_like_wrong_passwords(api_client, lockouts):
    from app.credentials import crypto

    user = make_user("admin", totp_secret=crypto.encrypt_secret("JBSWY3DPEHPK3PXP"), totp_enabled=True)
    body = {"username": user["username"], "password": PASSWORD, "totp_code": "abc"}
    codes = [browser().post("/api/login", json=body).status_code for _ in range(lockouts.login_tracker.max_failures + 1)]
    assert codes == [401] * lockouts.login_tracker.max_failures + [429]


@pytest.mark.parametrize("action", ["enable", "disable"])
def test_two_factor_stays_as_it_was_if_the_password_changes_during_the_check(api_client, while_hashing, action):
    from app.credentials import crypto
    from app.auth import two_factor

    secret, was_on = base64.b32encode(secrets.token_bytes(20)).decode(), action == "disable"
    user = make_user("admin", totp_secret=crypto.encrypt_secret(secret), totp_enabled=was_on)
    code = two_factor._totp_code(secret, int(time.time()) // 30)
    client = sign_in(user["username"], totp_code=code)
    sql("UPDATE users SET totp_last_step = 0 WHERE id = %s", user["id"])
    while_hashing.during = lambda: sql("UPDATE users SET password_hash = 'changed' WHERE id = %s", user["id"])
    assert client.post(f"/api/auth/totp/{action}", json={"password": PASSWORD, "code": code}).status_code == 401
    assert user_field(user["id"], "totp_enabled") is was_on
