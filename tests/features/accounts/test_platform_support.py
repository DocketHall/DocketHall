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

"""Platform support."""

from __future__ import annotations

import hashlib
import os
import unittest
from unittest import mock


class PlatformSupportTests(unittest.TestCase):
    def test_platform_signing_key_not_empty_constant_when_env_unset(self):
        from app.auth import platform_support as auth_platform_support

        known_empty_hash = hashlib.sha256(b"dockethall-platform-support::").digest()
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in (
                "SESSION_SECRET",
                "SESSION_SECRET_FILE",
                "PLATFORM_ADMIN_TOKEN",
                "PLATFORM_ADMIN_TOKEN_FILE",
                "PLATFORM_SUPPORT_PASSWORD",
                "PLATFORM_SUPPORT_PASSWORD_FILE",
                "MANAGED_HOSTING",
            )
        }
        with mock.patch.dict(os.environ, clean_env, clear=True):
            key = auth_platform_support._platform_signing_key()
            self.assertNotEqual(key, known_empty_hash)
            self.assertEqual(len(key), 32)

    def test_platform_support_token_is_tenant_scoped(self):
        from app.auth.platform_support import _issue_platform_token, _verify_platform_token
        from app.tenancy import tenant_context

        fake_conn = mock.MagicMock()
        fake_conn.__enter__.return_value = fake_conn
        fake_conn.execute.return_value.fetchone.return_value = None

        with (
            mock.patch("app.auth.platform_support._platform_support_creds", return_value=("support", "v")),
            mock.patch("app.auth.platform_support._platform_signing_key", return_value=b"k" * 32),
            mock.patch("app.auth.platform_support.raw_connection", return_value=fake_conn),
        ):
            with tenant_context("city_a", "tenant_city_a"):
                tok = _issue_platform_token()
                self.assertTrue(_verify_platform_token(tok))

            with tenant_context("city_b", "tenant_city_b"):
                self.assertFalse(_verify_platform_token(tok))

    def test_platform_signing_key_uses_random_fallback_even_with_support_pw(self) -> None:
        from app.auth import platform_support as auth_platform_support

        with mock.patch.dict(
            os.environ,
            {"SESSION_SECRET": "", "PLATFORM_SUPPORT_PASSWORD": "weak-password"},
            clear=False,
        ):
            key = auth_platform_support._platform_signing_key()
            expected = hashlib.sha256(
                f"dockethall-platform-support:{auth_platform_support._PROCESS_FALLBACK_SIGNING_SECRET}:weak-password".encode()
            ).digest()
            static_pw_only = hashlib.sha256(b"dockethall-platform-support::weak-password").digest()
            self.assertEqual(key, expected)
            self.assertNotEqual(key, static_pw_only)
            self.assertGreaterEqual(len(key), 32)
