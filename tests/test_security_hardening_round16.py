"""Regression tests for Round 16 comprehensive security audit fixes."""
import ast
import importlib.util
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

_HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None
_HAS_PSYCOPG = importlib.util.find_spec("psycopg") is not None


class SecurityAuditRound16StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 16 security hardening."""

    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def _func_src(self, rel_path: str, func_name: str) -> str:
        src = self._read(rel_path)
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func_name
        )
        return ast.get_source_segment(src, fn) or ""

    def test_delete_permit_link_prevents_applicant_prerequisite_bypass(self):
        """Non-managers cannot delete prerequisite ('enables') links, post-draft links, or links to other owners' permits."""
        src = self._func_src("api/app/permits/routes.py", "delete_permit_link")
        self.assertIn('cur["status"] != "draft"', src)
        self.assertIn('(link[3] or "").lower() == "enables"', src)
        self.assertIn("SELECT applicant_user_id FROM permits WHERE id = %s", src)
        self.assertIn("INSERT INTO permit_activity_log", src)

    def test_public_complaint_log_and_records_avoid_n_plus_one_and_unbounded_reads(self):
        """Public complaint log must batch-fetch docs/activity with limit/offset; public records must filter/paginate in SQL."""
        comp_src = self._func_src("api/app/complaints/public.py", "public_complaint_log")
        self.assertIn("WHERE complaint_id = ANY(%s) AND is_confidential = FALSE", comp_src)
        self.assertIn("WHERE complaint_id = ANY(%s) AND is_internal = FALSE", comp_src)
        self.assertIn("LIMIT %s OFFSET %s", comp_src)
        self.assertNotIn("_fetch_docs(", comp_src)
        self.assertNotIn("_fetch_activity(", comp_src)

        rec_src = self._func_src("api/app/records.py", "list_public_records")
        self.assertIn("LIMIT %s OFFSET %s", rec_src)
        self.assertIn("safe_limit = max(1, min(int(limit), 500))", rec_src)

        rl_src = self._read("api/app/rate_limit.py")
        self.assertIn('"/api/complaints/public-log"', rl_src)
        self.assertIn('"/api/records/public"', rl_src)
        self.assertIn('"/api/payments/webhook"', rl_src)

    def test_pdf_remediate_and_codification_workers_do_not_leak_raw_exceptions(self):
        """PDF audit and codification bulk workers must log internally and return generic error messages."""
        pdf_src = self._func_src("api/app/pdf_remediate.py", "audit_stored_pdfs")
        self.assertIn("_MAX_AUDIT_TOTAL_BYTES", pdf_src)
        self.assertIn("limit: int = Query(50, ge=1, le=50)", pdf_src)
        self.assertIn("offset: int = Query(0, ge=0)", pdf_src)
        self.assertIn('"truncated": truncated', pdf_src)
        self.assertNotIn("str(exc)", pdf_src)

        linked_src = self._func_src("api/app/codification/bulk_workers.py", "_run_bulk_linked_worker")
        self.assertIn("Failed to fetch or parse PDF", linked_src)

        bulk_src = self._func_src("api/app/codification/bulk_workers.py", "_bulk_section_action_worker")
        self.assertIn("Conflict moving section {snum} to target chapter", bulk_src)
        self.assertIn("Failed to re-extract PDF", bulk_src)
        self.assertNotIn("Conflict moving {snum}: {exc}", bulk_src)

    def test_stripe_webhook_returns_uniform_400_on_pre_signature_failures(self):
        """Stripe webhook must not expose distinct 404/400 messages for tenant or config probing."""
        src = self._func_src("api/app/payments/stripe_routes.py", "stripe_webhook")
        self.assertNotIn("Unknown or inactive tenant", src)
        self.assertNotIn("Stripe not configured", src)
        self.assertNotIn("Stripe webhook secret is not configured", src)
        self.assertNotIn("Invalid Stripe signature", src)
        self.assertGreaterEqual(src.count('"Invalid Stripe webhook request"'), 4)

    def test_sso_uses_strict_next_url_sanitizer(self):
        """SSO login start must sanitize `next` via `_sanitize_next_url` blocking backslashes and scheme/netloc."""
        san_src = self._func_src("api/app/sso.py", "_sanitize_next_url")
        self.assertIn("urlsplit", san_src)
        self.assertIn("%5c", san_src)
        self.assertIn("parsed.scheme or parsed.netloc", san_src)

        start_src = self._func_src("api/app/sso.py", "o365_login_start")
        self.assertIn("_sanitize_next_url(next)", start_src)

    def test_historical_survey_upload_validates_parcel_before_storage_and_cleans_up(self):
        """upload_historical_survey must verify parcel existence before put_object and clean up on DB failure."""
        src = self._func_src("api/app/permits/documents.py", "upload_historical_survey")
        exists_idx = src.index("SELECT id FROM permit_parcels WHERE id = %s")
        put_idx = src.index("_storage().put_object(")
        self.assertLess(exists_idx, put_idx, "Parcel existence must be checked before S3 put_object")
        self.assertIn("_remove_storage_objects([obj_key])", src)

    def test_ai_tools_validate_amounts_and_enums_and_fix_foia_fee_column(self):
        """AI admin/civic tool executors must validate numeric amounts and enums, and update fee_estimate."""
        admin_src = self._func_src("api/app/ai_tools_ext/exec_admin.py", "execute_admin_ext_tool")
        self.assertIn("math.isfinite(amt_val)", admin_src)
        self.assertIn("math.isfinite(due_val)", admin_src)
        self.assertIn("valid_methods", admin_src)
        self.assertIn("valid_disputes", admin_src)

        civic_src = self._func_src("api/app/ai_tools_ext/exec_civic.py", "execute_civic_ext_tool")
        self.assertIn("valid_todo_statuses", civic_src)
        self.assertIn("CONTRACTOR_STATUSES", civic_src)
        self.assertIn("WO_STATUSES", civic_src)
        self.assertIn("WO_PRIORITIES", civic_src)
        self.assertIn("FOIA_STATUSES", civic_src)
        self.assertIn("fee_estimate = %s", civic_src)


class _DummyCursor:
    def __init__(self, row=None):
        self._row = row

    def fetchone(self):
        return self._row


class _DummyConn:
    def __init__(self, select_row=None, update_row=None):
        self._select_row = select_row
        self._update_row = update_row
        self.executed: list[tuple] = []

    def execute(self, query, params=()):
        self.executed.append((query, params))
        q_str = str(query)
        if "SELECT" in q_str.upper():
            return _DummyCursor(self._select_row)
        return _DummyCursor(self._update_row)


class SecurityAuditRound16RuntimeTests(unittest.TestCase):
    """Runtime unit tests for Round 16 fixes (no external DB required)."""

    def test_rate_limit_rules_match_round16_endpoints(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertEqual(
            match_rate_limit_rule("GET", "/api/complaints/public-log"),
            ("/api/complaints/public-log", 30, 60),
        )
        self.assertEqual(
            match_rate_limit_rule("GET", "/api/records/public"),
            ("/api/records/public", 30, 60),
        )
        self.assertEqual(
            match_rate_limit_rule("POST", "/api/payments/webhook"),
            ("/api/payments/webhook", 60, 60),
        )

    @unittest.skipUnless(_HAS_FASTAPI, "fastapi not installed in test env")
    def test_sso_sanitize_next_url_blocks_open_redirects(self):
        from app.sso import _sanitize_next_url

        # Valid relative paths
        self.assertEqual(_sanitize_next_url("/app/agendas/3"), "/app/agendas/3")
        self.assertEqual(_sanitize_next_url("/app/permits?tab=open"), "/app/permits?tab=open")

        # Unsafe open-redirect payloads must fall back to /app
        for bad in (
            None,
            "",
            "https://evil.example/phish",
            "//evil.example/phish",
            "/\\evil.example",
            "/%5cevil.example",
            "/%5Cevil.example",
            "/app\r\nSet-Cookie: a=b",
            "/app\x00/x",
            "javascript:alert(1)",
        ):
            self.assertEqual(_sanitize_next_url(bad), "/app", f"Failed to sanitize: {bad!r}")

    @unittest.skipUnless(_HAS_FASTAPI and _HAS_PSYCOPG, "fastapi/psycopg not installed in test env")
    def test_ai_admin_bill_tools_reject_invalid_amounts_and_enums(self):
        from app.ai_tools_ext.exec_admin import execute_admin_ext_tool

        admin_user = {"id": 1, "role": "admin", "permissions": ["*"]}

        # record_bill_payment: invalid amount (NaN, negative, non-numeric, zero)
        for bad_amt in ("NaN", "-50", "0", "abc", "10000000"):
            conn = _DummyConn(select_row=(10, "utility"))
            res, action = execute_admin_ext_tool(
                conn, "record_bill_payment",
                {"reference_number": "UTIL-0001", "amount_paid": bad_amt, "payment_method": "check"},
                admin_user, "admin",
            )
            self.assertFalse(res["ok"], f"Expected rejection for amount_paid={bad_amt!r}")
            self.assertIsNone(action)

        # record_bill_payment: invalid payment_method
        conn = _DummyConn(select_row=(10, "utility"))
        res, _ = execute_admin_ext_tool(
            conn, "record_bill_payment",
            {"reference_number": "UTIL-0001", "amount_paid": "$125.50", "payment_method": "bitcoin"},
            admin_user, "admin",
        )
        self.assertFalse(res["ok"])
        self.assertIn("payment_method", res["error"])

        # update_bill: invalid amount_due and dispute_status
        conn = _DummyConn(select_row=(10, "citation"))
        res, _ = execute_admin_ext_tool(
            conn, "update_bill",
            {"reference_number": "CITE-0001", "amount_due": "-10"},
            admin_user, "admin",
        )
        self.assertFalse(res["ok"])

        conn = _DummyConn(select_row=(10, "citation"))
        res, _ = execute_admin_ext_tool(
            conn, "update_bill",
            {"reference_number": "CITE-0001", "dispute_status": "bogus_status"},
            admin_user, "admin",
        )
        self.assertFalse(res["ok"])
        self.assertIn("dispute_status", res["error"])

    @unittest.skipUnless(_HAS_FASTAPI and _HAS_PSYCOPG, "fastapi/psycopg not installed in test env")
    def test_ai_civic_tools_reject_invalid_enums_and_use_fee_estimate(self):
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        admin_user = {"id": 1, "role": "admin", "permissions": ["*"]}

        # update_todo invalid status
        conn = _DummyConn()
        res, _ = execute_civic_ext_tool(
            conn, "update_todo", {"todo_id": 1, "todo_status": "invalid_state"}, admin_user, "admin"
        )
        self.assertFalse(res["ok"])
        self.assertEqual(len(conn.executed), 0)

        # update_contractor_license invalid status
        conn = _DummyConn()
        res, _ = execute_civic_ext_tool(
            conn, "update_contractor_license", {"contractor_id": 1, "status": "super_active"}, admin_user, "admin"
        )
        self.assertFalse(res["ok"])
        self.assertEqual(len(conn.executed), 0)

        # update_work_order invalid status and priority
        conn = _DummyConn()
        res, _ = execute_civic_ext_tool(
            conn, "update_work_order", {"work_order_number": "WO-1", "status": "bogus"}, admin_user, "admin"
        )
        self.assertFalse(res["ok"])
        self.assertEqual(len(conn.executed), 0)

        conn = _DummyConn()
        res, _ = execute_civic_ext_tool(
            conn, "update_work_order", {"work_order_number": "WO-1", "priority": "critical_max"}, admin_user, "admin"
        )
        self.assertFalse(res["ok"])
        self.assertEqual(len(conn.executed), 0)

        # update_foia_request invalid status
        conn = _DummyConn()
        res, _ = execute_civic_ext_tool(
            conn, "update_foia_request", {"request_number": "FOIA-1", "status": "secret_state"}, admin_user, "admin"
        )
        self.assertFalse(res["ok"])
        self.assertEqual(len(conn.executed), 0)

        # update_foia_request maps estimated_fee -> fee_estimate
        conn = _DummyConn(update_row=(5, "FOIA-1", "in_review"))
        res, _ = execute_civic_ext_tool(
            conn, "update_foia_request",
            {"request_number": "FOIA-1", "status": "in_review", "estimated_fee": "$25.00"},
            admin_user, "admin",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(len(conn.executed), 1)
        self.assertIn("fee_estimate", str(conn.executed[0][0]))
        self.assertNotIn("estimated_fee", str(conn.executed[0][0]))


if __name__ == "__main__":
    unittest.main()
