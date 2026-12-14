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

"""Tests for structural demo-mode and module gates."""

import os
import pathlib
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

try:
    from fastapi.testclient import TestClient  # noqa: F401
    _HAS_API_DEPS = True
except Exception:
    _HAS_API_DEPS = False


class TestStructuralDemoGates(unittest.TestCase):
    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_daily_jobs_short_circuit_in_demo_mode(self):
        from app import main

        with patch.dict(os.environ, {"DEMO_MODE": "true"}), patch.object(main, "_advisory_lock") as mock_lock:
            main._run_daily_jobs_for_all_tenants()
            mock_lock.assert_not_called()

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_ai_tool_access_blocks_demo_tools_centrally(self):
        from app.ai_assistant.tool_helpers import _DEMO_BLOCKED_TOOLS, _allowed_tools_for_user, _check_tool_access

        admin = {"username": "admin", "role": "admin", "permissions": ["*"]}
        with patch.dict(os.environ, {"DEMO_MODE": "true"}), patch(
            "app.ai_assistant.tool_helpers.is_module_enabled", return_value=True
        ):
            for tool_name in _DEMO_BLOCKED_TOOLS:
                denied = _check_tool_access(tool_name, admin)
                self.assertIsNotNone(denied, f"{tool_name} should be blocked in Demo Mode")
            allowed_names = {t["name"] for t in _allowed_tools_for_user(admin)}
            self.assertTrue(allowed_names.isdisjoint(_DEMO_BLOCKED_TOOLS))

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_demo_infra_middleware_blocks_admin_mutations(self):
        import asyncio
        from starlette.requests import Request
        from app import main

        async def _call(path: str, method: str = "POST"):
            scope = {
                "type": "http",
                "method": method,
                "path": path,
                "headers": [],
                "query_string": b"",
            }
            req = Request(scope)

            async def _next(_req):
                from starlette.responses import JSONResponse
                return JSONResponse({"ok": True})

            return await main.demo_mode_infra_guard_middleware(req, _next)

        with patch.dict(os.environ, {"DEMO_MODE": "true"}):
            for prefix in ("/api/users", "/api/branding/logo", "/api/integrations/email", "/api/backup/import"):
                resp = asyncio.run(_call(prefix, "POST"))
                self.assertEqual(resp.status_code, 403, f"Expected 403 for {prefix}")
            get_resp = asyncio.run(_call("/api/users", "GET"))
            self.assertEqual(get_resp.status_code, 200)


if __name__ == "__main__":
    unittest.main()
