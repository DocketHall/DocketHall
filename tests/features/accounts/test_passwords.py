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

"""Passwords."""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import pytest
from app.auth import passwords as auth_passwords
from app import users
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


def test_password_reset_link_ignores_untrusted_origin_when_unconfigured(monkeypatch):
    from app.mail import get_app_base_url
    from starlette.requests import Request

    monkeypatch.delenv("APP_BASE_URL", raising=False)
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/password-reset/request",
        "headers": [
            (b"host", b"city.example.gov"),
            (b"origin", b"https://evil.example"),
        ],
    }
    req = Request(scope)
    assert get_app_base_url(req, require_configured=True) == ""


class PasswordsTests(unittest.TestCase):
    def test_verify_password_rejects_oversized_input(self):
        from app.auth.passwords import hash_password, verify_password

        stored = hash_password("correct-horse-battery-staple")
        self.assertTrue(verify_password("correct-horse-battery-staple", stored))
        self.assertFalse(verify_password("x" * 2048, stored))

    def test_rate_limiter_per_account_password_reset_window(self):
        from app.rate_limit import SlidingWindowLimiter

        limiter = SlidingWindowLimiter()
        for _ in range(3):
            ok, _, _ = limiter.check("password_reset_account", "42", 3, 3600)
            self.assertTrue(ok)
        ok, rem, retry = limiter.check("password_reset_account", "42", 3, 3600)
        self.assertFalse(ok)
        self.assertEqual(rem, 0)
        self.assertGreater(retry, 0)
        # Different account is unaffected
        ok_other, _, _ = limiter.check("password_reset_account", "43", 3, 3600)
        self.assertTrue(ok_other)

    def test_password_strength_policy(self) -> None:
        with self.assertRaises(HTTPException):
            auth_passwords.validate_password_strength("short123", "staff1", role="admin_staff")
        with self.assertRaises(HTTPException):
            auth_passwords.validate_password_strength("password123", "resident1", role="applicant")
        auth_passwords.validate_password_strength("StrongerPass!2026", "staff1", role="admin_staff")

    def test_reset_password_blocks_self_other_admin_and_stale_session(self):
        admin = {"id": 1, "username": "admin1", "role": "admin"}
        req = MagicMock()
        req.cookies = {}

        # Self-reset blocked
        with (
            patch.object(users, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_self,
        ):
            users.reset_password(1, req, admin)
        self.assertEqual(ctx_self.exception.status_code, 400)

        # Missing/stale reauth blocked
        with (
            patch.object(users, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_reauth,
        ):
            users.reset_password(2, req, admin)
        self.assertEqual(ctx_reauth.exception.status_code, 401)

        # Resetting another admin blocked
        conn_admin = _FakeConn([[row(id=2, username="admin2", role="admin")]])

        @contextmanager
        def _ctx_admin():
            yield conn_admin

        with (
            patch.object(users, "require_not_demo_mode"),
            patch.object(users, "_require_admin_reauth"),
            patch.object(users, "pool", type("_P", (), {"connection": staticmethod(_ctx_admin)})()),
            self.assertRaises(HTTPException) as ctx_target,
        ):
            users.reset_password(2, req, admin)
        self.assertEqual(ctx_target.exception.status_code, 403)


def test_stored_passwords_use_the_full_work_factor(production_password_rounds):
    assert production_password_rounds >= 600_000


def test_a_password_may_be_1024_characters_and_no_longer():
    longest = "x" * 1024
    assert auth_passwords.verify_password(longest, auth_passwords.hash_password(longest))
    with pytest.raises(HTTPException) as refused:
        auth_passwords.hash_password(longest + "x")
    assert refused.value.status_code == 400
