"""Regression tests for Round 12 comprehensive security review fixes."""
import ast
import importlib.util
import io
from pathlib import Path
import sys
import unittest
from unittest import mock
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

_HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None


class SecurityAuditRound12StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 12 security hardening."""

    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_public_forms_cap_payload_and_throttle_confirm_email(self):
        """Public form submissions must cap JSONB payload size/keys and throttle confirmation emails."""
        src = self._read("api/app/forms.py")
        self.assertIn("_MAX_FORM_RESPONSES_BYTES", src)
        self.assertIn("_MAX_FORM_RESPONSE_KEYS", src)
        self.assertIn('submitter_name: str = Field("", max_length=160)', src)
        self.assertIn('submitter_email: str = Field("", max_length=200)', src)
        self.assertIn("check_public_confirm_email_rate_limit(", src)
        self.assertNotIn("Hello {sname or 'Resident'}", src)

    def test_public_tracking_numbers_have_entropy_and_redact_staff_notes(self):
        """Reservations, program registrations, and work orders must add random entropy and redact staff_notes."""
        cal_src = self._read("api/app/calendar_mod.py")
        self.assertIn("RES-{year}-{res_id:04d}-{secrets.token_hex(4).upper()}", cal_src)
        self.assertIn("check_public_confirm_email_rate_limit(", cal_src)
        tree = ast.parse(cal_src)
        lookup_fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "lookup_public_reservation"
        )
        lookup_src = ast.get_source_segment(cal_src, lookup_fn) or ""
        self.assertNotIn("staff_notes", lookup_src)

        prog_src = self._read("api/app/calendar_programs.py")
        self.assertIn("REG-{yr}-{reg_id:04d}-{secrets.token_hex(4).upper()}", prog_src)
        self.assertIn("check_public_confirm_email_rate_limit(", prog_src)
        self.assertNotIn("Hello {participant_name}", prog_src)

        comp_src = self._read("api/app/complaints/public.py")
        self.assertIn("WO-{yr}-{row[0]:04d}-{secrets.token_hex(4).upper()}", comp_src)

    def test_doc_renderers_stream_bounds_zip_and_restricts_weasyprint_url_fetcher(self):
        """doc_renderers.py must stream-bound ZIP reads, validate XLSX budgets, and restrict WeasyPrint URLs."""
        src = self._read("api/app/agenda_pdf/doc_renderers.py")
        self.assertIn('with zf.open(info, "r") as fh:', src)
        self.assertNotIn("return zf.read(info)", src)
        self.assertIn("def _validate_zip_archive_budget(", src)
        self.assertIn("_validate_zip_archive_budget(data)", src)
        self.assertIn("def _restricted_weasyprint_url_fetcher(", src)
        self.assertIn("url_fetcher=_restricted_weasyprint_url_fetcher", src)

    def test_pdf_remediate_bounds_reads_checks_tenant_and_blocks_finalized_agendas(self):
        """pdf_remediate.py must cap storage reads, verify tenant prefix, and guard finalized agendas."""
        src = self._read("api/app/pdf_remediate.py")
        self.assertIn("def _read_bounded_storage_pdf(", src)
        self.assertIn("def _is_key_in_current_tenant(", src)
        self.assertIn("_is_key_in_current_tenant(row[0])", src)
        self.assertIn("_require_agenda_not_finalized(", src)
        self.assertNotIn("raw = obj.read()", src)

    def test_stripe_checkout_rejects_rolled_over_and_certified_to_tax_bills(self):
        """Stripe checkout must reject rolled_over and certified_to_tax utility bills."""
        src = self._read("api/app/payments/stripe_routes.py")
        self.assertIn('if row[6] == "rolled_over":', src)
        self.assertIn('if row[6] == "certified_to_tax":', src)

    def test_codification_bulk_workers_enforces_demo_mode_on_external_fetches(self):
        """External PDF fetching in codification bulk workers must enforce require_not_demo_mode."""
        src = self._read("api/app/codification/bulk_workers.py")
        self.assertGreaterEqual(src.count("require_not_demo_mode("), 2)

    def test_nginx_configs_preserve_forwarded_proto_and_cap_public_bodies(self):
        """Both nginx configs must map $forwarded_proto consistently, cap public bodies, and rate-limit program lookup."""
        prod = self._read("web/nginx.conf")
        self.assertIn("geo $realip_remote_addr $trusted_proxy", prod)
        self.assertIn('map "$trusted_proxy:$http_x_forwarded_proto" $forwarded_proto', prod)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", prod)
        self.assertNotIn("proxy_set_header X-Forwarded-Proto $scheme;", prod)
        self.assertIn("client_max_body_size 128k;", prod)

        demo = self._read("web/nginx.demo.conf")
        self.assertIn("geo $realip_remote_addr $trusted_proxy", demo)
        self.assertIn('map "$trusted_proxy:$http_x_forwarded_proto" $forwarded_proto', demo)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", demo)
        self.assertNotIn("proxy_set_header X-Forwarded-Proto $scheme;", demo)
        self.assertIn("calendar/programs/registrations/public-lookup", demo)

    def test_rate_limit_covers_reservation_lookup_and_pdf_endpoints(self):
        """App-level rate_limit.py must cover reservation public lookup and heavy PDF/OCR endpoints."""
        src = self._read("api/app/rate_limit.py")
        self.assertIn('("GET", "/api/calendar/reservations/public-lookup"', src)
        self.assertIn('("POST", "/api/pdf/check"', src)
        self.assertIn('("POST", "/api/pdf/remediate"', src)
        self.assertIn('("POST", "/api/pdf/accessible-html"', src)

    def test_ready_endpoint_enforces_local_probe_or_auth(self):
        """GET /api/ready must require authentication for non-local requests."""
        src = self._read("api/app/main.py")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "readiness"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("is_local_probe", fn_src)
        self.assertIn("auth.current_user(request)", fn_src)

    def test_ai_add_permit_fee_validates_entry_type_and_finite_amount(self):
        """AI add_permit_fee tool must enforce finite bounded amounts and allowlisted entry_type."""
        src = self._read("api/app/ai_tools_ext/exec_civic.py")
        self.assertIn("math.isfinite(amt)", src)
        self.assertIn('{"fee", "payment", "refund", "waiver", "adjustment"}', src)


class SecurityAuditRound12RuntimeTests(unittest.TestCase):
    """Runtime unit tests for Round 12 fixes (no external DB required)."""

    def test_rate_limit_matches_new_rules(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/calendar/reservations/public-lookup"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/check"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/remediate"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/accessible-html"))

    @unittest.skipUnless(_HAS_FASTAPI, "Requires FastAPI and backend dependencies")
    def test_zip_budget_and_weasyprint_url_fetcher_guards(self):
        from app.agenda_pdf.doc_renderers import (
            _read_zip_xml,
            _restricted_weasyprint_url_fetcher,
            _validate_zip_archive_budget,
        )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("xl/sheet1.xml", b"A" * 2048)
        raw_zip = buf.getvalue()

        with self.assertRaises(ValueError):
            _validate_zip_archive_budget(raw_zip, max_member_bytes=1024, max_total_bytes=4096)
        with self.assertRaises(ValueError):
            _validate_zip_archive_budget(raw_zip, max_member_bytes=4096, max_total_bytes=1024)
        _validate_zip_archive_budget(raw_zip, max_member_bytes=4096, max_total_bytes=4096)

        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            with mock.patch("app.agenda_pdf.doc_renderers._MAX_XML_MEMBER_BYTES", 1024):
                with self.assertRaises(ValueError):
                    _read_zip_xml(zf, "xl/sheet1.xml")

        for blocked_url in (
            "file:///sample/local.txt",
            "http://example.invalid/resource",
            "https://example.com/pixel.png",
            "ftp://example.com/file",
        ):
            with self.assertRaises(ValueError):
                _restricted_weasyprint_url_fetcher(blocked_url)

    @unittest.skipUnless(_HAS_FASTAPI, "Requires FastAPI and backend dependencies")
    def test_pdf_remediate_tenant_key_guard(self):
        from app.pdf_remediate import _is_key_in_current_tenant
        from app.tenancy import tenant_context

        with tenant_context("default", "public"):
            self.assertTrue(_is_key_in_current_tenant("agendas/1/doc.pdf"))
            self.assertFalse(_is_key_in_current_tenant("tenants/city_a/agendas/1/doc.pdf"))
            self.assertFalse(_is_key_in_current_tenant(""))

        with tenant_context("city_a", "tenant_city_a"):
            self.assertTrue(_is_key_in_current_tenant("tenants/city_a/agendas/1/doc.pdf"))
            self.assertFalse(_is_key_in_current_tenant("tenants/city_b/agendas/1/doc.pdf"))
            self.assertFalse(_is_key_in_current_tenant("agendas/1/doc.pdf"))

    @unittest.skipUnless(_HAS_FASTAPI, "Requires FastAPI and backend dependencies")
    def test_ai_add_permit_fee_rejects_invalid_inputs(self):
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        fake_conn = mock.MagicMock()
        fake_conn.execute.return_value.fetchone.return_value = (42, "issued")
        user = {"id": 1, "username": "clerk", "role": "admin"}

        for bad_args in (
            {"permit_number": "PRM-1", "amount_dollars": -10, "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": float("nan"), "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": float("inf"), "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": 2_000_000, "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": 50, "entry_type": "arbitrary_type", "description": "Bad"},
        ):
            res, action = execute_civic_ext_tool(fake_conn, "add_permit_fee", bad_args, user, "clerk")
            self.assertFalse(res["ok"])
            self.assertIsNone(action)


if __name__ == "__main__":
    unittest.main()
