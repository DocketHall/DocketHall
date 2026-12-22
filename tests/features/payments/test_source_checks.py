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

"""Source checks."""

from __future__ import annotations

import ast
import unittest

from tests.support.paths import REPO

ROOT = REPO

API_ROOT = ROOT / "api"

API_APP = API_ROOT / "app"

REPO_ROOT = REPO

def _parse(rel_path: str) -> ast.Module:
    return ast.parse((ROOT / rel_path).read_text(encoding="utf-8"), filename=rel_path)

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

def _depends_names(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
    for default in defaults:
        if isinstance(default, ast.Call):
            callee = default.func
            if isinstance(callee, ast.Name) and callee.id == "Depends" and default.args:
                arg0 = default.args[0]
                if isinstance(arg0, ast.Name):
                    names.add(arg0.id)
                elif isinstance(arg0, ast.Attribute):
                    names.add(arg0.attr)
    return names

def _function_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            assert seg is not None
            return seg
    raise AssertionError(f"Function {func_name} not found in {rel_path}")

STRIPE_PY = REPO_ROOT / "api" / "app" / "payments" / "stripe_routes.py"

def _func_block(src: str, def_prefix: str, length: int = 1800) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]

APP_ROOT = REPO_ROOT / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")

def _func_node(rel_path: str, func_name: str) -> ast.AST:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return node
    raise AssertionError(f"{func_name} not found in {rel_path}")

def _func_source_2(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    node = _func_node(rel_path, func_name)
    return ast.get_source_segment(src, node) or ""


class SourceChecksTests(unittest.TestCase):
    def test_csv_writer_not_used_raw_in_utilities_or_calendar_programs(self):
        for rel in ("api/app/utilities.py", "api/app/calendar_programs.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("csv.writer(", src, f"Raw csv.writer found in {rel}")

    def test_print_mail_webhook_restricts_static_secret_to_custom_webhook(self):
        util_src = (API_APP / "utilities.py").read_text(encoding="utf-8")
        self.assertIn('vendor == "custom_webhook"', util_src)
        self.assertIn("enabled, vendor, _, cfg = _load_print_mail_runtime(conn)", util_src)

    def test_csv_imports_validate_emails_and_late_fees_guard_demo_mode(self):
        util_src = (API_APP / "utilities.py").read_text(encoding="utf-8")
        blog_utils_src = (API_APP / "blog_utils.py").read_text(encoding="utf-8")
        self.assertIn('any(ord(c) < 32 or c == "\\x7f" for c in val)', blog_utils_src)
        self.assertIn("return validate_optional_email(raw)", util_src)
        self.assertIn('customer_email = _validate_optional_email(row.get("customer_email", ""))', util_src)
        self.assertIn('require_not_demo_mode("Sending utility late fee emails")', util_src)

        bills_src = (API_APP / "payments" / "bills.py").read_text(encoding="utf-8")
        self.assertIn("validate_optional_email(row.get(\"payer_email\") or \"\")", bills_src)
        self.assertIn('require_not_demo_mode("Sending late fee emails")', bills_src)
        self.assertIn("percent_fee: float = Field(default=0.0, ge=0.0, le=50.0, allow_inf_nan=False)", bills_src)

    def test_stripe_config_update_requires_admin_and_recent_reauth(self):
        tree = _parse("api/app/payments/stripe_routes.py")
        deps = _depends_names(_find_func(tree, "update_stripe_config"))
        self.assertIn("require_admin_recent_reauth", deps)

    def test_utility_account_applications_enforce_pending_caps_and_advisory_lock(self):
        fn_src = _function_source("api/app/utilities.py", "apply_for_utility_account")
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("pg_advisory_xact_lock", fn_src)
        self.assertIn("_MAX_PENDING_UTILITY_APPS_PER_ADDRESS", fn_src)
        self.assertIn("_MAX_PENDING_UTILITY_APPS_PER_EMAIL", fn_src)
        self.assertIn("status_code=429", fn_src)

    def test_stripe_webhook_bounds_and_replay_protection(self):
        src = STRIPE_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_STRIPE_WEBHOOK_BYTES", src)
        self.assertIn("_claim_stripe_session", src)
        self.assertIn("FOR UPDATE", src)
        self.assertIn("hmac.compare_digest", src)

    def test_print_mail_config_enforces_https_and_vendor_hosts(self) -> None:
        src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("Print & Mail API URL must use https://", src)
        self.assertIn("api.lob.com", src)
        self.assertIn("api.postgrid.com", src)

    def test_ai_billing_tools_use_shared_payment_ledger_and_sync_utility_balance(self) -> None:
        bills = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        helper_block = _func_block(bills, "def apply_bill_payment(", 2600)
        self.assertIn("INSERT INTO bill_transactions", helper_block)
        self.assertIn('next_status = "paid" if (due_cents > 0 and new_paid >= due_cents) else "partial"', helper_block)
        self.assertIn("sync_utility_account_balance(conn, row[3])", helper_block)
        self.assertIn('record_audit(actor_username, "bill.payment_recorded"', helper_block)

        ai_admin = (ROOT / "api" / "app" / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        pay_block = _func_block(ai_admin, 'if name == "record_bill_payment":', 2600)
        self.assertIn("from ..payments.bills import apply_bill_payment", pay_block)
        self.assertIn("apply_bill_payment(conn, existing[0], pay_cents, method, pref, username, notes=notes)", pay_block)

        rest = (ROOT / "api" / "app" / "ai_assistant" / "rest_actions.py").read_text(encoding="utf-8")
        self.assertIn("from ..payments.bills import BillPatchIn, bill_ledger_route, update_bill", rest)

    def test_mark_item_paid_inserts_bill_transaction(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        fn = _find_func(tree, "_mark_item_paid")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("SELECT amount_due, amount_paid FROM municipal_bills", fn_src)
        self.assertIn("FOR UPDATE", fn_src)
        self.assertIn("INSERT INTO bill_transactions", fn_src)
        self.assertIn("'payment'", fn_src)
        self.assertIn("'stripe'", fn_src)

    def test_apply_for_utility_account_checks_demo_mode(self):
        src, tree = _parse_file("utilities.py")
        fn = _find_func(tree, "apply_for_utility_account")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("require_not_demo_mode(", fn_src)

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

    def test_permit_checkout_and_mark_paid_block_waived_and_terminal_permits(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        mark_src = ast.get_source_segment(src, _find_func(tree, "_mark_item_paid")) or ""
        self.assertIn("AND status NOT IN ('draft', 'denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed')", mark_src)

        chk_src = ast.get_source_segment(src, _find_func(tree, "create_checkout_session")) or ""
        self.assertIn('if row[5] == "waived":', chk_src)
        self.assertIn('if row[5] != "unpaid":', chk_src)
        self.assertIn("_TERMINAL_PERMIT_STATUSES", chk_src)

    def test_reconciliation_validates_iso_dates(self):
        src, tree = _parse_file("payments/pdf_and_reconciliation.py")
        helper_src = ast.get_source_segment(src, _find_func(tree, "_parse_iso_date_param")) or ""
        self.assertIn("date.fromisoformat(", helper_src)
        self.assertIn("status_code=400", helper_src)

    def test_tax_certification_and_delete_agenda_item_enforce_demo_mode(self):
        util_src, util_tree = _parse_file("utilities.py")
        cert_src = ast.get_source_segment(util_src, _find_func(util_tree, "mark_tax_certification_applied")) or ""
        self.assertIn("require_not_demo_mode(", cert_src)

        civic_src, civic_tree = _parse_file("ai_tools_ext/exec_civic.py")
        fn_src = ast.get_source_segment(civic_src, _find_func(civic_tree, "execute_civic_ext_tool")) or ""
        self.assertIn("is_demo_mode()", fn_src)

    def test_all_apply_late_fees_impl_callers_pass_allowed_bill_types(self):
        missing: list[str] = []
        for py_file in sorted(APP_ROOT.rglob("*.py")):
            src = py_file.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = node.func
                    is_target = (isinstance(fn, ast.Name) and fn.id == "_apply_late_fees_impl") or (
                        isinstance(fn, ast.Attribute) and fn.attr == "_apply_late_fees_impl"
                    )
                    if is_target:
                        kw_names = {kw.arg for kw in node.keywords if kw.arg}
                        if "allowed_bill_types" not in kw_names:
                            missing.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}")
        self.assertEqual(missing, [], f"Callers missing allowed_bill_types: {missing}")

        util_src, util_tree = _parse_file("utilities.py")
        fn_src = ast.get_source_segment(util_src, _find_func(util_tree, "apply_utility_late_fees")) or ""
        self.assertIn('allowed_bill_types={"utility"}', fn_src)

    def test_import_bills_csv_static_guards(self):
        src, tree = _parse_file("payments/bills.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "import_bills_csv")) or ""
        self.assertIn("_TERMINAL_BILL_STATUSES", fn_src)
        self.assertIn("payment_status NOT IN ('paid', 'certified_to_tax', 'rolled_over')", fn_src)
        self.assertIn("sync_utility_account_balance", fn_src)

    def test_stripe_routes_static_balance_helper(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        load_src = ast.get_source_segment(src, _find_func(tree, "_load_payable_item")) or ""
        mark_src = ast.get_source_segment(src, _find_func(tree, "_mark_item_paid")) or ""
        chk_src = ast.get_source_segment(src, _find_func(tree, "create_checkout_session")) or ""
        self.assertIn("_compute_permit_balance_cents(", load_src)
        self.assertIn("_compute_permit_balance_cents(", mark_src)
        self.assertIn("INSERT INTO permit_fee_entries", mark_src)
        self.assertIn("_compute_permit_balance_cents(", chk_src)

    def test_utilities_static_hardening(self):
        src, tree = _parse_file("utilities.py")

        mail_src = ast.get_source_segment(src, _find_func(tree, "mail_utility_batch")) or ""
        self.assertIn("mail_status = 'sending'", mail_src)
        self.assertIn("COALESCE(mail_job_id, '') = ''", mail_src)
        self.assertIn("RETURNING id", mail_src)
        self.assertLess(
            mail_src.index("mail_status = 'sending'"),
            mail_src.index("_send_letter_to_print_mail_api"),
        )

        transfer_src = ast.get_source_segment(src, _find_func(tree, "transfer_utility_account")) or ""
        self.assertIn("FOR UPDATE", transfer_src)

        approve_src = ast.get_source_segment(src, _find_func(tree, "approve_utility_account")) or ""
        self.assertGreaterEqual(approve_src.count("FOR UPDATE"), 2)

        load_tc_src = ast.get_source_segment(src, _find_func(tree, "_load_tax_certification_rows")) or ""
        self.assertIn("for_update", load_tc_src)
        self.assertIn("FOR UPDATE", load_tc_src)

        cert_src = ast.get_source_segment(src, _find_func(tree, "mark_tax_certification_applied")) or ""
        self.assertIn("for_update=True", cert_src)
        self.assertIn("FOR UPDATE", cert_src)
        self.assertIn("(tax_certified_year IS NULL OR tax_certified_year < %s) RETURNING id", cert_src)

        apply_src = ast.get_source_segment(src, _find_func(tree, "apply_for_utility_account")) or ""
        self.assertIn('has_permission(user, "utilities.manage")', apply_src)
        self.assertIn('is_public_card_enabled("utilities")', apply_src)

        del_src = ast.get_source_segment(src, _find_func(tree, "delete_utility_account")) or ""
        self.assertIn("FOR UPDATE", del_src)
        self.assertIn("tax_certified_year", del_src)
        self.assertIn("payment_status IN ('unpaid', 'partial')", del_src)

        gen_src = ast.get_source_segment(src, _find_func(tree, "generate_utility_bill")) or ""
        self.assertGreaterEqual(gen_src.count("Calculated total due cannot be negative"), 2)

    def test_utility_financial_and_lifecycle_for_update_static(self):
        gen_src = _func_source("api/app/utilities.py", "generate_utility_bill")
        self.assertIn("conn.transaction()", gen_src)
        self.assertIn("FROM utility_accounts WHERE id = %s FOR UPDATE", gen_src)

        xfer_src = _func_source("api/app/utilities.py", "transfer_utility_account")
        self.assertIn("conn.transaction()", xfer_src)
        self.assertIn("FROM utility_accounts WHERE id = %s FOR UPDATE", xfer_src)

        app_src = _func_source("api/app/utilities.py", "approve_utility_account")
        self.assertIn("conn.transaction()", app_src)
        self.assertIn("FROM utility_accounts WHERE id = %s FOR UPDATE", app_src)
        self.assertIn("ORDER BY id DESC LIMIT 1 FOR UPDATE", app_src)

        load_tax_src = _func_source("api/app/utilities.py", "_load_tax_certification_rows")
        self.assertIn("for_update: bool = False", load_tax_src)
        self.assertIn("ORDER BY id ASC FOR UPDATE", load_tax_src)

        cert_src = _func_source("api/app/utilities.py", "mark_tax_certification_applied")
        self.assertIn("for_update=True", cert_src)
        self.assertIn("AND (tax_certified_year IS NULL OR tax_certified_year < %s) RETURNING id", cert_src)

    def test_mark_item_paid_locks_and_rechecks_reservation_and_program_registration_static(self):
        fn_src = _func_source("api/app/payments/stripe_routes.py", "_mark_item_paid")

        res_idx = fn_src.index('elif item_type == "reservation":')
        prog_idx = fn_src.index('elif item_type == "program_registration":')
        res_block = fn_src[res_idx:prog_idx]
        prog_block = fn_src[prog_idx:]

        self.assertIn("SELECT fee_amount FROM facility_reservations", res_block)
        self.assertIn("FOR UPDATE", res_block)
        self.assertIn("bal_cents = _parse_cents(prev[0])", res_block)
        self.assertIn("paid_amount_cents < bal_cents", res_block)

        self.assertIn("SELECT fee_amount FROM program_registrations", prog_block)
        self.assertIn("FOR UPDATE", prog_block)
        self.assertIn("bal_cents = _parse_cents(prev[0])", prog_block)
        self.assertIn("paid_amount_cents < bal_cents", prog_block)

    def test_num_field_and_csv_import_reject_non_finite_and_negative_totals_static(self):
        full_src = (REPO_ROOT / "api/app/utilities.py").read_text(encoding="utf-8")
        self.assertIn("import math", full_src)
        self.assertIn("from psycopg.errors import UniqueViolation", full_src)

        num_src = _func_source("api/app/utilities.py", "_num_field")
        self.assertIn("math.isfinite(val)", num_src)
        self.assertIn("raise ValueError(", num_src)

        csv_src = _func_source("api/app/utilities.py", "import_utility_csv")
        self.assertIn("except ValueError as exc:", csv_src)
        self.assertIn('math.isfinite(calc["total_due"])', csv_src)
        self.assertIn('calc["total_due"] < 0', csv_src)

    def test_unique_violation_returns_409_in_utilities_and_facilities_static(self):
        for rel_path, fn_name in (
            ("api/app/utilities.py", "create_utility_account"),
            ("api/app/utilities.py", "transfer_utility_account"),
            ("api/app/calendar_mod.py", "create_facility"),
            ("api/app/calendar_mod.py", "update_facility"),
        ):
            src = _func_source(rel_path, fn_name)
            self.assertIn("conn.transaction()", src, f"{fn_name} missing transaction/savepoint")
            self.assertIn("except UniqueViolation:", src, f"{fn_name} missing UniqueViolation handler")
            self.assertIn("status_code=409", src, f"{fn_name} not returning HTTP 409")

    def test_apply_late_fees_and_daily_job_defer_emails_outside_db_context(self):
        apply_src = _func_source_2("api/app/payments/bills.py", "apply_late_fees")
        self.assertIn("deferred_emails=", apply_src)
        self.assertIn("send_direct_email(", apply_src)

        daily_src = _func_source_2("api/app/payments/bills.py", "run_daily_late_fees_and_delinquency")
        self.assertIn("deferred_emails=", daily_src)
        self.assertIn("send_direct_email(", daily_src)

    def test_apply_bill_payment_and_review_as_built_pass_conn_to_audit(self):
        bills_src = _func_source("api/app/payments/bills.py", "apply_bill_payment")
        self.assertIn("conn=conn", bills_src)
        rev_src = _func_source("api/app/permits/routes.py", "review_as_built")
        self.assertIn("conn.transaction()", rev_src)
        self.assertIn("FOR UPDATE", rev_src)
        self.assertIn("conn=conn", rev_src)

    def test_utilities_webhook_multi_tenant_secret_and_terminal_status_guard(self):
        src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn("if is_multi_tenant():", src)
        self.assertIn("COALESCE(mail_status, '') NOT IN ('delivered', 'returned')", src)

    def test_import_bills_csv_atomic_transaction_and_csv_headers(self):
        bills_src = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        self.assertIn("with pool.connection() as conn, conn.transaction():", bills_src.split("def import_bills_csv", 1)[1])
        self.assertIn('"X-Content-Type-Options": "nosniff"', bills_src)
        self.assertIn('"Cache-Control": "private, no-store"', bills_src)

        rec_src = (ROOT / "api" / "app" / "payments" / "pdf_and_reconciliation.py").read_text(encoding="utf-8")
        csv_part = rec_src.split("def export_gl_reconciliation_csv", 1)[1]
        self.assertIn('"X-Content-Type-Options": "nosniff"', csv_part)
        self.assertIn('"Cache-Control": "private, no-store"', csv_part)

    def test_utilities_round83_static_guards(self):
        src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn("utility_accounts_account_number_upper_idx", src)
        self.assertIn("ON CONFLICT (UPPER(account_number)) DO UPDATE SET", src)
        self.assertIn("if not enabled:\n            raise HTTPException(status_code=403, detail=\"Print & Mail integration is disabled\")", src)
        self.assertIn("LIMIT %s OFFSET %s", src)
        self.assertIn('"remaining_count": remaining_count', src)

        # Both CSV exports include nosniff and private, no-store
        tmpl_part = src.split("def download_utility_csv_template", 1)[1].split("def _num_field", 1)[0]
        self.assertIn('"X-Content-Type-Options": "nosniff"', tmpl_part)
        self.assertIn('"Cache-Control": "private, no-store"', tmpl_part)

        tax_part = src.split("def export_tax_certification_csv", 1)[1].split("def export_tax_certification_pdf", 1)[0]
        self.assertIn('"X-Content-Type-Options": "nosniff"', tax_part)
        self.assertIn('"Cache-Control": "private, no-store"', tax_part)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_ai_sse_and_public_bill_pdf_set_private_no_store(self):
        """AI SSE stream and public bill receipt PDF must set Cache-Control: private, no-store."""
        ai_src = self._read("api/app/ai_assistant/routes.py")
        self.assertIn("private, no-store, no-cache", ai_src)

        bill_src = self._read("api/app/payments/pdf_and_reconciliation.py")
        self.assertGreaterEqual(bill_src.count("private, no-store"), 2)
        self.assertGreaterEqual(bill_src.count("X-Content-Type-Options"), 2)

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

    def test_stripe_checkout_rejects_rolled_over_and_certified_to_tax_bills(self):
        """Stripe checkout must reject rolled_over and certified_to_tax utility bills."""
        src = self._read("api/app/payments/stripe_routes.py")
        self.assertIn('if row[6] == "rolled_over":', src)
        self.assertIn('if row[6] == "certified_to_tax":', src)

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


class SourceChecks3Tests(unittest.TestCase):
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

    def test_stripe_checkout_blocks_waived_cancelled_and_declined_records(self):
        """create_checkout_session must reject waived, cancelled, and declined registrations and reservations."""
        src = self._func_src("api/app/payments/stripe_routes.py", "create_checkout_session")
        self.assertIn("This program registration fee has been waived", src)
        self.assertIn('Cannot pay a {row[7]} program registration', src)
        self.assertIn("This reservation fee has been waived", src)
        self.assertIn('Cannot pay a {row[7]} reservation', src)

    def test_rate_limits_cover_public_lookup_search_and_utility_apply(self):
        """rate_limit.py must rate-limit public permit lookup, public search, and utility account apply."""
        src = self._read("api/app/rate_limit.py")
        self.assertIn('("GET", "/api/permits/public/lookup", 60, 60)', src)
        self.assertIn('("GET", "/api/public/search", 60, 60)', src)
        self.assertIn('("POST", "/api/utilities/accounts/apply", 15, 300)', src)

    def test_utilities_status_validation_bounds_and_google_cloud_validate_guards(self):
        """utilities.py must validate status and bound AccountApplicationIn; google-cloud/validate requires infra_admin + non-demo."""
        upd_src = self._func_src("api/app/utilities.py", "update_utility_account")
        self.assertIn('if clean_status not in ("active", "pending", "closed"):', upd_src)

        util_src = self._read("api/app/utilities.py")
        self.assertIn('notes: str = Field("", max_length=2000)', util_src)

        val_src = self._func_src("api/app/integrations.py", "validate_google_cloud_key")
        self.assertIn("Depends(require_infra_admin)", val_src)
        self.assertIn('require_not_demo_mode("Validating Google Cloud API key")', val_src)

    def test_public_bill_pdf_restricts_bill_types_and_auto_refs_have_entropy(self):
        """Public bill PDF receipts must reject license/misc bills and auto-generated refs must include random suffix."""
        pdf_src = self._func_src("api/app/payments/pdf_and_reconciliation.py", "download_public_bill_pdf")
        self.assertIn('bill["bill_type"] not in ("utility", "citation")', pdf_src)

        create_src = self._func_src("api/app/payments/bills.py", "create_bill")
        self.assertIn('f"{prefix}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"', create_src)
        self.assertNotIn('else f"{prefix}-{inserted[0]:05d}"', create_src)

        csv_src = self._func_src("api/app/payments/bills.py", "import_bills_csv")
        self.assertIn('f"{btype[:4].upper()}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"', csv_src)

    def test_stripe_webhook_returns_uniform_400_on_pre_signature_failures(self):
        """Stripe webhook must not expose distinct 404/400 messages for tenant or config probing."""
        src = self._func_src("api/app/payments/stripe_routes.py", "stripe_webhook")
        self.assertNotIn("Unknown or inactive tenant", src)
        self.assertNotIn("Stripe not configured", src)
        self.assertNotIn("Stripe webhook secret is not configured", src)
        self.assertNotIn("Invalid Stripe signature", src)
        self.assertGreaterEqual(src.count('"Invalid Stripe webhook request"'), 4)


class SourceChecks4Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_mail_webhook_caps_body_and_returns_uniform_401(self):
        """POST /api/utilities/mail-webhook must cap body size and return uniform 401 when secret is missing."""
        src = self._read("api/app/utilities.py")
        self.assertIn("MAX_MAIL_WEBHOOK_BYTES = 1024 * 1024", src)
        self.assertIn("async for chunk in request.stream():", src)
        self.assertIn('raise HTTPException(status_code=413, detail="Webhook payload too large")', src)
        self.assertNotIn("Print-and-mail webhook secret is not configured", src)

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

    def test_stripe_verify_checkout_validates_currency(self):
        """verify_checkout_session must validate currency alongside amount."""
        src = self._read("api/app/payments/stripe_routes.py")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "verify_checkout_session"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("expected_currency", fn_src)

    def test_bills_csv_import_caps_rows_and_email_fanout(self):
        """import_bills_csv must enforce byte, row, and email fanout limits."""
        src = self._read("api/app/payments/bills.py")
        self.assertIn("MAX_BILLS_CSV_BYTES", src)
        self.assertIn("MAX_BILLS_CSV_ROWS", src)
        self.assertIn("MAX_BILLS_CSV_EMAILS", src)
