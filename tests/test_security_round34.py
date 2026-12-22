# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 34 security regression tests (static/AST + pure-Python unit tests)."""

from __future__ import annotations

import ast
from datetime import date, timedelta
import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ROOT = REPO_ROOT / "api" / "app"
API_ROOT = REPO_ROOT / "api"


def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))


def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")


class TestRound34PermitPushToAgendaAuthz(unittest.TestCase):
    """Finding 1: POST /api/permits/{permit_id}/push-to-agenda must enforce agendas module + agendas.manage."""

    def test_push_permit_to_agenda_checks_module_and_permission(self):
        src, tree = _parse_file("permits/fees_and_renewals.py")
        fn = _find_func(tree, "push_permit_to_agenda_backlog")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('is_module_enabled("agendas")', fn_src)
        self.assertIn('has_permission(user, "agendas.manage")', fn_src)
        # Both checks must happen before touching the database
        self.assertLess(fn_src.index('is_module_enabled("agendas")'), fn_src.index("pool.connection()"))
        self.assertLess(fn_src.index('has_permission(user, "agendas.manage")'), fn_src.index("pool.connection()"))


class TestRound34PermitStaffRoleFiltering(unittest.TestCase):
    """Finding 2: Permit review routing, watchers, and watcher notifications must exclude applicant/read_only roles."""

    def test_send_for_review_and_watchers_exclude_non_staff_roles(self):
        src, tree = _parse_file("permits/workflow_and_inspections.py")
        for fn_name in ("send_permit_for_review", "update_permit_watchers"):
            fn = _find_func(tree, fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn(
                "role NOT IN ('applicant', 'read_only')",
                fn_src,
                f"{fn_name} must filter out applicant and read_only users",
            )

    def test_notify_permit_staff_excludes_non_staff_watchers(self):
        src, tree = _parse_file("permits/helpers.py")
        fn = _find_func(tree, "_notify_permit_staff")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("u.role NOT IN ('applicant', 'read_only')", fn_src)


class TestRound34NoticesScheduledPublishing(unittest.TestCase):
    """Finding 3: Draft and unpublished notices must not auto-publish unless scheduled_publish_at is explicitly set."""

    def test_schema_has_scheduled_publish_at(self):
        src, _ = _parse_file("notices.py")
        self.assertIn("scheduled_publish_at TIMESTAMPTZ", src)
        self.assertIn("ADD COLUMN IF NOT EXISTS scheduled_publish_at TIMESTAMPTZ", src)

    def test_create_update_and_runner_use_scheduled_publish_at(self):
        src, tree = _parse_file("notices.py")

        create_fn = _find_func(tree, "create_notice")
        create_src = ast.get_source_segment(src, create_fn) or ""
        self.assertIn("scheduled_publish_at", create_src)
        self.assertIn("not body.is_published and pub_dt is not None", create_src)

        update_fn = _find_func(tree, "update_notice")
        update_src = ast.get_source_segment(src, update_fn) or ""
        self.assertIn("scheduled_publish_at = %s", update_src)
        self.assertIn("body.is_published is False", update_src)

        runner_fn = _find_func(tree, "run_scheduled_publishing")
        runner_src = ast.get_source_segment(src, runner_fn) or ""
        self.assertIn("scheduled_publish_at IS NOT NULL", runner_src)
        self.assertIn("scheduled_publish_at <= now()", runner_src)
        self.assertIn("scheduled_publish_at = NULL", runner_src)
        self.assertNotIn("publish_at IS NOT NULL AND publish_at <= now()", runner_src)


class TestRound34StripeStateTransitionsAndDemoGuard(unittest.TestCase):
    """Finding 4: Stripe verify-session must block demo mode, and _mark_item_paid must not overwrite terminal statuses."""

    def test_verify_checkout_session_checks_demo_mode(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        fn = _find_func(tree, "verify_checkout_session")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("require_not_demo_mode(", fn_src)
        self.assertLess(fn_src.index("require_not_demo_mode("), fn_src.index("_get_active_stripe_secrets()"))

    def test_mark_item_paid_guards_terminal_and_waived_states(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        fn = _find_func(tree, "_mark_item_paid")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertNotIn("payment_status != 'paid'", fn_src)
        self.assertIn("WHERE id = %s AND payment_status = 'unpaid'", fn_src)
        self.assertIn("RETURNING permit_number", fn_src)
        self.assertIn("payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined')", fn_src)
        self.assertEqual(
            fn_src.count("payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined')"),
            4,
            "Both SELECT FOR UPDATE and UPDATE for reservation and program_registration must guard against cancelled/declined and non-unpaid states",
        )
        self.assertEqual(
            fn_src.count("payment_status NOT IN ('paid', 'waived', 'refunded', 'rolled_over', 'certified_to_tax')"),
            2,
            "Both SELECT FOR UPDATE and UPDATE for municipal_bills must exclude terminal statuses",
        )


class TestRound34AdoptToCodeModuleGate(unittest.TestCase):
    """Finding 5: POST /api/agendas/{agenda_id}/items/{item_id}/adopt-to-code must enforce codification module gate."""

    def test_adopt_ordinance_to_code_checks_codification_module(self):
        src, tree = _parse_file("agendas/item_documents.py")
        fn = _find_func(tree, "adopt_ordinance_to_code")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('is_module_enabled("codification")', fn_src)
        self.assertLess(fn_src.index('is_module_enabled("codification")'), fn_src.index("pool.connection()"))


try:
    import psycopg  # noqa: F401
    _HAS_API_DEPS = True
except ImportError:
    _HAS_API_DEPS = False


class TestRound34AIToolValidationParity(unittest.TestCase):
    """Finding 6: AI tools create_utility_bill, create_citation, and record_compliance_inspection must validate inputs."""

    def test_bill_and_citation_ai_tools_validate_amount_static(self):
        src, tree = _parse_file("ai_assistant/exec_ops_permits.py")
        fn = _find_func(tree, "execute_ops_permits_tool")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertEqual(
            fn_src.count("not math.isfinite(amt_val) or amt_val <= 0.0 or amt_val > 1_000_000.0"),
            2,
            "Both create_utility_bill and create_citation must enforce finite positive bounded amount_due",
        )
        self.assertEqual(fn_src.count('amt = f"{amt_val:.2f}"'), 2)

    def test_record_compliance_inspection_validates_result_static(self):
        src, tree = _parse_file("ai_tools_ext/exec_civic.py")
        fn = _find_func(tree, "execute_civic_ext_tool")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('if res not in ("passed", "failed", "conditional"):', fn_src)
        self.assertIn("next_inspection_date = %s", fn_src)
        self.assertIn("non_compliant", fn_src)
        self.assertIn("_add_months(insp_d, cycle_months)", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies (psycopg/fastapi) not installed in host Python")
    def test_bill_and_citation_ai_tools_reject_invalid_amounts(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool

        class _NeverExecConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB should not be touched for invalid amount_due")

        bad_amounts = ["", "abc", "-10", "0", "0.00", "nan", "inf", "-inf", "1000001", "$0"]
        for tool_name in ("create_utility_bill", "create_citation"):
            for bad in bad_amounts:
                with self.subTest(tool=tool_name, amount=bad):
                    res, action = execute_ops_permits_tool(
                        _NeverExecConn(),
                        tool_name,
                        {"payer_name": "Test", "amount_due": bad},
                        {"id": 1, "role": "admin"},
                        "admin",
                    )
                    self.assertFalse(res["ok"])
                    self.assertIsNone(action)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies (psycopg/fastapi) not installed in host Python")
    def test_record_compliance_inspection_validates_result_and_updates_status(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        class _FakeResult:
            def __init__(self, row):
                self._row = row

            def fetchone(self):
                return self._row

        class _FakeConn:
            def __init__(self):
                self.queries = []

            def execute(self, q, params=()):
                self.queries.append((q, params))
                if q.startswith("SELECT cycle_months"):
                    return _FakeResult((12, "", "active"))
                if q.startswith("UPDATE recurring_compliance_programs"):
                    return _FakeResult((7, "Rental Housing", "123 Main St"))
                return _FakeResult(None)

        # Invalid result rejected without hitting DB
        bad_conn = _FakeConn()
        res_bad, act_bad = execute_civic_ext_tool(
            bad_conn,
            "record_compliance_inspection",
            {"program_id": 7, "result": "bogus_status"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertFalse(res_bad["ok"])
        self.assertIsNone(act_bad)
        self.assertEqual(bad_conn.queries, [])

        # Failed result sets status=non_compliant and next_inspection_date=+30 days
        fail_conn = _FakeConn()
        res_fail, act_fail = execute_civic_ext_tool(
            fail_conn,
            "record_compliance_inspection",
            {"program_id": 7, "result": "failed", "notes": "Missing smoke detector"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertTrue(res_fail["ok"])
        self.assertEqual(res_fail["status"], "non_compliant")
        self.assertEqual(res_fail["next_inspection_date"], (date.today() + timedelta(days=30)).isoformat())
        self.assertIsNotNone(act_fail)


class TestRound34ConsistencyAndResourceBounds(unittest.TestCase):
    """Finding 7: Demo guards on legal templates & section PDF upload, get_object_or_404, and cumulative import caps."""

    def test_seed_legal_templates_has_demo_guard(self):
        src, tree = _parse_file("pages.py")
        fn = _find_func(tree, "seed_legal_templates")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("require_not_demo_mode(", fn_src)

    def test_upload_section_pdf_has_demo_guard(self):
        src, tree = _parse_file("codification/bulk_import.py")
        fn = _find_func(tree, "upload_section_pdf")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("require_not_demo_mode(", fn_src)

    def test_import_code_pdfs_enforces_cumulative_caps(self):
        src, tree = _parse_file("codification/bulk_import.py")
        fn = _find_func(tree, "import_code_pdfs")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("total_pdf_bytes", fn_src)
        self.assertIn("len(pdf_entries) >= MAX_IMPORT_FILES", fn_src)
        self.assertIn("total_pdf_bytes + len(", fn_src)
        self.assertIn("> MAX_ZIP_UNCOMPRESSED_BYTES", fn_src)

    def test_download_property_survey_and_archive_use_get_object_or_404(self):
        doc_src, doc_tree = _parse_file("permits/documents.py")
        survey_fn = _find_func(doc_tree, "download_property_survey")
        survey_src = ast.get_source_segment(doc_src, survey_fn) or ""
        self.assertIn("get_object_or_404(", survey_src)
        self.assertNotIn("_storage().get_object(", survey_src)

        ag_src, ag_tree = _parse_file("agendas/item_documents.py")
        arch_fn = _find_func(ag_tree, "archive_agenda_item_to_records")
        arch_src = ast.get_source_segment(ag_src, arch_fn) or ""
        self.assertIn("copy_object(", arch_src)
        self.assertNotIn("_storage().get_object(", arch_src)


if __name__ == "__main__":
    unittest.main()
