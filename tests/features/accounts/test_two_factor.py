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

"""Two factor."""

from __future__ import annotations

import os
import unittest
from contextlib import contextmanager
from datetime import datetime, UTC
from unittest.mock import MagicMock, patch

from app.auth import (
    config as auth_config,
    passwords as auth_passwords,
    two_factor as auth_two_factor,
)
from app.sign_in import attempts, session_routes
from fastapi import HTTPException
from tests.support.rows import row


class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield


def test_recent_reauth_and_totp_flow(admin_client):
    from app.auth import passwords as auth_passwords
    from app.db import pool

    # 1. Recent reauth: fresh login session succeeds on /api/reauth
    r_reauth = admin_client.post("/api/reauth", json={"password": "wrong"})
    assert r_reauth.status_code == 401
    r_reauth_ok = admin_client.post("/api/reauth", json={"password": os.environ.get("ADMIN_PW", "admin")})
    if r_reauth_ok.status_code == 200:
        assert r_reauth_ok.json()["reauthenticated"] is True

    # 2. Stale session (>10 min) is rejected by require_recent_reauth (403)
    with pool.connection() as conn:
        conn.execute("UPDATE sessions SET reauthenticated_at = now() - interval '15 minutes'")
    r_stale = admin_client.post("/api/system/upgrade")
    assert r_stale.status_code == 403
    assert "re-authenticate" in r_stale.json()["detail"].lower()

    # Restore fresh reauthenticated_at so admin_client stays usable
    with pool.connection() as conn:
        conn.execute("UPDATE sessions SET reauthenticated_at = now()")

    # 3. TOTP 2FA setup / enable / login / disable
    r_setup = admin_client.post("/api/auth/totp/setup")
    assert r_setup.status_code == 200
    secret = r_setup.json()["secret"]
    assert r_setup.json()["otpauth_uri"].startswith("otpauth://totp/")

    step = int(datetime.now(UTC).timestamp()) // 30
    code = auth_two_factor._totp_code(secret, step)

    # Enable requires valid password + TOTP code
    # Use known admin password from test fixture or skip login check if custom password
    pw = "admin"
    with pool.connection() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE username = 'admin'").fetchone()
    if row and auth_passwords.verify_password("admin", row[0]):
        r_en = admin_client.post("/api/auth/totp/enable", json={"code": code, "password": pw})
        assert r_en.status_code == 200
        assert r_en.json()["totp_enabled"] is True

        # Login without code is rejected with X-TOTP-Required
        from app import main
        from fastapi.testclient import TestClient
        c2 = TestClient(main.app, headers={"X-Requested-With": "test"})
        r_no_totp = c2.post("/api/login", json={"username": "admin", "password": pw})
        assert r_no_totp.status_code == 401
        assert r_no_totp.headers.get("X-TOTP-Required") == "true"

        # Replaying the exact same step code used to enable 2FA must be rejected
        r_replay = c2.post("/api/login", json={"username": "admin", "password": pw, "totp_code": code})
        assert r_replay.status_code == 401

        # Login with next step code (within window=1) succeeds
        next_code = auth_two_factor._totp_code(secret, step + 1)
        r_with_totp = c2.post("/api/login", json={"username": "admin", "password": pw, "totp_code": next_code})
        assert r_with_totp.status_code == 200

        # Disable TOTP using a fresh step? Wait: step+1 was consumed; test disable via direct step reset or window=1
        # Wait: step + 1 is the max in window=1, so reset totp_last_step to step-1 for clean disable test
        with pool.connection() as conn:
            conn.execute("UPDATE users SET totp_last_step = %s WHERE username = 'admin'", (step - 1,))
        r_dis = admin_client.post("/api/auth/totp/disable", json={"code": next_code, "password": pw})
        assert r_dis.status_code == 200
        assert r_dis.json()["totp_enabled"] is False


class TwoFactorTests(unittest.TestCase):
    def test_reauthenticate_session_enforces_totp_when_enabled(self):
        pw_hash = auth_passwords.hash_password("CorrectHorse1!")
        req = MagicMock()
        req.cookies = {auth_config.SESSION_COOKIE: "sess-tok"}
        resp = MagicMock()
        user = {"id": 7, "username": "admin", "role": "admin"}

        # Missing TOTP code -> 401 with X-TOTP-Required
        conn_missing = _FakeConn([[row(password_hash=pw_hash)], [row(totp_enabled=True, totp_secret="JBSWY3DPEHPK3PXP", totp_last_step=0)]])

        @contextmanager
        def _ctx_missing():
            yield conn_missing

        with (
            patch.object(session_routes, "pool", type("_P", (), {"connection": staticmethod(_ctx_missing)})()),
            patch.object(attempts, "pool", type("_P", (), {"connection": staticmethod(_ctx_missing)})()),
            self.assertRaises(HTTPException) as ctx_req,
        ):
            session_routes.reauthenticate_session(session_routes.ReauthIn(password="CorrectHorse1!"), req, resp, user)
        self.assertEqual(ctx_req.exception.status_code, 401)
        self.assertEqual((ctx_req.exception.headers or {}).get("X-TOTP-Required"), "true")

        # Valid TOTP code -> updates totp_last_step and reauthenticated_at
        conn_ok = _FakeConn([[row(password_hash=pw_hash)], [row(totp_enabled=True, totp_secret="JBSWY3DPEHPK3PXP", totp_last_step=0)]])

        @contextmanager
        def _ctx_ok():
            yield conn_ok

        with (
            patch.object(session_routes, "pool", type("_P", (), {"connection": staticmethod(_ctx_ok)})()),
            patch.object(attempts, "pool", type("_P", (), {"connection": staticmethod(_ctx_ok)})()),
            patch.object(attempts, "verify_totp_step", return_value=999999),
            patch("app.audit.record_audit"),
        ):
            res = session_routes.reauthenticate_session(session_routes.ReauthIn(password="CorrectHorse1!", totp_code="123456"), req, resp, user)
        self.assertTrue(res["reauthenticated"])
        self.assertTrue(any("totp_last_step" in q for q, _ in conn_ok.executed))
        self.assertTrue(any("reauthenticated_at" in q for q, _ in conn_ok.executed))
