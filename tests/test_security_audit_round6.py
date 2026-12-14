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

"""Regression tests and structural CI guards for Round 6 security review fixes."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
API_APP = API_ROOT / "app"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

try:
    import fastapi  # noqa: F401
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


class SecurityAuditRound6Tests(unittest.TestCase):
    def test_invariant_all_relative_imports_resolve_under_api_app(self):
        """Every relative import in api/app must resolve to a real module or package."""
        broken: list[str] = []
        for path in sorted(API_APP.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom) or not node.level:
                    continue
                base = path.parent
                for _ in range(node.level - 1):
                    base = base.parent
                if node.module:
                    target = base.joinpath(*node.module.split("."))
                    exists = (
                        target.with_suffix(".py").is_file()
                        or (target / "__init__.py").is_file()
                    )
                    if not exists:
                        broken.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}: "
                            f"from {'.' * node.level}{node.module} import ..."
                        )
        self.assertEqual(broken, [], f"Broken relative imports in api/app: {broken}")

    def test_invariant_sso_and_auth_require_configured_base_url(self):
        """SSO and auth modules must never call get_app_base_url without require_configured=True."""
        for rel in ("api/app/sso.py", "api/app/auth.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=rel)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                if name != "get_app_base_url":
                    continue
                has_req = any(
                    kw.arg == "require_configured"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                    for kw in node.keywords
                )
                self.assertTrue(
                    has_req,
                    f"{rel}:{node.lineno} calls get_app_base_url() without require_configured=True",
                )

    def test_round6_static_guards(self):
        notif_src = (API_APP / "notifications.py").read_text(encoding="utf-8")
        self.assertIn('auth.has_permission(user, "complaints.view_private")', notif_src)
        self.assertIn("is_anonymous", notif_src)

        integ_src = (API_APP / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("def _validate_smtp_host(", integ_src)
        self.assertIn("if not has_default_perm:\n        return False", integ_src)
        self.assertIn('def test_email_config(body: EmailTestIn, admin: dict = Depends(require_infra_admin)):', integ_src)

        backup_src = (API_APP / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        self.assertIn("_validate_and_resolve_public_url(s3_ep, resolve_dns=True)", backup_src)

        gallery_src = (API_APP / "gallery.py").read_text(encoding="utf-8")
        self.assertIn('for card in ("gallery", "blog", "pages")', gallery_src)

        blog_pub_src = (API_APP / "blog" / "public.py").read_text(encoding="utf-8")
        self.assertIn("from ..storage import get_object_or_404", blog_pub_src)
        self.assertNotIn("from .storage import get_object_or_404", blog_pub_src)
        self.assertIn('"X-Content-Type-Options": "nosniff"', blog_pub_src)

        vps_src = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertNotIn("chrislusf/seaweedfs:latest", vps_src)
        self.assertIn("chrislusf/seaweedfs:3.79", vps_src)

    def test_rate_limit_covers_public_write_and_lookup_endpoints(self):
        from app.rate_limit import match_rate_limit_rule

        for method, path in (
            ("POST", "/api/complaints/work-orders/public"),
            ("POST", "/api/payments/public/bills/contest"),
            ("GET", "/api/payments/bills/public-lookup"),
            ("GET", "/api/records/requests/public-lookup"),
            ("POST", "/api/blog/public/posts/12/comments"),
            ("POST", "/api/notices/public/7/respond"),
            ("POST", "/api/agendas/public/5/comments"),
        ):
            self.assertIsNotNone(
                match_rate_limit_rule(method, path),
                f"Expected rate-limit rule for {method} {path}",
            )


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in host Python")
class SecurityAuditRound6RuntimeTests(unittest.TestCase):
    def test_verify_password_rejects_oversized_input(self):
        from app.auth import hash_password, verify_password

        stored = hash_password("correct-horse-battery-staple")
        self.assertTrue(verify_password("correct-horse-battery-staple", stored))
        self.assertFalse(verify_password("x" * 2048, stored))

    def test_should_show_gavel_event_cannot_bypass_module_permission(self):
        from app.integrations import should_show_gavel_event

        routing = {"complaints_submitted": {"gavel_enabled": True, "user_ids": [42]}}
        self.assertFalse(should_show_gavel_event(routing, "complaints_submitted", 42, False))
        self.assertTrue(should_show_gavel_event(routing, "complaints_submitted", 42, True))
        self.assertFalse(should_show_gavel_event(routing, "complaints_submitted", 99, True))

    def test_validate_smtp_host_blocks_internal_targets(self):
        from app.integrations import _validate_smtp_host

        for bad in (
            "localhost",
            "127.0.0.1",
            "169.254.169.254",
            "10.0.0.5",
            "192.168.1.1",
            "metadata.google.internal",
            "db",
            "seaweedfs",
            "smtp://example.com",
        ):
            with self.assertRaises(ValueError, msg=f"Expected rejection for SMTP host {bad!r}"):
                _validate_smtp_host(bad, resolve_dns=False)


if __name__ == "__main__":
    unittest.main()
