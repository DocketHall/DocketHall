"""Regression tests for Round 18 comprehensive security review fixes."""
import ast
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))


class SecurityAuditRound18StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 18 security hardening."""

    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_managed_hosting_redacts_integration_get_endpoints(self):
        """GET /google-cloud, /email, and /print-mail must redact host details under MANAGED_HOSTING."""
        src = self._read("api/app/integrations.py")
        tree = ast.parse(src)
        for fn_name in ("get_google_cloud_config", "get_email_config", "get_print_mail_config"):
            fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn("is_managed_hosting()", fn_src, f"Missing managed hosting check in {fn_name}")
            self.assertIn("is_platform_support", fn_src, f"Missing platform support bypass in {fn_name}")
            self.assertIn('"managed": True', fn_src, f"Missing redacted payload in {fn_name}")

    def test_password_reset_confirm_claims_token_atomically(self):
        """confirm_password_reset must claim the token via UPDATE ... RETURNING inside a transaction."""
        src = self._read("api/app/auth.py")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "confirm_password_reset")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("UPDATE password_reset_tokens SET used_at = now()", fn_src)
        self.assertIn("RETURNING user_id", fn_src)

    def test_auth_models_bounded_and_register_validates_email(self):
        """Auth input models must enforce max_length and registration must validate email format."""
        src = self._read("api/app/auth.py")
        self.assertIn("username: str = Field(..., max_length=128)", src)
        self.assertIn("email: str = Field(default=\"\", max_length=254)", src)
        self.assertIn("identifier: str = Field(..., max_length=254)", src)
        self.assertIn("token: str = Field(..., max_length=256)", src)
        self.assertIn("clean_email = validate_optional_email(body.email)", src)

    def test_stripe_webhook_caps_body_and_hardens_external_payment_url(self):
        """POST /api/payments/webhook must stream with 1 MiB cap; external_payment_url must block control chars and backslashes."""
        src = self._read("api/app/payments/stripe_routes.py")
        self.assertIn("MAX_STRIPE_WEBHOOK_BYTES = 1024 * 1024", src)
        self.assertIn("async for chunk in request.stream():", src)
        self.assertIn('raise HTTPException(status_code=413, detail="Webhook payload too large")', src)
        self.assertIn('"%5c"', src)
        self.assertIn("urllib.parse.urlsplit(new_ext_url)", src)

        nginx = self._read("web/nginx.conf")
        self.assertIn("location = /api/payments/webhook", nginx)
        self.assertIn("client_max_body_size 1m;", nginx)

    def test_codification_and_blog_rate_limits_and_full_pdf_caps(self):
        """Section PDF and blog RSS must be rate-limited; full code PDF must cap merged bytes/pages."""
        nginx = self._read("web/nginx.conf")
        self.assertIn("codification/sections/[0-9]+/pdf", nginx)
        self.assertIn(r"blog/rss\.xml", nginx)

        codif = self._read("api/app/codification/routes.py")
        self.assertIn("max_attached_bytes = 100 * 1024 * 1024", codif)
        self.assertIn("max_attached_pages = 1000", codif)

    def test_public_query_params_and_permit_urls_hardened(self):
        """Remaining public search/lookup query params must enforce max_length; permit portal URLs must reject control chars."""
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/records.py"))
        self.assertIn('request_number: str = Query("", max_length=64)', self._read("api/app/records.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/blog/public.py"))
        self.assertIn('category: str = Query("", max_length=64)', self._read("api/app/blog/public.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/codification/routes.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/complaints/public.py"))
        self.assertIn('number: str = Query(..., min_length=3, max_length=64)', self._read("api/app/complaints/public.py"))
        self.assertIn('work_order_number: str = Query("", max_length=64)', self._read("api/app/complaints/public.py"))

        permits = self._read("api/app/permits/routes.py")
        self.assertIn('q: str = Query("", max_length=120)', permits)
        self.assertIn('"%5c" in raw_fee.lower()', permits)
        self.assertIn('"%5c" in raw_pay.lower()', permits)

    def test_pdf_error_sanitized_records_demo_guards_survey_cleanup_and_sso_error(self):
        """Verify sanitized PDF errors, DEMO_MODE guards on record uploads, survey cleanup, and SSO error bounding."""
        pdf_src = self._read("api/app/pdf_check.py")
        self.assertNotIn("Unable to parse PDF: {exc}", pdf_src)
        self.assertIn('detail="Unable to parse PDF document"', pdf_src)

        rec_src = self._read("api/app/records.py")
        self.assertIn('require_not_demo_mode("Uploading FOIA fulfillment files")', rec_src)
        self.assertIn('require_not_demo_mode("Uploading repository files")', rec_src)

        docs_src = self._read("api/app/permits/documents.py")
        self.assertIn("DELETE FROM property_surveys WHERE permit_id = %s AND object_key = %s", docs_src)

        sso_src = self._read("api/app/sso.py")
        self.assertIn('re.fullmatch(r"[A-Za-z0-9_-]{1,64}"', sso_src)


class SecurityAuditRound18StdlibTests(unittest.TestCase):
    """Stdlib-only runtime tests for Round 18 rate-limit rules."""

    def test_round18_rate_limit_rules(self):
        from app.rate_limit import match_rate_limit_rule

        for method, path in (
            ("GET", "/api/codification/sections/42/pdf"),
            ("GET", "/api/blog/rss.xml"),
        ):
            self.assertIsNotNone(match_rate_limit_rule(method, path), f"Missing rule for {method} {path}")


if __name__ == "__main__":
    unittest.main()
