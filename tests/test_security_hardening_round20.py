# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Regression tests for Round 20 comprehensive security review fixes."""
import ast
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))


class SecurityAuditRound20StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 20 security hardening."""

    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_agenda_packet_enforces_page_cap_csv_cell_cap_and_sanitizes_embed_errors(self):
        """Agenda packet builder must cap total pages and CSV cells and never leak raw embed exceptions."""
        src = self._read("api/app/agenda_pdf/packet_and_minutes.py")
        self.assertIn("_MAX_PACKET_HTML_CHARS = ", src)
        self.assertIn("_render_csv_body_html(raw)", src)
        table_src = self._read("api/app/agenda_pdf/doc_renderers.py")
        self.assertIn("_MAX_CELL_CHARS = 1000", table_src)
        self.assertIn("[:_MAX_CELL_CHARS] for c in islice(row, _MAX_TABLE_COLS)", table_src)
        self.assertIn("trimmed = [_row_cells(r) for r in trimmed]", table_src)
        self.assertIn("embedded_chars >= _MAX_PACKET_HTML_CHARS", src)
        self.assertNotIn("{_esc(str(exc))}", src)
        self.assertNotIn("Could not embed attachment: {exc}", src)
        self.assertNotIn("Could not embed document: {exc}", src)

    def test_public_endpoints_bound_query_params_and_validate_program_email(self):
        """Public calendar programs, complaints download, and unsubscribe must bound inputs."""
        cal_src = self._read("api/app/calendar_programs.py")
        self.assertIn('category: str = Query("", max_length=80)', cal_src)
        self.assertIn('registration_number: str = Query(..., min_length=3, max_length=64)', cal_src)
        self.assertIn("max_length=254", cal_src)
        self.assertIn("validate_optional_email", cal_src)

        enf_src = self._read("api/app/complaints/enforcement.py")
        self.assertIn('complaint_number: str = Query("", max_length=64)', enf_src)
        self.assertIn("obj.read(MAX_COMPLAINT_DOC_BYTES + 1)", enf_src)
        self.assertNotIn("raw = obj.read()", enf_src)

        sub_src = self._read("api/app/subscriptions.py")
        self.assertIn('token: str = Query(..., min_length=8, max_length=128)', sub_src)

    def test_codification_storage_reads_url_validation_bounds_and_demo_guards(self):
        """Codification routes and bulk workers must bound reads, validate source_pdf_url, and enforce demo guards."""
        routes_src = self._read("api/app/codification/routes.py")
        self.assertIn("def _read_storage_limited(", routes_src)
        self.assertIn("def _validate_optional_source_pdf_url(", routes_src)
        self.assertIn("_MAX_CODIF_IMAGE_BYTES = 10 * 1024 * 1024", routes_src)
        self.assertNotIn("raw = obj.read()", routes_src)
        self.assertNotIn("data = obj.read()", routes_src)

        imp_src = self._read("api/app/codification/bulk_import.py")
        self.assertIn("obj.read(MAX_CODE_PDF_BYTES + 1)", imp_src)
        self.assertNotIn("data = obj.read()", imp_src)
        self.assertIn('require_not_demo_mode("Importing code tree")', imp_src)
        self.assertIn("chapters: list[dict] = Field(..., max_length=200)", imp_src)

        wrk_src = self._read("api/app/codification/bulk_workers.py")
        self.assertIn("obj.read(MAX_CODE_PDF_BYTES + 1)", wrk_src)
        self.assertNotIn("data = obj.read()", wrk_src)
        self.assertIn("section_ids: list[int] = Field(..., max_length=500)", wrk_src)
        self.assertIn('require_not_demo_mode("Bulk code section modification")', wrk_src)

    def test_outbound_http_reads_bounded_and_stripe_errors_sanitized(self):
        """AI providers, Stripe, OIDC SSO, and print-mail outbound HTTP reads must be bounded."""
        ai_src = self._read("api/app/ai_assistant/providers.py")
        self.assertIn("_MAX_UPSTREAM_JSON_BYTES", ai_src)
        self.assertIn("_MAX_UPSTREAM_ERR_BYTES", ai_src)
        self.assertNotIn("resp.read()", ai_src)
        self.assertNotIn("exc.read()", ai_src)

        pay_src = self._read("api/app/payments/schema.py")
        self.assertIn("_MAX_STRIPE_RESP_BYTES", pay_src)
        self.assertIn("_MAX_STRIPE_ERR_BYTES", pay_src)
        self.assertNotIn("resp.read()", pay_src)
        self.assertNotIn("e.read()", pay_src)
        self.assertIn('detail="Payment provider rejected the request"', pay_src)
        self.assertNotIn('detail=f"Stripe error:', pay_src)

        sso_src = self._read("api/app/sso.py")
        self.assertIn("_MAX_OIDC_RESP_BYTES = 1024 * 1024", sso_src)
        self.assertNotIn("resp.read()", sso_src)
        self.assertIn('next: str = Query("/app", max_length=512)', sso_src)
        self.assertIn('code: str = Query("", max_length=4096)', sso_src)
        self.assertIn('state: str = Query("", max_length=256)', sso_src)
        self.assertIn('error: str = Query("", max_length=128)', sso_src)

        util_src = self._read("api/app/utilities.py")
        self.assertIn("_MAX_PRINT_MAIL_RESP_BYTES = 1024 * 1024", util_src)
        self.assertIn("_MAX_PRINT_MAIL_ERR_BYTES = 65536", util_src)
        self.assertNotIn("resp.read()", util_src)
        self.assertNotIn("exc.read()", util_src)

    def test_utilities_models_bounded_and_emails_validated(self):
        """Utilities endpoints must validate customer_email and enforce Pydantic bounds."""
        util_src = self._read("api/app/utilities.py")
        self.assertIn("def _validate_optional_email(", util_src)
        self.assertIn("water_tiers: list[WaterTierIn] = Field(default_factory=list, max_length=50)", util_src)
        self.assertIn("fixed_charges: list[FixedChargeIn] = Field(default_factory=list, max_length=50)", util_src)
        self.assertIn("meter_readings: list[MeterReadingIn] = Field(default_factory=list, max_length=20)", util_src)
        self.assertIn("line_items_override: list[LineItemOverrideIn] | None = Field(default=None, max_length=100)", util_src)
        tree = ast.parse(util_src)
        for fn_name in (
            "create_utility_account",
            "update_utility_account",
            "generate_utility_bill",
            "transfer_utility_account",
            "apply_for_utility_account",
        ):
            fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            fn_src = ast.get_source_segment(util_src, fn) or ""
            self.assertIn("_validate_optional_email(", fn_src, f"Missing email validation in {fn_name}")

    def test_staff_search_and_filter_query_params_bounded(self):
        """Audit, PDF remediate, complaints assets/public, and gallery must bound query params."""
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/audit.py"))
        self.assertIn('target_type: str = Query("", max_length=64)', self._read("api/app/audit.py"))
        self.assertIn('module: str = Query("all", max_length=64)', self._read("api/app/pdf_remediate.py"))
        self.assertIn('category: str = Query("", max_length=100)', self._read("api/app/complaints/assets.py"))
        self.assertIn('status: str = Query("", max_length=32)', self._read("api/app/complaints/assets.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/complaints/public.py"))
        self.assertIn('status: str = Query("", max_length=32)', self._read("api/app/complaints/public.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/gallery.py"))


class SecurityAuditRound20RuntimeTests(unittest.TestCase):
    """Runtime tests for Round 20 helpers and rate-limit rules."""

    def test_subscriptions_unsubscribe_rate_limit_rule(self):
        from app.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/subscriptions/unsubscribe")
        self.assertIsNotNone(rule)
        self.assertLessEqual(rule[1], 30)


if __name__ == "__main__":
    unittest.main()

