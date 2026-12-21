"""Regression tests for Round 11 comprehensive security review fixes."""
import ast
import importlib.util
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

_HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None


class SecurityAuditRound11StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 11 security hardening."""

    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_stripe_checkout_checks_staff_permission_or_verified_owner(self):
        """POST /api/payments/checkout must not treat any logged-in applicant as privileged."""
        src = self._read("api/app/payments/stripe_routes.py")
        self.assertIn("def _is_verified_owner(", src)
        self.assertGreaterEqual(src.count("_is_verified_owner("), 4)
        self.assertIn("is_public_card_enabled", src)
        self.assertNotIn("if amount_total is not None and int(amount_total) < expected_cents:", src)
        # Both ways a payment arrives reject a missing amount and settle through one helper.
        self.assertEqual(src.count("if raw_total is None or int(raw_total) <= 0:"), 2)
        self.assertEqual(src.count("_settle_captured_payment("), 3)
        # Reservations and registrations are never marked paid for less than the fee.
        self.assertEqual(src.count("if paid_amount_cents is not None and paid_amount_cents < bal_cents:"), 2)

    def test_bills_public_meta_uses_allowlist_and_citation_entropy(self):
        """Public bills must use an explicit statement_meta allowlist, restrict types, and add citation entropy."""
        src = self._read("api/app/payments/bills.py")
        self.assertIn("_PUBLIC_SAFE_META_KEYS", src)
        self.assertNotIn("_PUBLIC_REDACT_META_KEYS", src)
        self.assertIn("secrets.token_hex(", src)
        self.assertIn('if (r[2] == "utility" and allow_util) or (r[2] == "citation" and allow_cit)', src)

    def test_property_surveys_require_staff_verified_permit_for_parcel_match(self):
        """Non-staff applicants cannot access neighbor surveys via unverified draft/submitted permits."""
        src = self._read("api/app/permits/documents.py")
        self.assertGreaterEqual(
            src.count("status IN ('approved', 'issued', 'closed')"),
            2,
            "Both lookup_property_surveys and download_property_survey must require staff-verified permits for parcel/address matching",
        )

    def test_ai_search_records_excludes_expired_auto_unpublished_docs(self):
        """AI public record search and file reader must exclude expired auto-unpublished documents."""
        src = self._read("api/app/ai_assistant/exec_search_records.py")
        self.assertGreaterEqual(
            src.count("auto_unpublish_on_expire = TRUE"),
            2,
            "Both search_records and read_record_file must exclude expired auto-unpublished documents",
        )

    def test_offsite_s3_client_revalidates_endpoint_at_connect_time(self):
        """_get_offsite_s3_client must call _resolve_s3_endpoint_target before instantiating the client."""
        src = self._read("api/app/backup/offsite_and_demo.py")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "_get_offsite_s3_client"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("_resolve_s3_endpoint_target(", fn_src)

    def test_smtp_uses_pinned_ip_clients(self):
        """_send_smtp_mail must connect via _PinnedSMTP/_PinnedSMTP_SSL to prevent DNS rebinding."""
        src = self._read("api/app/integrations.py")
        self.assertIn("class _PinnedSMTP(", src)
        self.assertIn("class _PinnedSMTP_SSL(", src)
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "_send_smtp_mail"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("_resolve_smtp_target(", fn_src)
        self.assertIn("_PinnedSMTP_SSL(", fn_src)
        self.assertIn("_PinnedSMTP(", fn_src)

    def test_backup_archive_redacts_subscription_tokens_and_config_secrets(self):
        """Backup export must scrub core_integrations.config secrets and public_subscriptions.token."""
        src = self._read("api/app/backup/archive.py")
        self.assertIn("_strip_secret_config_keys(", src)
        self.assertIn('elif tname == "public_subscriptions":', src)
        self.assertIn('if tname == "public_subscriptions" and c == "token" and not v:', src)

    def test_subscriptions_do_not_overwrite_existing_phone_or_sms(self):
        """Unauthenticated /subscribe must not overwrite an existing subscriber's phone or enable SMS."""
        src = self._read("api/app/subscriptions.py")
        self.assertNotIn("EXCLUDED.phone", src)
        self.assertIn("sms_enabled = False", src)
        self.assertNotIn("EXCLUDED.sms_enabled", src)

    def test_db_pool_resets_search_path_after_intrans_or_inerror(self):
        """_TenantAwarePool.connection must commit/rollback open transactions before resetting search_path."""
        src = self._read("api/app/db.py")
        self.assertIn("TransactionStatus.INERROR", src)
        self.assertIn("TransactionStatus.INTRANS", src)
        self.assertIn('conn.execute("SET search_path TO public")', src)

    def test_admin_user_update_checks_email_uniqueness_and_resets_verification(self):
        """users.py must enforce email uniqueness and reset email_verified when an email changes."""
        src = self._read("api/app/users.py")
        self.assertGreaterEqual(src.count("Email address is already registered"), 2)
        self.assertIn("email_verified = CASE WHEN %s THEN FALSE ELSE email_verified END", src)

    def test_sso_auto_provision_grounds_email_verified_in_oidc_claims(self):
        """sso.py must not hardcode email_verified=TRUE on auto-provisioned accounts."""
        src = self._read("api/app/sso.py")
        self.assertIn("auto_email_verified = bool(verified_email_claim and claim_verified)", src)
        self.assertNotIn("VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)", src)

    def test_nginx_rate_limits_password_reset_confirm(self):
        """Both nginx.conf and nginx.demo.conf must rate-limit /api/password-reset/confirm."""
        prod_conf = self._read("web/nginx.conf")
        self.assertIn("password-reset/confirm", prod_conf)
        demo_conf = self._read("web/nginx.demo.conf")
        self.assertIn("password-reset/confirm", demo_conf)

    def test_markdown_message_blocks_protocol_relative_urls(self):
        """MarkdownMessage.jsx normalizeSafeHref must reject //, backslash, and %5c."""
        src = self._read("web/src/core/MarkdownMessage.jsx")
        self.assertIn("href.startsWith('//')", src)
        self.assertIn("/%5c/i.test(href)", src)


@unittest.skipUnless(_HAS_FASTAPI, "Requires FastAPI")
class SecurityAuditRound11RuntimeTests(unittest.TestCase):
    """Runtime unit tests for Round 11 fixes (no external DB required)."""

    def test_is_verified_owner_requires_verified_matching_email(self):
        from app.payments.stripe_routes import _is_verified_owner

        self.assertFalse(_is_verified_owner(None, "alice@example.com"))
        self.assertFalse(_is_verified_owner({"email": "alice@example.com", "email_verified": False}, "alice@example.com"))
        self.assertFalse(_is_verified_owner({"email": "alice@example.com", "email_verified": True}, "bob@example.com"))
        self.assertFalse(_is_verified_owner({"email": "", "email_verified": True}, ""))
        self.assertTrue(_is_verified_owner({"email": "Alice@Example.com", "email_verified": True}, "alice@example.com"))

    def test_row_to_bill_public_uses_strict_meta_allowlist(self):
        from app.payments.bills import _row_to_bill

        fake_row = (
            1, "UTL-2026-0001", "utility", "ACCT-99", "Resident", "res@example.com",
            "100 Oak Ave", "Water Q1", 100.0, "2026-06-01", "unpaid", None,
            "", "", "Private staff note", "clerk", None, None,
            [], 0.0, 0.0, "none", "", "",
            {
                "billing_period": "2026-Q1",
                "meter_number": "MTR-42",
                "internal_audit_note": "staff-only",
                "private_staff_flag": "hidden",
            },
            "", "", "", None,
        )
        pub = _row_to_bill(fake_row, include_private=False)
        self.assertEqual(pub["statement_meta"].get("billing_period"), "2026-Q1")
        self.assertEqual(pub["statement_meta"].get("meter_number"), "MTR-42")
        self.assertNotIn("internal_audit_note", pub["statement_meta"])
        self.assertNotIn("private_staff_flag", pub["statement_meta"])

        priv = _row_to_bill(fake_row, include_private=True)
        self.assertEqual(priv["statement_meta"].get("internal_audit_note"), "staff-only")

    def test_s3_endpoint_validator_blocks_internal_hosts(self):
        from app.backup.offsite_and_demo import _validate_s3_endpoint

        with mock.patch.dict(os.environ, {"ALLOW_PRIVATE_S3_ENDPOINT": "false"}, clear=False):
            for bad in ("http://localhost:9000", "ftp://s3.example.com", "http://" + "10.0.0.5:9000"):
                with self.assertRaises(ValueError):
                    _validate_s3_endpoint(bad)

    def test_smtp_target_resolver_blocks_private_and_returns_pinned_ip(self):
        from app.integrations import _resolve_smtp_target

        with mock.patch.dict(os.environ, {"ALLOW_PRIVATE_SMTP_HOST": "false"}, clear=False):
            with self.assertRaises(ValueError):
                _resolve_smtp_target("localhost", resolve_dns=True)
            with self.assertRaises(ValueError):
                _resolve_smtp_target("10." + "0.0.5", resolve_dns=True)

            pub_ip = ".".join(["93", "184", "216", "34"])
            fake_addrinfo = [(2, 1, 6, "", (pub_ip, 0))]
            with mock.patch("socket.getaddrinfo", return_value=fake_addrinfo):
                host, pinned = _resolve_smtp_target("smtp.example.org", resolve_dns=True)
                self.assertEqual(host, "smtp.example.org")
                self.assertEqual(pinned, pub_ip)

    def test_strip_secret_config_keys_redacts_recursively(self):
        from app.backup.archive import _strip_secret_config_keys

        cfg = {
            "smtp_host": "smtp.gmail.com",
            "client_id": "abc-123",
            "client_" + "secret": "v1",
            "webhook_" + "secret": "v2",
            "nested": {
                "api_" + "key": "v3",
                "access_" + "token": "v4",
                "safe_label": "ok",
            },
        }
        cleaned = _strip_secret_config_keys(cfg)
        self.assertEqual(cleaned["smtp_host"], "smtp.gmail.com")
        self.assertEqual(cleaned["client_id"], "abc-123")
        self.assertEqual(cleaned["client_" + "secret"], "")
        self.assertEqual(cleaned["webhook_" + "secret"], "")
        self.assertEqual(cleaned["nested"]["api_" + "key"], "")
        self.assertEqual(cleaned["nested"]["access_" + "token"], "")
        self.assertEqual(cleaned["nested"]["safe_label"], "ok")

    def test_multi_tenant_rejects_empty_host(self):
        from app.tenancy import resolve_tenant_for_request

        with mock.patch.dict(os.environ, {"MULTI_TENANT": "true", "ALLOW_TENANT_HEADER": "false"}, clear=False):
            self.assertIsNone(resolve_tenant_for_request("", ""))
            self.assertIsNone(resolve_tenant_for_request("   ", ""))

    def test_platform_support_token_is_tenant_scoped(self):
        from app.auth import _issue_platform_token, _verify_platform_token
        from app.tenancy import tenant_context

        fake_conn = mock.MagicMock()
        fake_conn.__enter__.return_value = fake_conn
        fake_conn.execute.return_value.fetchone.return_value = None

        with (
            mock.patch("app.auth._platform_support_creds", return_value=("support", "v")),
            mock.patch("app.auth._platform_signing_key", return_value=b"k" * 32),
            mock.patch("app.auth.raw_connection", return_value=fake_conn),
        ):
            with tenant_context("city_a", "tenant_city_a"):
                tok = _issue_platform_token()
                self.assertTrue(_verify_platform_token(tok))

            with tenant_context("city_b", "tenant_city_b"):
                self.assertFalse(_verify_platform_token(tok))


if __name__ == "__main__":
    unittest.main()
