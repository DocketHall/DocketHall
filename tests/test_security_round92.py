"""Regression tests for Round 92 user reset-password & tenancy security hardening."""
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

from api.app import tenancy, users  # noqa: E402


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


class SecurityRound92Tests(unittest.TestCase):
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
        conn_admin = _FakeConn([[(2, "admin2", "admin")]])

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

    def test_tenant_object_key_blocks_cross_tenant_and_traversal_on_default(self):
        with patch.object(tenancy, "get_current_tenant_slug", return_value="default"):
            self.assertEqual(tenancy.tenant_object_key("agendas/doc.pdf"), "agendas/doc.pdf")
            for bad in (
                "tenants/oakdale/doc.pdf",
                "/tenants/other/secret.pdf",
                "agendas/../secret.pdf",
                "agendas\\secret.pdf",
                "agendas/bad\x00.pdf",
            ):
                with self.assertRaises(ValueError):
                    tenancy.tenant_object_key(bad)

        with patch.object(tenancy, "get_current_tenant_slug", return_value="oakdale"):
            self.assertEqual(tenancy.tenant_object_key("agendas/doc.pdf"), "tenants/oakdale/agendas/doc.pdf")
            for bad in ("agendas/../secret.pdf", "agendas\\secret.pdf", "agendas/bad\n.pdf"):
                with self.assertRaises(ValueError):
                    tenancy.tenant_object_key(bad)

    def test_resolve_tenant_blocks_localhost_in_managed_hosting(self):
        conn = _FakeConn([None])

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(tenancy, "is_multi_tenant", return_value=True),
            patch.object(tenancy, "raw_connection", _ctx),
            patch("api.app.auth.is_managed_hosting", return_value=True),
        ):
            self.assertIsNone(tenancy.resolve_tenant_for_request("localhost:8080"))
            self.assertIsNone(tenancy.resolve_tenant_for_request("127.0.0.1:8080"))

        conn_dev = _FakeConn([None, [("default", "public")]])

        @contextmanager
        def _ctx_dev():
            yield conn_dev

        with (
            patch.object(tenancy, "is_multi_tenant", return_value=True),
            patch.object(tenancy, "raw_connection", _ctx_dev),
            patch("api.app.auth.is_managed_hosting", return_value=False),
        ):
            self.assertEqual(tenancy.resolve_tenant_for_request("localhost:8080"), ("default", "public"))

    def test_create_tenant_provisions_before_marking_active(self):
        events: list[str] = []

        class _TrackingConn(_FakeConn):
            def execute(self, query, params=None):
                q = str(query)
                if "INSERT INTO public.platform_tenants" in q:
                    events.append("insert_provisioning")
                    self.assert_provisioning = "'provisioning'" in q
                elif "UPDATE public.platform_tenants SET status = 'active'" in q:
                    events.append("mark_active")
                return super().execute(query, params)

        conn1 = _TrackingConn([None, None])  # slug exists? None; INSERT; CREATE SCHEMA
        conn2 = _TrackingConn([])            # agenda_preferences
        conn3 = _TrackingConn([])            # UPDATE status = 'active'
        conns = [conn1, conn3]

        @contextmanager
        def _ctx():
            yield conns.pop(0)

        @contextmanager
        def _pool_ctx():
            yield conn2

        def _boot(slug, schema):
            events.append("bootstrap")

        with (
            patch.object(tenancy, "raw_connection", _ctx),
            patch.object(tenancy.pool, "connection", _pool_ctx),
            patch.object(tenancy, "_bootstrap_schema_cb", _boot),
            patch.object(tenancy, "record_audit"),
        ):
            res = tenancy.create_tenant(tenancy.TenantCreateIn(slug="oakdale", display_name="Oakdale"))

        self.assertEqual(res["status"], "active")
        self.assertTrue(getattr(conn1, "assert_provisioning", False))
        self.assertEqual(events, ["insert_provisioning", "bootstrap", "mark_active"])


if __name__ == "__main__":
    unittest.main()
