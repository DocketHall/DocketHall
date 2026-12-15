"""Regression tests for Round 99 proxy/IP, CSRF scheme, cache headers, and readiness hardening."""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from starlette.responses import Response

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import main, rate_limit  # noqa: E402


class SecurityRound99Tests(unittest.TestCase):
    def test_get_client_ip_rejects_wildcard_proxy_and_normalizes_xff_hops(self):
        with patch.dict(os.environ, {"TRUSTED_PROXIES": "*"}):
            self.assertFalse(rate_limit._is_trusted_proxy("10.0.0.1"))
            req = types.SimpleNamespace(
                client=types.SimpleNamespace(host="10.0.0.1"),
                headers={"x-forwarded-for": "1.2.3.4"},
            )
            self.assertEqual(rate_limit.get_client_ip(req), "10.0.0.1")

        with patch.dict(os.environ, {"TRUSTED_PROXIES": "10.0.0.0/8"}):
            # Non-canonical IPv6 is normalized
            req_v6 = types.SimpleNamespace(
                client=types.SimpleNamespace(host="10.0.0.2"),
                headers={"x-forwarded-for": "2001:0db8:0000:0000:0000:0000:0000:0001, 10.0.0.5"},
            )
            self.assertEqual(rate_limit.get_client_ip(req_v6), "2001:db8::1")

            # Malformed hop falls back to peer
            req_bad = types.SimpleNamespace(
                client=types.SimpleNamespace(host="10.0.0.2"),
                headers={"x-forwarded-for": "not-an-ip"},
            )
            self.assertEqual(rate_limit.get_client_ip(req_bad), "10.0.0.2")

    def test_origin_csrf_middleware_enforces_https_scheme(self):
        async def _ok(_req):
            return Response("ok")

        req_http = MagicMock()
        req_http.method = "POST"
        req_http.url.path = "/api/agendas"
        req_http.headers = {"host": "city.gov", "origin": "http://city.gov"}
        req_http.cookies = {}

        with (
            patch.dict(os.environ, {"APP_BASE_URL": "https://city.gov"}),
            patch.object(main.tenancy, "is_multi_tenant", return_value=False),
        ):
            resp = asyncio.run(main.origin_csrf_middleware(req_http, _ok))
        self.assertEqual(resp.status_code, 403)

        req_https = MagicMock()
        req_https.method = "POST"
        req_https.url.path = "/api/agendas"
        req_https.headers = {"host": "city.gov", "origin": "https://city.gov"}
        req_https.cookies = {}
        with (
            patch.dict(os.environ, {"APP_BASE_URL": "https://city.gov"}),
            patch.object(main.tenancy, "is_multi_tenant", return_value=False),
        ):
            resp_ok = asyncio.run(main.origin_csrf_middleware(req_https, _ok))
        self.assertEqual(resp_ok.status_code, 200)

    def test_cache_control_no_store_on_non_allowlisted_and_header_auth_gets(self):
        async def _call_next(_req):
            return Response(content=b"{}", media_type="application/json", status_code=200)

        def _make_req(path: str, headers: dict | None = None):
            r = MagicMock()
            r.method = "GET"
            r.url.path = path
            r.headers = headers or {}
            r.cookies = {}
            r.client = types.SimpleNamespace(host="127.0.0.1")
            return r

        with (
            patch.object(main.rate_limit, "get_client_ip", return_value="127.0.0.1"),
            patch.object(main.rate_limit, "match_rate_limit_rule", return_value=None),
        ):
            # Non-allowlisted GET defaults to private, no-store
            r1 = asyncio.run(main.observability_and_rate_limit_middleware(_make_req("/api/permits/public/lookup"), _call_next))
            self.assertEqual(r1.headers.get("cache-control"), "private, no-store")
            self.assertEqual(r1.headers.get("vary"), "Host, Cookie, Authorization")

            # Allowlisted public GET with Authorization header is NOT publicly cached
            r2 = asyncio.run(
                main.observability_and_rate_limit_middleware(
                    _make_req("/api/branding", {"authorization": "Bearer tok"}),
                    _call_next,
                )
            )
            self.assertEqual(r2.headers.get("cache-control"), "private, no-store")

    def test_readiness_hides_checks_from_non_admin_remote_callers(self):
        req = MagicMock()
        req.client = types.SimpleNamespace(host="198.51.100.10")
        req.headers = {}

        with (
            patch.object(main.auth, "current_user", return_value={"username": "resident", "role": "applicant", "permissions": []}),
            patch.object(main.observability, "check_readiness", return_value=(True, {"db": "ok", "storage": "ok"})),
        ):
            res_non_admin = main.readiness(req)
        self.assertEqual(res_non_admin, {"status": "ready"})

        with (
            patch.object(main.auth, "current_user", return_value={"username": "admin", "role": "admin", "permissions": ["*"]}),
            patch.object(main.observability, "check_readiness", return_value=(True, {"db": "ok", "storage": "ok"})),
        ):
            res_admin = main.readiness(req)
        self.assertEqual(res_admin, {"status": "ready", "checks": {"db": "ok", "storage": "ok"}})

        with (
            patch.object(main.auth, "current_user", return_value={"username": "resident", "role": "applicant", "permissions": []}),
            patch.object(main.observability, "check_readiness", return_value=(False, {"db": "down"})),
        ):
            res_deg = main.readiness(req)
        self.assertEqual(res_deg.status_code, 503)
        self.assertEqual(json.loads(res_deg.body), {"status": "degraded"})


if __name__ == "__main__":
    unittest.main()
