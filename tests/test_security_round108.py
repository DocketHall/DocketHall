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

"""Regression tests for Round 108 frontend redirect, SSO error, SW, and session cache hardening."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class Round108FrontendHardeningTests(unittest.TestCase):
    def test_auth_modal_and_home_use_safe_app_redirect_and_allowlisted_sso_errors(self) -> None:
        auth_modal = (ROOT / "web" / "src" / "public" / "AuthModal.jsx").read_text(encoding="utf-8")
        home = (ROOT / "web" / "src" / "home.jsx").read_text(encoding="utf-8")

        self.assertIn("safeAppRedirectPath", auth_modal)
        self.assertNotIn("nextUrl.startsWith('/app')", auth_modal)

        self.assertIn("safeAppRedirectPath", home)
        self.assertNotIn("params.get('next').startsWith('/app')", home)
        self.assertNotIn("`Microsoft 365 sign-in failed (${ssoErr}).`", home)
        self.assertIn("SSO_ERROR_MESSAGES", home)

    def test_service_worker_skips_no_store_and_redirects_and_purges_stale_caches(self) -> None:
        sw = (ROOT / "web" / "public" / "sw.js").read_text(encoding="utf-8")
        self.assertNotIn("['/app', '/app/field-inspector']", sw)
        self.assertIn("!res.redirected", sw)
        self.assertIn("no-store", sw)
        self.assertIn("caches.keys()", sw)
        self.assertIn("caches.delete(k)", sw)


if __name__ == "__main__":
    unittest.main()
