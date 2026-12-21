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

"""Regression tests and structural CI guards for Round 7 security review fixes."""

from __future__ import annotations

import ast
import socket
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
API_APP = API_ROOT / "app"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityAuditRound7Tests(unittest.TestCase):
    def test_invariant_sensitive_modules_require_configured_base_url(self):
        """Auth, SSO, subscriptions, payments, and integrations must require configured base URL."""
        targets = (
            "api/app/sso.py",
            "api/app/auth.py",
            "api/app/subscriptions.py",
            "api/app/payments/stripe_routes.py",
            "api/app/integrations.py",
        )
        for rel in targets:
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

    def test_invariant_platform_token_revocation_is_global_public_schema(self):
        """revoked_platform_tokens must always be schema-qualified in public and accessed via raw_connection()."""
        auth_src = (API_APP / "auth.py").read_text(encoding="utf-8")
        for lineno, line in enumerate(auth_src.splitlines(), start=1):
            if "revoked_platform_tokens" in line:
                self.assertIn(
                    "public.revoked_platform_tokens",
                    line,
                    f"api/app/auth.py:{lineno} references revoked_platform_tokens without public. schema qualifier",
                )
        verify_block = auth_src.split("def _verify_platform_token(", 1)[1].split("def require_not_demo_mode(", 1)[0]
        self.assertIn("raw_connection()", verify_block)
        self.assertNotIn("pool.connection()", verify_block)

        logout_block = auth_src.split("def logout(", 1)[1].split("def me(", 1)[0]
        self.assertIn("_revoke_platform_token(token)", logout_block)
        revoke_block = auth_src.split("def _revoke_platform_token(", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("raw_connection()", revoke_block)

    def test_round7_static_guards(self):
        item_docs = (API_APP / "agendas" / "item_documents.py").read_text(encoding="utf-8")
        adopt_block = item_docs.split("def adopt_ordinance_to_code(", 1)[1].split("class ArchiveToRecordsIn", 1)[0]
        self.assertIn('has_permission(user, "codification.manage")', adopt_block)
        archive_block = item_docs.split("def archive_agenda_item_to_records(", 1)[1].split("def update_document(", 1)[0]
        self.assertIn('has_permission(user, "records.manage")', archive_block)

        storage_admin = (API_APP / "backup" / "storage_admin.py").read_text(encoding="utf-8")
        collect_block = storage_admin.split("def _collect_referenced_keys(", 1)[1].split("def _strip_tenant_prefix(", 1)[0]
        self.assertGreaterEqual(collect_block.count("tenant_object_key(raw_key)"), 2)

        stripe_src = (API_APP / "payments" / "stripe_routes.py").read_text(encoding="utf-8")
        webhook_block = stripe_src.split("async def stripe_webhook(", 1)[1]
        self.assertIn("resolve_active_tenant_by_slug(raw_slug)", webhook_block)

        notices_src = (API_APP / "notices.py").read_text(encoding="utf-8")
        upload_block = notices_src.split("async def upload_notice_attachment(", 1)[1].split("def download_notice_attachment(", 1)[0]
        self.assertIn("validate_document_upload(", upload_block)
        storage_src = (API_APP / "storage.py").read_text(encoding="utf-8")
        self.assertIn('raw.startswith(b"%PDF-")', storage_src)
        self.assertIn('raw.startswith(b"\\x89PNG\\r\\n\\x1a\\n")', storage_src)
        self.assertIn('raw.startswith(b"\\xff\\xd8\\xff")', storage_src)

        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        nginx_src = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        self.assertIn("records/requests/public-download/[^/]+", nginx_src)
        records_src = (API_APP / "records.py").read_text(encoding="utf-8")
        self.assertIn("secrets.token_hex(6).upper()", records_src)

    def test_rate_limit_covers_foia_public_download(self):
        from app.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/records/requests/public-download/PRR-2026-0001-ABCDEF123456")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/records/requests/public-download")


class SecurityAuditRound7SSRFTests(unittest.TestCase):
    def test_is_public_ip_rejects_ipv4_mapped_and_non_global_ips(self):
        from app.external_search import _is_public_ip

        for bad in (
            "::ffff:127.0.0.1",
            "::ffff:10.0.0.1",
            "::ffff:192.168.1.5",
            "100.64.0.1",
            "127.0.0.1",
            "0.0.0.0",
            "::1",
            "fe80::1",
        ):
            self.assertFalse(_is_public_ip(bad), f"Expected _is_public_ip({bad!r}) to be False")

        for good in ("93.184.216.34", "1.1.1.1", "2606:2800:220:1:248:1893:25c8:1946"):
            self.assertTrue(_is_public_ip(good), f"Expected _is_public_ip({good!r}) to be True")

    def test_ssrf_safe_urlopen_pins_validated_ip(self):
        """ssrf_safe_urlopen must connect strictly to the validated IP without re-resolving DNS."""
        from app.external_search import ssrf_safe_urlopen

        dns_calls = 0

        def fake_getaddrinfo(host, port, *args, **kwargs):
            nonlocal dns_calls
            dns_calls += 1
            if dns_calls == 1:
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))]
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]

        connected_targets: list[tuple[str, int]] = []

        def fake_create_connection(address, *args, **kwargs):
            connected_targets.append(address)
            raise OSError("stop-after-capture")

        with mock.patch("app.external_search.socket.getaddrinfo", side_effect=fake_getaddrinfo), mock.patch(
            "app.external_search.socket.create_connection", side_effect=fake_create_connection
        ):
            with self.assertRaises((OSError, urllib.error.URLError)):
                ssrf_safe_urlopen("http://example.org/hook", timeout=2, max_redirects=0)

        self.assertEqual(dns_calls, 1)
        self.assertEqual(connected_targets, [("93.184.216.34", 80)])


if __name__ == "__main__":
    unittest.main()
