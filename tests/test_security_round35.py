# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 35 security regression tests (static/AST + pure-Python unit tests)."""

from __future__ import annotations

import ast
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


try:
    import psycopg  # noqa: F401
    import fastapi  # noqa: F401
    _HAS_API_DEPS = True
except ImportError:
    _HAS_API_DEPS = False


class TestRound35CrossModuleBillingAuthz(unittest.TestCase):
    """Finding 1: Bill-type-specific permissions across billing endpoints, automation settings, and permit reconciliation."""

    def test_bills_endpoints_enforce_bill_type_permissions(self):
        src, tree = _parse_file("payments/bills.py")
        self.assertIn("def _allowed_bill_types(", src)
        self.assertIn("def _require_bill_type_permission(", src)

        list_src = ast.get_source_segment(src, _find_func(tree, "list_bills")) or ""
        self.assertIn("_allowed_bill_types(user)", list_src)
        self.assertIn("bill_type = ANY(%s)", list_src)

        for fn_name in (
            "create_bill",
            "update_bill",
            "delete_bill",
            "import_bills_csv",
            "list_bill_transactions",
            "record_partial_or_full_payment",
            "record_bill_refund",
        ):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn(
                "_require_bill_type_permission(",
                fn_src,
                f"{fn_name} must enforce bill-type-specific permissions",
            )

        late_src = ast.get_source_segment(src, _find_func(tree, "apply_late_fees")) or ""
        self.assertIn("allowed_bill_types=_allowed_bill_types(user)", late_src)

        auto_src = ast.get_source_segment(src, _find_func(tree, "update_billing_automation_settings")) or ""
        self.assertIn('require_permission("settings.manage")', auto_src)
        self.assertNotIn("_require_billing_staff", auto_src)

    def test_pdf_and_reconciliation_enforce_scoped_permissions_and_permit_gate(self):
        src, tree = _parse_file("payments/pdf_and_reconciliation.py")

        pdf_src = ast.get_source_segment(src, _find_func(tree, "download_staff_bill_pdf")) or ""
        self.assertIn("_require_bill_type_permission(user, r[2])", pdf_src)

        rec_src = ast.get_source_segment(src, _find_func(tree, "_query_reconciliation_rows")) or ""
        self.assertIn("_allowed_bill_types(user)", rec_src)
        self.assertIn('is_module_enabled("permits")', rec_src)
        self.assertIn('has_permission(user, "permits.manage")', rec_src)
        self.assertIn("bill_type = ANY(%s)", rec_src)


class TestRound35BulletinAuthzAndRateLimit(unittest.TestCase):
    """Finding 2: POST /api/subscriptions/bulletin must enforce per-topic permission + module enablement and rate limiting."""

    def test_bulletin_enforces_topic_policy(self):
        src, tree = _parse_file("subscriptions.py")
        self.assertIn("_TOPIC_BULLETIN_POLICY", src)
        fn_src = ast.get_source_segment(src, _find_func(tree, "send_email_bulletin")) or ""
        self.assertIn("_TOPIC_BULLETIN_POLICY", fn_src)
        self.assertIn("is_module_enabled(", fn_src)
        self.assertIn("has_permission(user,", fn_src)

    def test_bulletin_rate_limit_rule_present(self):
        src, _ = _parse_file("rate_limit.py")
        self.assertIn('("POST", "/api/subscriptions/bulletin",', src)


class TestRound35DisabledModuleBypass(unittest.TestCase):
    """Finding 3: Disabled modules must be blocked in is_public_card_enabled, checkout, and my_account."""

    def test_is_public_card_enabled_checks_module_enablement(self):
        src, tree = _parse_file("registry.py")
        self.assertIn("_PUBLIC_CARD_MODULES", src)
        fn_src = ast.get_source_segment(src, _find_func(tree, "is_public_card_enabled")) or ""
        self.assertIn("is_module_enabled(mod_id)", fn_src)

    def test_checkout_checks_module_enablement(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "create_checkout_session")) or ""
        self.assertIn('is_module_enabled("permits")', fn_src)
        self.assertIn('is_module_enabled("calendar")', fn_src)
        self.assertIn("is_module_enabled(bill_mod)", fn_src)

    def test_my_account_filters_bills_by_enabled_modules(self):
        src, _ = _parse_file("my_account.py")
        self.assertIn('("utility", "utilities"), ("citation", "citations"), ("license", "licensing")', src)
        self.assertIn("if mod in enabled", src)
        self.assertIn("bill_type = ANY(%s)", src)


class TestRound35PaymentAndBillStateIntegrity(unittest.TestCase):
    """Finding 4: Permit checkout & _mark_item_paid, apply_bill_payment, refunds, REST PATCH, and AI update_bill state guards."""

    def test_permit_checkout_and_mark_paid_block_waived_and_terminal_permits(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        mark_src = ast.get_source_segment(src, _find_func(tree, "_mark_item_paid")) or ""
        self.assertIn("AND status NOT IN ('denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed')", mark_src)

        chk_src = ast.get_source_segment(src, _find_func(tree, "create_checkout_session")) or ""
        self.assertIn('if row[5] == "waived":', chk_src)
        self.assertIn('if row[5] != "unpaid":', chk_src)
        self.assertIn("_TERMINAL_PERMIT_STATUSES", chk_src)

    def test_bill_payment_refund_and_patch_guards(self):
        src, tree = _parse_file("payments/bills.py")

        pay_src = ast.get_source_segment(src, _find_func(tree, "apply_bill_payment")) or ""
        self.assertIn('("paid", "waived", "rolled_over", "certified_to_tax")', pay_src)

        ref_src = ast.get_source_segment(src, _find_func(tree, "record_bill_refund")) or ""
        self.assertIn('== "certified_to_tax"', ref_src)

        upd_src = ast.get_source_segment(src, _find_func(tree, "update_bill")) or ""
        self.assertIn("_TERMINAL_BILL_STATUSES", upd_src)
        self.assertIn("_VALID_DISPUTE_STATUSES", upd_src)

    def test_ai_billing_tools_block_terminal_mutations(self):
        src, tree = _parse_file("ai_tools_ext/exec_admin.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "execute_admin_ext_tool")) or ""
        self.assertIn('if cur_status in ("paid", "certified_to_tax", "rolled_over") and args.get("amount_due") is not None:', fn_src)
        self.assertIn("except HTTPException as exc:", fn_src)


class TestRound35ContractorSelfResetAndDemoGuard(unittest.TestCase):
    """Finding 5: Revoked/suspended contractors cannot self-reset to pending; COI upload requires non-demo mode."""

    def test_contractor_self_endpoints_block_revoked_suspended_and_demo(self):
        src, tree = _parse_file("permits/imports_and_contractors.py")
        patch_src = ast.get_source_segment(src, _find_func(tree, "update_my_contractor_profile")) or ""
        self.assertIn('if cur_status in ("revoked", "suspended"):', patch_src)
        self.assertIn("status_code=403", patch_src)

        coi_src = ast.get_source_segment(src, _find_func(tree, "upload_my_contractor_coi")) or ""
        self.assertIn('require_not_demo_mode("Uploading contractor COI")', coi_src)
        self.assertIn('if cur_status in ("revoked", "suspended"):', coi_src)
        self.assertIn("status_code=403", coi_src)


class TestRound35Storage404DateValidationAndRateLimit(unittest.TestCase):
    """Finding 6: Missing storage objects return 404, reconciliation dates validate ISO format, public record downloads rate-limited."""

    def test_storage_reads_use_get_object_or_404(self):
        for rel_path, fn_names in (
            (
                "records.py",
                (
                    "download_public_file",
                    "download_foia_fulfillment_file",
                    "download_record_file",
                    "check_record_file_compliance",
                ),
            ),
            ("agendas/packets_and_comments.py", ("_fetch_storage_bytes",)),
            ("pdf_remediate.py", ("_read_bounded_storage_pdf",)),
        ):
            src, tree = _parse_file(rel_path)
            for fn_name in fn_names:
                fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
                self.assertIn("get_object_or_404(", fn_src, f"{rel_path}:{fn_name} must use get_object_or_404")
                self.assertNotIn(".get_object(", fn_src, f"{rel_path}:{fn_name} must not call raw .get_object()")

    def test_reconciliation_validates_iso_dates(self):
        src, tree = _parse_file("payments/pdf_and_reconciliation.py")
        helper_src = ast.get_source_segment(src, _find_func(tree, "_parse_iso_date_param")) or ""
        self.assertIn("date.fromisoformat(", helper_src)
        self.assertIn("status_code=400", helper_src)

    def test_public_record_download_rate_limited(self):
        src, tree = _parse_file("rate_limit.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "match_rate_limit_rule")) or ""
        self.assertIn("/api/records/public/files/", fn_src)


class TestRound35WorkflowAndPrivilegeHygiene(unittest.TestCase):
    """Finding 7: AI decide_council_submission requires pending status; run-retention requires infra admin."""

    def test_decide_council_submission_requires_pending(self):
        src, tree = _parse_file("ai_tools_ext/exec_civic.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "execute_civic_ext_tool")) or ""
        self.assertIn('if sub[6] != "pending":', fn_src)

    def test_run_retention_requires_infra_admin(self):
        src, tree = _parse_file("backup/offsite_and_demo.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "trigger_retention_policies")) or ""
        self.assertIn("Depends(require_infra_admin)", fn_src)
        self.assertNotIn('require_permission("settings.manage")', fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_decide_council_submission_rejects_already_decided(self):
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
                return _FakeResult((9, "Old Proposal", "Desc", "New Business", "", "", "accepted"))

        conn = _FakeConn()
        res, act = execute_civic_ext_tool(
            conn,
            "decide_council_submission",
            {"submission_id": 9, "decision": "decline"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertFalse(res["ok"])
        self.assertIsNone(act)
        self.assertEqual(len(conn.queries), 1)


if __name__ == "__main__":
    unittest.main()
