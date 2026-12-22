"""Regression tests for Round 101 notifications & my-account security hardening."""
from __future__ import annotations

import pathlib
import sys
import unittest
from contextlib import contextmanager, nullcontext
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import my_account, notifications, rate_limit  # noqa: E402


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


class SecurityRound101Tests(unittest.TestCase):
    def test_notifications_resolve_validates_key_prunes_and_rate_limits(self):
        self.assertIsNotNone(rate_limit.match_rate_limit_rule("POST", "/api/notifications/resolve"))
        self.assertIsNotNone(rate_limit.match_rate_limit_rule("POST", "/api/notifications/resolve-all"))

        req = MagicMock()
        user = {"id": 5, "username": "resident", "role": "applicant"}

        with (
            patch.object(notifications, "_require_user", return_value=user),
            self.assertRaises(HTTPException) as ctx1,
        ):
            notifications.resolve_notification(notifications.ResolveOneIn(item_key="arbitrary-key-1"), req)
        self.assertEqual(ctx1.exception.status_code, 400)

        with (
            patch.object(notifications, "_require_user", return_value=user),
            self.assertRaises(HTTPException) as ctx2,
        ):
            notifications.resolve_all_notifications(notifications.ResolveManyIn(item_keys=["complaint-1", "bad-prefix-2"]), req)
        self.assertEqual(ctx2.exception.status_code, 400)

        conn = _FakeConn([])

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(notifications, "_require_user", return_value=user),
            patch.object(notifications, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
        ):
            res = notifications.resolve_notification(notifications.ResolveOneIn(item_key="complaint-42"), req)
        self.assertTrue(res["ok"])
        self.assertTrue(any("DELETE FROM user_notification_resolutions" in q for q, _ in conn.cur.executed))

    def test_update_my_profile_requires_recent_reauth_for_email_change(self):
        req = MagicMock()
        user = {"id": 7, "username": "resident", "role": "applicant"}
        conn = _FakeConn([[("old@example.com",)]])
        conn.transaction = nullcontext

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(my_account, "require_not_demo_mode"),
            patch.object(my_account, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
            patch.object(my_account, "_verify_recent_reauth_for_user", side_effect=HTTPException(status_code=403, detail="reauth")) as reauth_mock,
            self.assertRaises(HTTPException) as ctx,
        ):
            my_account.update_my_profile(my_account.ProfileUpdateIn(email="new@example.com"), req, user)
        self.assertEqual(ctx.exception.status_code, 403)
        reauth_mock.assert_called_once_with(req, user, conn=conn)

    def test_list_pending_notifications_uses_communications_module_gate(self):
        src = (ROOT / "api" / "app" / "notifications.py").read_text(encoding="utf-8")
        self.assertIn("get_enabled_module_ids()", src)
        self.assertIn('communications_enabled = "communications" in enabled_modules', src)
        self.assertNotIn('"forms" in enabled_modules', src)
        self.assertNotIn('"blog" in enabled_modules', src)
        self.assertNotIn('"notices" in enabled_modules', src)


if __name__ == "__main__":
    unittest.main()
