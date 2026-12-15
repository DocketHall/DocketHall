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

"""Regression tests for consolidated security audit fixes."""

import io
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

try:
    import fastapi  # noqa: F401
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


class SecurityAuditStaticTests(unittest.TestCase):
    def test_nginx_hardening(self):
        prod = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8")
        demo = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8")
        headers = (ROOT / "web" / "security_headers.conf").read_text(encoding="utf-8")

        # Global client_max_body_size is 10m, raised only on backup/upload routes
        self.assertIn("client_max_body_size 10m;", prod)
        self.assertIn("set_real_ip_from 127.0.0.1;", prod)
        self.assertNotIn("set_real_ip_from 10.0.0.0/8;", prod)
        self.assertNotIn("set_real_ip_from 172.16.0.0/12;", prod)
        self.assertNotIn("set_real_ip_from 192.168.0.0/16;", prod)
        self.assertIn("geo $realip_remote_addr $trusted_proxy", prod)
        self.assertIn('proxy_set_header X-Tenant-Slug     "";', prod)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", prod)
        self.assertNotIn("$proxy_add_x_forwarded_for", prod)
        self.assertIn("location = /api/ready", prod)
        self.assertIn("auth_request /_auth;", prod)

        self.assertIn("real_ip_header X-Forwarded-For;", demo)
        self.assertIn('proxy_set_header X-Tenant-Slug     "";', demo)
        self.assertNotIn("$proxy_add_x_forwarded_for", demo)

        self.assertIn("Strict-Transport-Security", headers)
        self.assertIn("object-src 'none'", headers)
        self.assertIn("base-uri 'self'", headers)
        self.assertIn("form-action 'self'", headers)

    def test_docker_and_scripts_hardening(self):
        dockerfile = (ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        self.assertNotIn("--forwarded-allow-ips=*", dockerfile)

        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertNotIn('COOKIE_SECURE: "${COOKIE_SECURE:-false}"', stack)
        self.assertNotIn("chrislusf/seaweedfs:latest", stack)
        self.assertIn("attachable: false", stack)
        self.assertIn("cap_drop: [ALL]", stack)
        self.assertIn("SESSION_SECRET_FILE:", stack)

        upgrade = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        self.assertIn("O_NOFOLLOW", upgrade)
        self.assertIn("/var/log/civicdesk", upgrade)
        self.assertIn("CIVICDESK_VERIFY_GIT_SIG", upgrade)

        backup = (ROOT / "scripts" / "backup-offsite.sh").read_text(encoding="utf-8")
        self.assertIn("umask 077", backup)
        self.assertIn("chmod 700", backup)

        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("permissions:\n  contents: read", ci)

        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for pat in ("managed.env", "*.zip", "*.pem", "*.key", "*.bak"):
            self.assertIn(pat, gitignore)

    def test_csv_writer_not_used_raw_in_utilities_or_calendar_programs(self):
        for rel in ("api/app/utilities.py", "api/app/calendar_programs.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("csv.writer(", src, f"Raw csv.writer found in {rel}")

    def test_followup_security_static_guards(self):
        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("contextvars.copy_context()", integ_src)

        main_src = (ROOT / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"/api/utilities/mail-webhook"', main_src)
        self.assertNotIn('request.cookies.get("session")', main_src)
        self.assertIn("request.cookies.get(auth.SESSION_COOKIE)", main_src)

        bills_src = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        self.assertNotIn("meta = dict(r[23])", bills_src)
        self.assertIn("meta = dict(r[24])", bills_src)

        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertNotIn("NET_BIND_SERVICE", stack)
        self.assertIn("target: 8080", stack)
        self.assertIn("cap_add: [CHOWN, DAC_OVERRIDE, FOWNER, SETUID, SETGID]", stack)

        demo_headers = (ROOT / "web" / "security_headers.demo.conf").read_text(encoding="utf-8")
        self.assertIn("Strict-Transport-Security $hsts_header", demo_headers)
        self.assertIn("object-src 'none'", demo_headers)
        self.assertIn("base-uri 'self'", demo_headers)
        self.assertIn("form-action 'self'", demo_headers)

        for rel in ("web/nginx.conf", "web/nginx.demo.conf"):
            conf = (ROOT / rel).read_text(encoding="utf-8")
            auth_block = conf.split("location = /_auth {", 1)[1].split("}", 1)[0]
            self.assertIn("proxy_set_header Host", auth_block)
            self.assertIn('proxy_set_header X-Tenant-Slug     "";', auth_block)

        obs_src = (ROOT / "api" / "app" / "observability.py").read_text(encoding="utf-8")
        self.assertIn("ssrf_safe_urlopen", obs_src)
        self.assertNotIn("urllib.request.urlopen(", obs_src)

        sub_src = (ROOT / "api" / "app" / "subscriptions.py").read_text(encoding="utf-8")
        self.assertIn("ssrf_safe_urlopen", sub_src)
        self.assertNotIn("_urlreq.urlopen(", sub_src)

        ten_src = (ROOT / "api" / "app" / "tenancy.py").read_text(encoding="utf-8")
        self.assertNotIn('f"CREATE SCHEMA IF NOT EXISTS {schema}"', ten_src)
        self.assertIn('sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema))', ten_src)

        dockerfile = (ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("Acquire::http::Pipeline-Depth=0", dockerfile)

    def test_round2_security_audit_static_guards(self):
        search_src = (ROOT / "api" / "app" / "search.py").read_text(encoding="utf-8")
        self.assertIn("get_app_base_url(request, require_configured=True)", search_src)
        self.assertNotIn('request.headers.get("x-forwarded-proto")', search_src)

        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn('raw_proto in ("http", "https")', integ_src)
        self.assertIn('_read_env_or_file("SMTP_PASSWORD")', integ_src)

        for rel in ("api/app/agendas/backlog.py", "api/app/agendas/item_documents.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn('_SAFE_NAME_RE.sub("_", raw_base)', src)
            self.assertNotIn('headers={"Content-Disposition": f\'{disp}; filename="{filename}"\'', src)

        civic_tabs = (ROOT / "web" / "src" / "public" / "CivicRecordsPublicTabs.jsx").read_text(encoding="utf-8")
        self.assertIn("isExternalHttpUrl(s.payment_url)", civic_tabs)
        self.assertIn("safeHttpUrl(s.fee_schedule_url)", civic_tabs)

        ai_helpers = (ROOT / "api" / "app" / "ai_assistant" / "tool_helpers.py").read_text(encoding="utf-8")
        self.assertIn("SlidingWindowLimiter()", ai_helpers)

        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        nginx_conf = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        for pat in (
            "agendas/public/[0-9]+/(comments|speakers)",
            "calendar/programs/[0-9]+/register",
            "gallery/public/photos/[0-9]+/like",
            "ai/public/command",
            "location = /api/ai/public/command/stream",
        ):
            self.assertIn(pat, nginx_conf)

        archive_src = (ROOT / "api" / "app" / "backup" / "archive.py").read_text(encoding="utf-8")
        self.assertNotIn('f"TRUNCATE TABLE {', archive_src)
        self.assertIn('sql.SQL("TRUNCATE TABLE {} RESTART IDENTITY CASCADE")', archive_src)

        upgrade_src = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        self.assertIn("${CIVICDESK_VERIFY_GIT_SIG:-true}", upgrade_src)

        ten_src = (ROOT / "api" / "app" / "tenancy.py").read_text(encoding="utf-8")
        self.assertIn('_read_env_or_file("PLATFORM_ADMIN_TOKEN")', ten_src)

        prov_src = (ROOT / "api" / "app" / "ai_assistant" / "providers.py").read_text(encoding="utf-8")
        self.assertIn('_read_env_or_file("GEMINI_API_KEY")', prov_src)

        stack_src = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        for var in (
            "PLATFORM_ADMIN_TOKEN_FILE:",
            "SESSION_SECRET_FILE:",
            "SMTP_PASSWORD_FILE:",
            "GEMINI_API_KEY_FILE:",
            "PLATFORM_SUPPORT_PASSWORD_FILE:",
        ):
            self.assertIn(var, stack_src)

    def test_round3_security_audit_static_guards(self):
        rtc_src = (ROOT / "web" / "src" / "core" / "RichTextContent.jsx").read_text(encoding="utf-8")
        self.assertEqual(rtc_src.count("s.startsWith('//')"), 2)

        notices_src = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        self.assertIn("raw_fname = os.path.basename(", notices_src)
        self.assertIn('re.sub(r"[^A-Za-z0-9._-]+", "_", raw_fname).strip("._")', notices_src)

        util_src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn('re.sub(r"[^A-Za-z0-9._-]+", "_", batch_id.strip()).strip("._") or "batch"', util_src)
        self.assertIn('_read_env_or_file("PRINT_MAIL_WEBHOOK_SECRET")', util_src)

        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        demo_nginx = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        for pat in (
            "agendas/public/[0-9]+/(comments|speakers)",
            "calendar/programs/[0-9]+/register",
            "gallery/public/photos/[0-9]+/like",
            "ai/public/command",
            "location = /api/ai/public/command/stream",
        ):
            self.assertIn(pat, demo_nginx)

        pdf_rem = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertNotIn("f\"UPDATE {target['size_table']}", pdf_rem)
        self.assertIn('sql.SQL("UPDATE {} SET {} = %s, size_bytes = %s, sha256 = %s WHERE id = %s").format(', pdf_rem)

        sso_src = (ROOT / "api" / "app" / "sso.py").read_text(encoding="utf-8")
        self.assertNotIn("_OIDC_STATES", sso_src)
        self.assertNotIn("_STATE_LOCK", sso_src)
        self.assertIn('claims.get("nbf") is not None', sso_src)
        self.assertGreaterEqual(sso_src.count("delete_cookie(_STATE_COOKIE"), 3)

    def test_ssrf_safe_redirect_handler_blocks_non_public_targets(self):
        from app.external_search import _SSRFSafeRedirectHandler

        handler = _SSRFSafeRedirectHandler(allowed_hosts={"example.gov"}, max_redirects=2)
        with self.assertRaises(ValueError):
            handler.redirect_request(None, None, 302, "Found", {}, "http://localhost/internal")
        with self.assertRaises(ValueError):
            handler.redirect_request(None, None, 302, "Found", {}, "http://host.internal/path")

        no_redir = _SSRFSafeRedirectHandler(max_redirects=0)
        with self.assertRaises(ValueError):
            no_redir.redirect_request(None, None, 302, "Found", {}, "https://example.com/")


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in host Python")
class SecurityAuditRuntimeUnitTests(unittest.TestCase):
    def test_strip_tenant_prefix_rejects_backslash_and_control_chars(self):
        from app.tenancy import strip_tenant_prefix

        self.assertEqual(strip_tenant_prefix("tenants/acme/doc.pdf"), "doc.pdf")
        with self.assertRaises(ValueError):
            strip_tenant_prefix("tenants/acme\\doc.pdf")
        with self.assertRaises(ValueError):
            strip_tenant_prefix("tenants/acme/doc\x00.pdf")
        with self.assertRaises(ValueError):
            strip_tenant_prefix("tenants/acme/doc\n.pdf")

    def test_login_tracker_per_account_lockout(self):
        from app.rate_limit import LoginAttemptTracker

        tracker = LoginAttemptTracker(max_failures=5, account_max_failures=3, lockout_sec=60)
        for i in range(3):
            tracker.record_failure("admin", f"198.51.100.{i + 1}")
        self.assertGreater(tracker.is_locked("admin", "198.51.100.99"), 0)

    def test_rate_limit_rules_cover_public_and_payment_endpoints(self):
        from app.rate_limit import _RULES, match_rate_limit_rule

        paths = {p for _, p, _, _ in _RULES}
        for expected in (
            "/api/demo-login",
            "/api/auth/o365/login",
            "/api/auth/o365/callback",
            "/api/payments/checkout",
            "/api/payments/verify-session",
            "/api/payments/public/bill",
            "/api/ai/public/command",
        ):
            self.assertIn(expected, paths)
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/ai/public/command/stream"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/agendas/public/42/speakers"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/calendar/programs/7/register"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/gallery/public/photos/9/like"))

    def test_stripe_sig_checks_all_v1_signatures(self):
        import hashlib
        import hmac
        import time
        from app.payments.stripe_routes import _verify_stripe_sig

        ts = str(int(time.time()))
        payload = b'{"id":"evt_1"}'
        secret = "whsec_test_123"
        good_sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
        header = f"t={ts},v1=0000deadbeef,v1={good_sig}"
        self.assertTrue(_verify_stripe_sig(payload, header, secret))
        self.assertFalse(_verify_stripe_sig(payload, f"t={ts},v1=0000deadbeef", secret))

    def test_docx_xml_size_cap_and_defusedxml(self):
        from app.agenda_pdf.doc_renderers import _MAX_XML_MEMBER_BYTES, _read_zip_xml

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", b"a" * (_MAX_XML_MEMBER_BYTES + 1))
        buf.seek(0)
        with zipfile.ZipFile(buf, "r") as zf:
            with self.assertRaises(ValueError):
                _read_zip_xml(zf, "word/document.xml")

    def test_sso_tenant_id_validation_and_subject_keying(self):
        from app.sso import _subject_key, _validate_o365_tenant_id

        self.assertEqual(_validate_o365_tenant_id("common"), "common")
        self.assertEqual(
            _validate_o365_tenant_id("12345678-1234-1234-1234-1234567890ab"),
            "12345678-1234-1234-1234-1234567890ab",
        )
        with self.assertRaises(ValueError):
            _validate_o365_tenant_id("evil.com/path")
        self.assertEqual(_subject_key("tid-1", "oid-2"), "tid-1:oid-2")
