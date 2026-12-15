"""Regression tests for Round 91 SSO & authentication security hardening."""
from __future__ import annotations

import pathlib
import sys
import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import auth, sso  # noqa: E402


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


class SecurityRound91Tests(unittest.TestCase):
    def test_o365_multitenant_rejects_unverified_claims_for_allowed_domains(self):
        cfg = {
            "enabled": True,
            "tenant_id": "common",
            "client_id": "cid",
            "client_secret": "sec",
            "allowed_domains": "city.gov",
            "auto_provision": True,
            "default_role": "admin_staff",
        }
        conn = _FakeConn([])

        @contextmanager
        def _fake_conn_ctx():
            yield conn

        fake_pool = type("_FakePool", (), {"connection": staticmethod(_fake_conn_ctx)})()
        req = MagicMock()
        req.cookies = {sso._STATE_COOKIE: "nonce1"}

        with (
            patch.object(sso, "pool", fake_pool),
            patch.object(sso, "_load_o365_config", return_value=cfg),
            patch.object(sso, "_pop_state", return_value={"verifier": "v", "nonce": "n"}),
            patch.object(sso, "get_app_base_url", return_value="https://city.gov"),
            patch.object(sso, "_exchange_o365_code", return_value={"id_token": "tok"}),
            patch.object(
                sso,
                "_verify_rs256_id_token",
                return_value={"email": "attacker@city.gov", "xms_edov": 0, "oid": "oid1", "tid": "evil-tid"},
            ),
            self.assertRaises(HTTPException) as ctx,
        ):
            sso.o365_login_callback(req, code="c", state="s")
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(conn.executed, [])

    def test_o365_config_endpoints_require_admin_recent_reauth(self):
        put_route = next(r for r in sso.router.routes if getattr(r, "path", "") == "/api/integrations/o365" and "PUT" in (r.methods or set()))
        del_route = next(r for r in sso.router.routes if getattr(r, "path", "") == "/api/integrations/o365" and "DELETE" in (r.methods or set()))
        self.assertIn(auth.require_admin_recent_reauth, [d.call for d in put_route.dependant.dependencies])
        self.assertIn(auth.require_admin_recent_reauth, [d.call for d in del_route.dependant.dependencies])

    def test_register_enforces_case_insensitive_username_and_reserves_platform_support(self):
        self.assertIn("users_lower_username_uniq", auth.SCHEMA)
        resp = MagicMock()

        with (
            patch.object(auth, "require_not_demo_mode"),
            patch.object(auth, "_platform_support_creds", return_value=("PlatformOps", "pw")),
            self.assertRaises(HTTPException) as ctx_ps,
        ):
            auth.register(auth.RegisterIn(username="platformops", password="Password123!"), resp)
        self.assertEqual(ctx_ps.exception.status_code, 409)

        conn_dup = _FakeConn([[(1,)]])

        @contextmanager
        def _fake_conn_ctx():
            yield conn_dup

        fake_pool = type("_FakePool", (), {"connection": staticmethod(_fake_conn_ctx)})()
        with (
            patch.object(auth, "require_not_demo_mode"),
            patch.object(auth, "_platform_support_creds", return_value=("", "")),
            patch.object(auth, "pool", fake_pool),
            self.assertRaises(HTTPException) as ctx_dup,
        ):
            auth.register(auth.RegisterIn(username="Admin", password="Password123!"), resp)
        self.assertEqual(ctx_dup.exception.status_code, 409)

    def test_reauthenticate_session_enforces_totp_when_enabled(self):
        pw_hash = auth.hash_password("CorrectHorse1!")
        req = MagicMock()
        req.cookies = {auth.SESSION_COOKIE: "sess-tok"}
        resp = MagicMock()
        user = {"id": 7, "username": "admin", "role": "admin"}

        # Missing TOTP code -> 401 with X-TOTP-Required
        conn_missing = _FakeConn([[(pw_hash, True, "JBSWY3DPEHPK3PXP", 0)]])

        @contextmanager
        def _ctx_missing():
            yield conn_missing

        with (
            patch.object(auth, "pool", type("_P", (), {"connection": staticmethod(_ctx_missing)})()),
            patch("api.app.rate_limit.is_rate_limiting_enabled", return_value=False),
            self.assertRaises(HTTPException) as ctx_req,
        ):
            auth.reauthenticate_session(auth.ReauthIn(password="CorrectHorse1!"), req, resp, user)
        self.assertEqual(ctx_req.exception.status_code, 401)
        self.assertEqual((ctx_req.exception.headers or {}).get("X-TOTP-Required"), "true")

        # Valid TOTP code -> updates totp_last_step and reauthenticated_at
        conn_ok = _FakeConn([[(pw_hash, True, "JBSWY3DPEHPK3PXP", 0)]])

        @contextmanager
        def _ctx_ok():
            yield conn_ok

        with (
            patch.object(auth, "pool", type("_P", (), {"connection": staticmethod(_ctx_ok)})()),
            patch.object(auth, "verify_totp_step", return_value=999999),
            patch("api.app.rate_limit.is_rate_limiting_enabled", return_value=False),
            patch("api.app.audit.record_audit"),
        ):
            res = auth.reauthenticate_session(auth.ReauthIn(password="CorrectHorse1!", totp_code="123456"), req, resp, user)
        self.assertTrue(res["reauthenticated"])
        self.assertTrue(any("totp_last_step" in q for q, _ in conn_ok.executed))
        self.assertTrue(any("reauthenticated_at" in q for q, _ in conn_ok.executed))


if __name__ == "__main__":
    unittest.main()
