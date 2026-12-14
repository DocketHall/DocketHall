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

"""Regression tests for Round 47 security hardening."""

import ast
import pathlib
import sys
import unittest
from contextlib import nullcontext
from unittest.mock import MagicMock, patch

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401

    _HAS_API_DEPS = True
except Exception:
    _HAS_API_DEPS = False


def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


class TestRound47SavepointIsolationAndFailClosed(unittest.TestCase):
    def test_storage_orphan_scanner_uses_savepoints_and_narrow_undefined_table_static(self):
        full_src = (REPO_ROOT / "api/app/backup/storage_admin.py").read_text(encoding="utf-8")
        self.assertIn("from psycopg.errors import UndefinedTable", full_src)

        fn_src = _func_source("api/app/backup/storage_admin.py", "_collect_referenced_keys")
        self.assertGreaterEqual(fn_src.count("with conn.transaction():"), 4)
        self.assertGreaterEqual(fn_src.count("except UndefinedTable:"), 4)
        self.assertNotIn("except Exception:", fn_src)

    def test_pdf_audit_collector_uses_savepoints_and_narrow_undefined_table_static(self):
        full_src = (REPO_ROOT / "api/app/pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("from psycopg.errors import UndefinedTable", full_src)

        fn_src = _func_source("api/app/pdf_remediate.py", "_collect_audit_targets")
        self.assertIn("with conn.transaction():", fn_src)
        self.assertIn("except UndefinedTable:", fn_src)
        self.assertNotIn("except Exception:", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_collect_referenced_keys_skips_undefined_table_and_fails_closed_on_other_errors(self):
        from psycopg.errors import UndefinedTable
        from app.backup import storage_admin

        class _FakeResult:
            def __init__(self, rows):
                self._rows = rows

            def fetchall(self):
                return self._rows

            def fetchone(self):
                return self._rows[0] if self._rows else None

        class _FakeConn:
            def __init__(self, fail_unexpected: bool = False):
                self.tx_count = 0
                self.fail_unexpected = fail_unexpected

            def transaction(self):
                self.tx_count += 1
                return nullcontext()

            def execute(self, sql, params=None):
                if "permit_documents" in sql:
                    if self.fail_unexpected:
                        raise RuntimeError("transient connection failure")
                    raise UndefinedTable("relation permit_documents does not exist")
                if "agenda_documents" in sql:
                    return _FakeResult([("agendas/item1.pdf", "Item 1")])
                return _FakeResult([])

        conn_ok = _FakeConn(fail_unexpected=False)
        refs, _ = storage_admin._collect_referenced_keys(conn_ok)
        self.assertIn("agendas/item1.pdf", refs)
        self.assertGreaterEqual(conn_ok.tx_count, 4)

        conn_err = _FakeConn(fail_unexpected=True)
        with self.assertRaises(RuntimeError):
            storage_admin._collect_referenced_keys(conn_err)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_collect_audit_targets_skips_undefined_table_and_fails_closed_on_other_errors(self):
        from psycopg.errors import UndefinedTable
        from app import pdf_remediate

        class _FakeResult:
            def __init__(self, rows):
                self._rows = rows

            def fetchall(self):
                return self._rows

        class _FakeConn:
            def __init__(self, fail_unexpected: bool = False):
                self.fail_unexpected = fail_unexpected

            def transaction(self):
                return nullcontext()

            def execute(self, sql, params=None):
                if "FROM agenda_documents" in sql:
                    if self.fail_unexpected:
                        raise RuntimeError("db error")
                    raise UndefinedTable("missing table")
                if "FROM agendas" in sql:
                    return _FakeResult([(1, "agendas/pkt.pdf", "Meeting", "packet.pdf")])
                return _FakeResult([])

        targets = pdf_remediate._collect_audit_targets(_FakeConn(fail_unexpected=False))
        self.assertTrue(any(t["object_key"] == "agendas/pkt.pdf" for t in targets))

        with self.assertRaises(RuntimeError):
            pdf_remediate._collect_audit_targets(_FakeConn(fail_unexpected=True))


class TestRound47StripeMarkItemPaidLocking(unittest.TestCase):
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

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_mark_item_paid_rejects_underpayment_for_reservation_and_program_registration(self):
        from fastapi import HTTPException
        from app.payments import stripe_routes

        for item_type in ("reservation", "program_registration"):
            conn = MagicMock()
            conn.execute.return_value.fetchone.return_value = ("$50.00",)
            with self.assertRaises(HTTPException) as ctx:
                stripe_routes._mark_item_paid(
                    conn,
                    item_type,
                    123,
                    "pi_test_123",
                    paid_amount_cents=2500,
                )
            self.assertEqual(ctx.exception.status_code, 400)


class TestRound47SsoAutoProvisioningHardening(unittest.TestCase):
    def test_oidc_callback_handles_email_conflict_sanitizes_username_and_retries_unique_violation_static(self):
        full_src = (REPO_ROOT / "api/app/sso.py").read_text(encoding="utf-8")
        self.assertIn("from psycopg.errors import UniqueViolation", full_src)

        fn_src = _func_source("api/app/sso.py", "o365_login_callback")
        self.assertIn("SELECT 1 FROM users WHERE LOWER(email) = %s LIMIT 1", fn_src)
        self.assertIn("/?sso_error=email_conflict", fn_src)
        self.assertIn('re.sub(r"[^a-zA-Z0-9._-]+", "_",', fn_src)
        self.assertIn("with conn.transaction():", fn_src)
        self.assertIn("except UniqueViolation", fn_src)


class TestRound47UtilityCsvFloatValidationAndUniqueViolation(unittest.TestCase):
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

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_num_field_rejects_nan_inf_and_out_of_range(self):
        from app import utilities

        self.assertEqual(utilities._num_field({"amt": "123.45"}, "amt"), 123.45)
        self.assertEqual(utilities._num_field({"amt": "$1,234.50"}, "amt"), 1234.50)
        self.assertEqual(utilities._num_field({"amt": ""}, "amt"), 0.0)
        for bad in ("NaN", "nan", "Inf", "-Infinity", "1e12", "-1e12"):
            with self.assertRaises(ValueError):
                utilities._num_field({"amt": bad}, "amt")

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_create_facility_unique_violation_returns_409(self):
        from fastapi import HTTPException
        from psycopg.errors import UniqueViolation
        from app import calendar_mod

        fake_conn = MagicMock()
        fake_conn.transaction.return_value = nullcontext()
        fake_conn.execute.side_effect = UniqueViolation("duplicate key value")

        with (
            patch.object(calendar_mod, "require_not_demo_mode"),
            patch.object(calendar_mod.pool, "connection", return_value=nullcontext(fake_conn)),
        ):
            body = calendar_mod.FacilityIn(name="Community Hall")
            with self.assertRaises(HTTPException) as ctx:
                calendar_mod.create_facility(body, user={"username": "admin"})
            self.assertEqual(ctx.exception.status_code, 409)


class TestRound47AuditLoggingCoverage(unittest.TestCase):
    def test_preferences_and_branding_mutations_record_audit_static(self):
        prefs_src = (REPO_ROOT / "api/app/agendas/preferences.py").read_text(encoding="utf-8")
        self.assertIn("from ..audit import record_audit", prefs_src)

        expected = [
            ("api/app/agendas/preferences.py", "update_general_preferences", "branding.preferences_update"),
            ("api/app/agendas/preferences.py", "update_home_text", "branding.home_text_update"),
            ("api/app/agendas/preferences.py", "upload_preferences_logo", "branding.logo_upload"),
            ("api/app/agendas/preferences.py", "delete_preferences_logo", "branding.logo_delete"),
            ("api/app/agendas/preferences.py", "upload_preferences_hero", "branding.hero_upload"),
            ("api/app/agendas/preferences.py", "delete_preferences_hero", "branding.hero_delete"),
            ("api/app/agendas/preferences.py", "update_preferences", "agendas.preferences_update"),
        ]
        for rel_path, fn_name, action in expected:
            fn_src = _func_source(rel_path, fn_name)
            self.assertIn("record_audit(", fn_src, f"{fn_name} missing record_audit")
            self.assertIn(f'"{action}"', fn_src, f"{fn_name} missing action {action}")

        branding_fn = _func_source("api/app/branding.py", "update_branding_home_text")
        self.assertIn('actor=user["username"]', branding_fn)

    def test_tenancy_pages_forms_and_calendar_mutations_record_audit_static(self):
        expected = [
            ("api/app/tenancy.py", "create_tenant", "tenant.create"),
            ("api/app/tenancy.py", "update_tenant", "tenant.update"),
            ("api/app/pages.py", "update_quick_link", "pages.quick_link_update"),
            ("api/app/pages.py", "delete_quick_link", "pages.quick_link_delete"),
            ("api/app/forms.py", "update_submission", "form.submission_update"),
            ("api/app/calendar_mod.py", "create_facility", "calendar.facility_create"),
            ("api/app/calendar_mod.py", "update_facility", "calendar.facility_update"),
            ("api/app/calendar_mod.py", "delete_facility", "calendar.facility_delete"),
            ("api/app/calendar_mod.py", "update_reservation", "calendar.reservation_update"),
            ("api/app/calendar_mod.py", "delete_reservation", "calendar.reservation_delete"),
        ]
        for rel_path, fn_name, action in expected:
            fn_src = _func_source(rel_path, fn_name)
            self.assertIn("record_audit(", fn_src, f"{fn_name} missing record_audit")
            self.assertIn(f'"{action}"', fn_src, f"{fn_name} missing action {action}")


if __name__ == "__main__":
    unittest.main()
