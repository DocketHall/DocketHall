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

"""Public assistant."""

from __future__ import annotations

import pytest

import unittest
from contextlib import contextmanager
from unittest import mock
from unittest.mock import MagicMock, patch

from app.ai_assistant import tool_helpers as ai_helpers


class PublicAssistantTests(unittest.TestCase):
    def test_public_ai_uses_shared_rate_limiter(self) -> None:
        from app import rate_limit

        self.assertIs(ai_helpers._PUBLIC_AI_LIMITER, rate_limit.rate_limiter)

    @pytest.mark.usefixtures("api_app")  # reads which modules are on
    def test_public_ai_tool_blocked_when_portal_card_disabled(self) -> None:
        from app.ai_assistant.tool_helpers import _check_tool_access

        public_user = {"username": "public", "role": "public"}
        with mock.patch("app.ai_assistant.tool_helpers.is_public_card_enabled", return_value=False):
            err = _check_tool_access("list_notices", public_user)
            self.assertIsNotNone(err)
            assert err is not None
            self.assertIn("hidden on the public portal", err)

        with mock.patch("app.ai_assistant.tool_helpers.is_public_card_enabled", return_value=True):
            self.assertIsNone(_check_tool_access("list_notices", public_user))

    def test_public_ai_command_does_not_write_audit_log(self):
        import app.ai_assistant as ai_pkg
        from app.ai_assistant import routes as ai_routes

        class _CityConn:
            def execute(self, q, params=None):
                res = MagicMock()
                res.fetchone.return_value = ("Birchwood",)
                return res

        @contextmanager
        def _fake_pool():
            yield _CityConn()

        fake_resp = {"candidates": [{"content": {"parts": [{"text": "City Hall opens at 8 AM."}]}}]}
        audit_mock = MagicMock()
        with patch.object(ai_routes.pool, "connection", side_effect=_fake_pool), patch.object(
            ai_pkg, "_load_gemini_config", return_value=("fake-key", "gemini-2.5-flash", 5.0)
        ), patch.object(
            ai_routes, "_load_gemini_config", return_value=("fake-key", "gemini-2.5-flash", 5.0)
        ), patch.object(
            ai_routes, "_allowed_tools_for_user", return_value=[{"name": "search_city_code"}]
        ), patch.object(
            ai_routes, "_load_external_search_urls", return_value=[]
        ), patch.object(
            ai_pkg, "_call_gemini", return_value=fake_resp
        ), patch.object(
            ai_routes, "_call_gemini", return_value=fake_resp
        ), patch.object(
            ai_routes, "record_audit", audit_mock
        ):
            ai_routes._run_ai_command("What are hours?", [], {"username": "public"}, public_mode=True)
            audit_mock.assert_not_called()

            ai_routes._run_ai_command("What are hours?", [], {"username": "clerk"}, public_mode=False)
            audit_mock.assert_called_once()
