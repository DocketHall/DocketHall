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

"""Users."""

from __future__ import annotations

import sys
import unittest
import urllib.parse
import uuid
from contextlib import contextmanager, nullcontext
from unittest.mock import MagicMock, patch

from app import db, my_account
from app.sign_in import registration
from fastapi import HTTPException

from tests.support.paths import REPO
from tests.support.rows import row
from tests.support.rows import row as db_row


class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeCursor:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        self._cur = self._responses.pop(0) if self._responses else []

    def fetchone(self):
        return self._cur[0] if getattr(self, "_cur", None) else None

    def fetchall(self):
        return list(getattr(self, "_cur", []))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []
        self.cur = _FakeCursor(responses)

    def cursor(self):
        return self.cur

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    def commit(self):
        pass

    @contextmanager
    def transaction(self):
        yield

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"

class _FakeConn_2:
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


def test_h3_email_verification_flow_and_swap_protection(admin_client, anon_client, monkeypatch):
    from app import mail

    sent_messages: list[tuple[list[str], str, str]] = []
    monkeypatch.setenv("APP_BASE_URL", "http://localhost:8080")
    monkeypatch.setattr(
        mail,
        "send_direct_email",
        lambda to_emails, subject, body, **kw: sent_messages.append((list(to_emails), subject, body)) or True,
    )

    suffix = uuid.uuid4().hex[:8]
    email = f"resident-{suffix}@example.com"
    uname = f"res_{suffix}"

    # Create a municipal bill tied to this email before verification
    bill_res = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "payer_name": "Resident Test",
            "payer_email": email,
            "description": "Parking Citation",
            "amount_due": "$45.00",
        },
    )
    assert bill_res.status_code == 201, bill_res.text
    sent_messages.clear()  # the notice of the new bill

    # Self-register with email -> registration automatically sends verification link
    reg = anon_client.post(
        "/api/register",
        json={"first_name": "Pat", "username": uname, "password": "SafePassword!234", "email": email},
    )
    assert reg.status_code == 201, reg.text
    assert len(sent_messages) == 1
    first_body = sent_messages[-1][2]
    first_token = urllib.parse.parse_qs(urllib.parse.urlparse(
        [line.strip() for line in first_body.splitlines() if "verify_email=" in line][0]
    ).fragment)["verify_email"][0]

    # Before verification: My Account returns the user's own email (not blank!) with email_verified=False,
    # while hiding email-matched bills until verified.
    summary_before = anon_client.get("/api/my-account/summary")
    assert summary_before.status_code == 200, summary_before.text
    sb = summary_before.json()
    assert sb["user"]["email"] == email
    assert sb["user"]["email_verified"] is False
    assert sb["bills"] == []

    # Swap protection: if user changes email to another address, old token for `email` MUST fail!
    other_email = f"other-{suffix}@example.com"
    upd = anon_client.put("/api/my-account/profile", json={"email": other_email})
    assert upd.status_code == 200, upd.text
    assert upd.json()["email"] == other_email
    assert upd.json()["email_verified"] is False

    stale_confirm = anon_client.post("/api/email-verification/confirm", json={"token": first_token})
    assert stale_confirm.status_code == 400

    # Switch back to `email`, request fresh verification link from My Account, and confirm
    upd_back = anon_client.put("/api/my-account/profile", json={"email": email})
    assert upd_back.status_code == 200, upd_back.text

    req_verify = anon_client.post("/api/my-account/verify-email/request")
    assert req_verify.status_code == 200, req_verify.text
    latest_body = sent_messages[-1][2]
    fresh_token = urllib.parse.parse_qs(urllib.parse.urlparse(
        [line.strip() for line in latest_body.splitlines() if "verify_email=" in line][0]
    ).fragment)["verify_email"][0]

    confirm_ok = anon_client.post("/api/email-verification/confirm", json={"token": fresh_token})
    assert confirm_ok.status_code == 200, confirm_ok.text
    assert confirm_ok.json()["email_verified"] is True

    # Single-use replay rejection
    replay = anon_client.post("/api/email-verification/confirm", json={"token": fresh_token})
    assert replay.status_code == 400

    # After verification: email-matched bill now appears in My Account summary!
    summary_after = anon_client.get("/api/my-account/summary")
    assert summary_after.status_code == 200
    sa = summary_after.json()
    assert sa["user"]["email"] == email
    assert sa["user"]["email_verified"] is True
    assert any(b["id"] == bill_res.json()["id"] for b in sa["bills"])


class UsersTests(unittest.TestCase):
    def test_update_my_profile_requires_recent_reauth_for_email_change(self):
        req = MagicMock()
        user = {"id": 7, "username": "resident", "role": "applicant"}
        conn = _FakeConn([[row(email="old@example.com")]])
        conn.transaction = nullcontext

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(my_account, "require_not_demo_mode"),
            patch.object(my_account, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
            patch.object(my_account, "verify_recent_reauth_for_user", side_effect=HTTPException(status_code=403, detail="reauth")) as reauth_mock,
            self.assertRaises(HTTPException) as ctx,
        ):
            my_account.update_my_profile(my_account.ProfileUpdateIn(email="new@example.com"), req, user)
        self.assertEqual(ctx.exception.status_code, 403)
        reauth_mock.assert_called_once_with(req, user, conn=conn)

    def test_update_user_behavioral_role_demotion_clears_explicit_permissions(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app import users as users_mod
        from psycopg.types.json import Jsonb

        executed: list[tuple[str, tuple]] = []

        class _FakeResult:
            def __init__(self, row=None):
                self._row = row

            def fetchone(self):
                return self._row

        class _FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def transaction(self):
                return self

            def execute(self, q, params=()):
                s = q if isinstance(q, str) else q.as_string(None)
                executed.append((s, params))
                if s.startswith("SELECT id, role, username, email, email_verified FROM users"):
                    return _FakeResult(row=db_row(id=2, role="admin_staff", username="staff1", email="staff@example.com", email_verified=False))
                if s.startswith('UPDATE "users" SET'):
                    return _FakeResult(row=db_row(
                        id=2, username="staff1", role="read_only", is_active=True, created_at=None, last_login_at=None,
                        permissions=[], email="staff@example.com", title="", email_verified=False, first_name="", last_name="",
                    ))
                return _FakeResult()

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _FakeConn()

        with (
            patch.object(users_mod, "pool", fake_pool),
            patch.object(users_mod, "record_audit"),
            patch("app.auth.config.is_demo_mode", return_value=False),
        ):
            res = users_mod.update_user(
                2,
                users_mod.UpdateUserIn(role="read_only"),
                {"id": 1, "username": "admin", "role": "admin"},
            )

        self.assertEqual(res["role"], "read_only")
        self.assertEqual(res["permissions"], [])
        update_calls = [(q, p) for q, p in executed if q.startswith('UPDATE "users" SET')]
        self.assertEqual(len(update_calls), 1)
        [perms_arg] = [value for value in update_calls[0][1] if isinstance(value, Jsonb)]
        self.assertEqual(perms_arg.obj, [])

    def test_delete_user_rejects_admin_and_update_user_rejects_last_admin_disable(self):
        from app import users
        from fastapi import HTTPException

        class _FakeConn:
            def __init__(self, fetchone_vals=None, fetchall_vals=None):
                self._fo = list(fetchone_vals or [])
                self._fa = list(fetchall_vals or [])
                self.queries = []

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                self.queries.append(str(q))
                res = MagicMock()
                if "ORDER BY id FOR UPDATE" in str(q):
                    res.fetchall.return_value = self._fa.pop(0) if self._fa else []
                else:
                    res.fetchone.return_value = self._fo.pop(0) if self._fo else None
                return res

        @contextmanager
        def _fake_pool_conn(conn):
            yield conn

        del_conn = _FakeConn(fetchone_vals=[row(id=2, username="other_admin", role="admin")])
        with patch.object(users, "require_not_demo_mode"), patch.object(
            users.pool, "connection", side_effect=lambda: _fake_pool_conn(del_conn)
        ):
            with self.assertRaises(HTTPException) as ctx:
                users.delete_user(2, {"id": 1, "username": "admin"})
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertFalse(any("DELETE FROM users" in q for q in del_conn.queries))

        upd_conn = _FakeConn(fetchone_vals=[row(id=2, role="admin", email="a@example.com")], fetchall_vals=[[row(id=2)]])
        with patch.object(users, "require_not_demo_mode"), patch.object(
            users.pool, "connection", side_effect=lambda: _fake_pool_conn(upd_conn)
        ):
            with self.assertRaises(HTTPException) as ctx:
                users.update_user(2, users.UpdateUserIn(is_active=False), {"id": 1, "username": "admin"})
            self.assertEqual(ctx.exception.status_code, 400)

    def test_unique_violation_maps_to_409_in_auth_users_and_profile(self):
        from app import my_account, users
        from fastapi import HTTPException, Response
        from psycopg.errors import UniqueViolation

        class _EmailDupConn:
            def __init__(self, exc):
                self._exc = exc
                self._calls = 0

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                self._calls += 1
                s = q if isinstance(q, str) else q.as_string(None)
                res = MagicMock()
                if "SELECT id, role, username, email, email_verified FROM users WHERE id = %s FOR UPDATE" in s:
                    res.fetchone.return_value = row(id=2, role="applicant", username="pat", email="old@example.com", email_verified=False)
                    return res
                if "SELECT username, email, email_verified FROM users" in s:
                    res.fetchone.return_value = row(username="pat", email="old@example.com", email_verified=False)
                    return res
                if "SELECT 1 FROM users WHERE LOWER(email)" in s:
                    res.fetchone.return_value = None
                    return res
                if "INSERT INTO users" in s or 'UPDATE "users" SET' in s or "UPDATE users SET" in s:
                    raise self._exc
                res.fetchone.return_value = None
                return res

        @contextmanager
        def _fake_pool(conn):
            yield conn

        email_exc = UniqueViolation('duplicate key value violates unique constraint "users_lower_email_uniq"')
        uname_exc = UniqueViolation('duplicate key value violates unique constraint "users_username_key"')

        with patch.object(db.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(email_exc))):
            with self.assertRaises(HTTPException) as ctx:
                registration.register(
                    registration.RegisterIn(first_name="Pat", username="alice", password="StrongPass!2026", email="dup@example.com"),
                    Response(),
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Email address is already registered")

        with patch.object(db.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(uname_exc))):
            with self.assertRaises(HTTPException) as ctx:
                registration.register(
                    registration.RegisterIn(first_name="Pat", username="alice", password="StrongPass!2026", email="ok@example.com"),
                    Response(),
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Username is already taken")

        with patch.object(users, "require_not_demo_mode"), patch.object(
            users.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(email_exc))
        ):
            with self.assertRaises(HTTPException) as ctx:
                users.create_user(
                    users.CreateUserIn(username="bob", role="applicant", email="dup@example.com"),
                    {"id": 1, "username": "admin"},
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Email address is already registered")

        with patch.object(users, "require_not_demo_mode"), patch.object(
            users.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(email_exc))
        ):
            with self.assertRaises(HTTPException) as ctx:
                users.update_user(
                    2,
                    users.UpdateUserIn(email="dup@example.com"),
                    {"id": 1, "username": "admin"},
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Email address is already registered")

        with patch.object(my_account, "require_not_demo_mode"), patch.object(
            my_account, "verify_recent_reauth_for_user"
        ), patch.object(
            my_account.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(email_exc))
        ):
            with self.assertRaises(HTTPException) as ctx:
                my_account.update_my_profile(
                    my_account.ProfileUpdateIn(email="dup@example.com"),
                    MagicMock(),
                    {"id": 2, "username": "bob", "role": "applicant"},
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Email address is already in use")

    def test_register_enforces_case_insensitive_username_and_reserves_platform_support(self):
        resp = MagicMock()

        with (
            patch.object(registration, "require_not_demo_mode"),
            patch.object(registration, "platform_support_creds", return_value=("PlatformOps", "pw")),
            self.assertRaises(HTTPException) as ctx_ps,
        ):
            registration.register(registration.RegisterIn(first_name="Pat", username="platformops", password="Password123!"), resp)
        self.assertEqual(ctx_ps.exception.status_code, 409)

        conn_dup = _FakeConn_2([[(1,)]])

        @contextmanager
        def _fake_conn_ctx():
            yield conn_dup

        fake_pool = type("_FakePool", (), {"connection": staticmethod(_fake_conn_ctx)})()
        with (
            patch.object(registration, "require_not_demo_mode"),
            patch.object(registration, "platform_support_creds", return_value=("", "")),
            patch.object(registration, "pool", fake_pool),
            self.assertRaises(HTTPException) as ctx_dup,
        ):
            registration.register(registration.RegisterIn(first_name="Pat", username="Admin", password="Password123!"), resp)
        self.assertEqual(ctx_dup.exception.status_code, 409)
