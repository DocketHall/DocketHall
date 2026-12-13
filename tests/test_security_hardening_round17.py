"""Regression tests for Round 17 comprehensive security review fixes."""
import ast
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))


class SecurityAuditRound17StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 17 security hardening."""

    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_mail_webhook_caps_body_and_returns_uniform_401(self):
        """POST /api/utilities/mail-webhook must cap body size and return uniform 401 when secret is missing."""
        src = self._read("api/app/utilities.py")
        self.assertIn("MAX_MAIL_WEBHOOK_BYTES = 1024 * 1024", src)
        self.assertIn("async for chunk in request.stream():", src)
        self.assertIn('raise HTTPException(status_code=413, detail="Webhook payload too large")', src)
        self.assertNotIn("Print-and-mail webhook secret is not configured", src)

    def test_public_confirm_email_uses_tenant_scoped_helper(self):
        """All public confirmation email call sites must use tenant-scoped check_public_confirm_email_rate_limit."""
        rl_src = self._read("api/app/rate_limit.py")
        self.assertIn("def check_public_confirm_email_rate_limit(", rl_src)
        self.assertIn('f"{tenant}:{(email or \'\').strip().lower()}"', rl_src)
        for rel in (
            "api/app/subscriptions.py",
            "api/app/forms.py",
            "api/app/calendar_mod.py",
            "api/app/calendar_programs.py",
        ):
            src = self._read(rel)
            self.assertIn("check_public_confirm_email_rate_limit(", src, f"Missing helper in {rel}")

    def test_facility_reservation_approval_locks_facility_and_delete_blocks_paid(self):
        """update_reservation must lock facility FOR UPDATE in a transaction; delete_reservation must block paid."""
        src = self._read("api/app/calendar_mod.py")
        tree = ast.parse(src)
        upd_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "update_reservation")
        upd_src = ast.get_source_segment(src, upd_fn) or ""
        self.assertIn("conn.transaction()", upd_src)
        self.assertIn("reservable_facilities WHERE id = %s FOR UPDATE", upd_src)

        del_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "delete_reservation")
        del_src = ast.get_source_segment(src, del_fn) or ""
        self.assertIn("FOR UPDATE", del_src)
        self.assertIn('raise HTTPException(status_code=409, detail="Cannot delete a paid reservation")', del_src)

    def test_backup_policy_requires_infra_admin_and_sanitizes_offsite_errors(self):
        """GET /api/backup/policy must require infra admin and sanitize S3 error messages."""
        src = self._read("api/app/backup/offsite_and_demo.py")
        self.assertIn("def get_backup_policy(_: dict = Depends(require_infra_admin)):", src)
        self.assertNotIn("error_msg=str(exc)", src)
        self.assertIn("Offsite backup failed", src)

    def test_public_search_and_list_endpoints_bound_query_length(self):
        """Public search/directory/pages/notices endpoints must bound q with Query(..., max_length=200)."""
        for rel in (
            "api/app/search.py",
            "api/app/pages.py",
            "api/app/directory.py",
            "api/app/notices.py",
        ):
            src = self._read(rel)
            self.assertIn('Query("", max_length=200)', src, f"Missing q max_length in {rel}")

    def test_relative_url_validators_block_backslashes_and_bulletin_is_bounded(self):
        """Notices, quick links, bulletins, and share-card must reject backslashes/%5c/control chars."""
        for rel in ("api/app/notices.py", "api/app/pages.py", "api/app/subscriptions.py"):
            src = self._read(rel)
            self.assertIn('"%5c"', src, f"Missing %5c check in {rel}")
        sub_src = self._read("api/app/subscriptions.py")
        self.assertIn("def _validate_bulletin_link(", sub_src)
        self.assertIn("subject: str = Field(..., max_length=200)", sub_src)
        self.assertIn("body: str = Field(..., max_length=10000)", sub_src)

        search_src = self._read("api/app/search.py")
        self.assertIn('.replace("\\\\", "/")', search_src)

    def test_codification_demo_guard_and_webhook_error_sanitization(self):
        """import_code_pdfs must enforce demo mode and sanitize PDF upload warnings; webhooks must sanitize errors."""
        bulk_src = self._read("api/app/codification/bulk_import.py")
        self.assertIn('require_not_demo_mode("Bulk PDF code import")', bulk_src)
        self.assertNotIn("PDF upload failed ({exc})", bulk_src)

        wh_src = self._read("api/app/webhooks.py")
        self.assertNotIn("err_msg = str(exc)[:300]", wh_src)
        self.assertIn("Delivery failed (network or connection error)", wh_src)


class SecurityAuditRound17StdlibTests(unittest.TestCase):
    """Stdlib-only runtime tests for Round 17 rate-limit rules."""

    def test_round17_rate_limit_rules(self):
        from app.rate_limit import match_rate_limit_rule

        for method, path in (
            ("POST", "/api/utilities/mail-webhook"),
            ("GET", "/api/agendas/public/1/packet.pdf"),
            ("GET", "/api/agendas/public/42/minutes.pdf"),
            ("GET", "/api/public/transparency"),
            ("GET", "/api/public/performance"),
            ("GET", "/api/public/performance.csv"),
            ("GET", "/api/calendar/public/ics"),
        ):
            self.assertIsNotNone(match_rate_limit_rule(method, path), f"Missing rule for {method} {path}")


if __name__ == "__main__":
    unittest.main()
