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

"""Regression tests for Round 43 security hardening."""

import ast
import pathlib
import sys
import unittest
from contextlib import contextmanager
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


class TestRound43PaidCascadeDeleteGuards(unittest.TestCase):
    def test_calendar_facility_and_program_delete_static(self):
        fac_src = _func_source("api/app/calendar_mod.py", "delete_facility")
        self.assertIn("conn.transaction()", fac_src)
        self.assertIn("FROM reservable_facilities WHERE id = %s FOR UPDATE", fac_src)
        self.assertIn("FROM facility_reservations", fac_src)
        self.assertIn("LOWER(payment_status) = 'paid'", fac_src)
        self.assertIn("409", fac_src)

        prog_src = _func_source("api/app/calendar_programs.py", "delete_program")
        self.assertIn("conn.transaction()", prog_src)
        self.assertIn("FROM recreation_programs WHERE id = %s FOR UPDATE", prog_src)
        self.assertIn("FROM program_registrations", prog_src)
        self.assertIn("LOWER(payment_status) = 'paid'", prog_src)
        self.assertIn("409", prog_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_delete_facility_and_program_reject_paid_children(self):
        from fastapi import HTTPException
        from app import calendar_mod, calendar_programs

        class _FakeConn:
            def __init__(self, responses):
                self._responses = list(responses)
                self.queries = []

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                self.queries.append(str(q))
                res = MagicMock()
                res.fetchone.return_value = self._responses.pop(0) if self._responses else None
                return res

        @contextmanager
        def _fake_pool_conn(conn):
            yield conn

        fac_conn = _FakeConn([(1,), (1,)])
        with patch.object(calendar_mod, "require_not_demo_mode"), patch.object(
            calendar_mod.pool, "connection", side_effect=lambda: _fake_pool_conn(fac_conn)
        ):
            with self.assertRaises(HTTPException) as ctx:
                calendar_mod.delete_facility(1, {"username": "staff"})
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertFalse(any("DELETE FROM reservable_facilities" in q for q in fac_conn.queries))

        prog_conn = _FakeConn([(5, "Swim"), (1,)])
        with patch.object(calendar_programs, "require_not_demo_mode"), patch.object(
            calendar_programs.pool, "connection", side_effect=lambda: _fake_pool_conn(prog_conn)
        ):
            with self.assertRaises(HTTPException) as ctx:
                calendar_programs.delete_program(5, {"username": "staff"})
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertFalse(any("DELETE FROM recreation_programs" in q for q in prog_conn.queries))


class TestRound43AiToolsParityHardening(unittest.TestCase):
    def test_exec_civic_and_exec_admin_static(self):
        civic_src = (REPO_ROOT / "api/app/ai_tools_ext/exec_civic.py").read_text(encoding="utf-8")
        self.assertIn("FROM council_submissions WHERE id = %s FOR UPDATE", civic_src)
        self.assertNotIn("VALUES ('TEMP'", civic_src)
        self.assertIn("REC-{year}-TMP-", civic_src)
        self.assertIn("SELECT id, status FROM permits WHERE permit_number = %s FOR UPDATE", civic_src)
        self.assertIn('{"denied", "withdrawn", "expired", "closed"}', civic_src)

        admin_src = (REPO_ROOT / "api/app/ai_tools_ext/exec_admin.py").read_text(encoding="utf-8")
        self.assertIn("validate_optional_email", admin_src)
        self.assertIn("FROM municipal_bills WHERE reference_number = %s FOR UPDATE", admin_src)
        self.assertIn("date.fromisoformat(raw_due_date)", admin_src)
        self.assertIn("FROM users WHERE username = %s FOR UPDATE", admin_src)
        self.assertIn(
            "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE",
            admin_src,
        )

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_ai_tools_block_terminal_permit_bad_email_and_bad_due_date(self):
        from app.ai_tools_ext.exec_admin import execute_admin_ext_tool
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        conn = MagicMock()
        res_row = MagicMock()
        res_row.fetchone.return_value = (12, "closed")
        conn.execute.return_value = res_row

        out, action = execute_civic_ext_tool(
            conn,
            "add_permit_fee",
            {"permit_number": "PRM-2026-0001", "amount_dollars": 50.0, "description": "Late fee"},
            {"id": 1, "role": "admin", "permissions": ["*"]},
            "admin",
        )
        self.assertFalse(out["ok"])
        self.assertIn("closed", out["error"].lower())
        self.assertIsNone(action)

        out_email, _ = execute_admin_ext_tool(
            MagicMock(),
            "update_directory_entry",
            {"entry_id": 1, "email": "not-an-email"},
            {"id": 1, "role": "admin", "permissions": ["*"]},
            "admin",
        )
        self.assertFalse(out_email["ok"])

        bill_conn = MagicMock()
        bill_res = MagicMock()
        bill_res.fetchone.return_value = (9, "utility", "unpaid")
        bill_conn.execute.return_value = bill_res
        out_due, _ = execute_admin_ext_tool(
            bill_conn,
            "update_bill",
            {"reference_number": "UTIL-1", "due_date": "12/31/2026"},
            {"id": 1, "role": "admin", "permissions": ["*"]},
            "admin",
        )
        self.assertFalse(out_due["ok"])
        self.assertIn("YYYY-MM-DD", out_due["error"])


class TestRound43CouncilSubmissionsLocking(unittest.TestCase):
    def test_council_submission_mutations_use_for_update_transactions(self):
        for fn in (
            "approve_council_submission_document",
            "decline_council_submission_document",
            "accept_council_submission",
            "decline_council_submission",
            "update_council_submission",
            "delete_council_submission",
        ):
            src = _func_source("api/app/agendas/council_submissions.py", fn)
            self.assertIn("conn.transaction()", src, f"{fn} missing conn.transaction()")
            self.assertIn("FOR UPDATE", src, f"{fn} missing FOR UPDATE lock")


class TestRound43AdminLockoutGuards(unittest.TestCase):
    def test_users_update_and_delete_lock_and_protect_admins(self):
        upd_src = _func_source("api/app/users.py", "update_user")
        self.assertIn("conn.transaction()", upd_src)
        self.assertIn("FROM users WHERE id = %s FOR UPDATE", upd_src)
        self.assertIn(
            "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE",
            upd_src,
        )
        self.assertIn("Cannot disable the last active administrator", upd_src)

        del_src = _func_source("api/app/users.py", "delete_user")
        self.assertIn("conn.transaction()", del_src)
        self.assertIn("SELECT id, username, role FROM users WHERE id = %s FOR UPDATE", del_src)
        self.assertIn('target[2] == "admin"', del_src)
        self.assertIn("Cannot delete an administrator account", del_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_delete_user_rejects_admin_and_update_user_rejects_last_admin_disable(self):
        from fastapi import HTTPException
        from app import users

        class _FakeConn:
            def __init__(self, fetchone_vals=None, fetchall_vals=None):
                self._fo = list(fetchone_vals or [])
                self._fa = list(fetchall_vals or [])
                self.queries = []

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                self.queries.append(str(q))
                res = MagicMock()
                if "ORDER BY id FOR UPDATE" in str(q):
                    res.fetchall.return_value = self._fa.pop(0) if self._fa else []
                else:
                    res.fetchone.return_value = self._fo.pop(0) if self._fo else None
                return res

        @contextmanager
        def _fake_pool_conn(conn):
            yield conn

        del_conn = _FakeConn(fetchone_vals=[(2, "other_admin", "admin")])
        with patch.object(users, "require_not_demo_mode"), patch.object(
            users.pool, "connection", side_effect=lambda: _fake_pool_conn(del_conn)
        ):
            with self.assertRaises(HTTPException) as ctx:
                users.delete_user(2, {"id": 1, "username": "admin"})
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertFalse(any("DELETE FROM users" in q for q in del_conn.queries))

        upd_conn = _FakeConn(fetchone_vals=[(2, "admin", "a@example.com")], fetchall_vals=[[(2,)]])
        with patch.object(users, "require_not_demo_mode"), patch.object(
            users.pool, "connection", side_effect=lambda: _fake_pool_conn(upd_conn)
        ):
            with self.assertRaises(HTTPException) as ctx:
                users.update_user(2, users.UpdateUserIn(is_active=False), {"id": 1, "username": "admin"})
            self.assertEqual(ctx.exception.status_code, 400)


class TestRound43BillingDelinquencyAndStripeHardening(unittest.TestCase):
    def test_delinquency_dispatch_and_stripe_routes_static(self):
        delinq_src = _func_source("api/app/payments/bills.py", "run_daily_late_fees_and_delinquency")
        self.assertIn("FOR UPDATE SKIP LOCKED", delinq_src)
        self.assertIn("last_delinquency_notice_date", delinq_src)
        self.assertIn("RETURNING id", delinq_src)
        self.assertIn("pending_delinq_emails", delinq_src)

        stripe_full = (REPO_ROOT / "api/app/payments/stripe_routes.py").read_text(encoding="utf-8")
        self.assertIn('"closed"', stripe_full)
        self.assertIn("'closed'", stripe_full)

        cfg_src = _func_source("api/app/payments/stripe_routes.py", "update_stripe_config")
        self.assertIn("record_audit(", cfg_src)
        self.assertIn("integrations.stripe_update", cfg_src)

        mark_src = _func_source("api/app/payments/stripe_routes.py", "_mark_item_paid")
        self.assertIn("paid_amount_cents", mark_src)

        verify_src = _func_source("api/app/payments/stripe_routes.py", "verify_checkout_session")
        self.assertIn("conn.transaction()", verify_src)
        self.assertIn("paid_amount_cents=int(raw_total)", verify_src)

        wh_src = _func_source("api/app/payments/stripe_routes.py", "stripe_webhook")
        self.assertIn("conn.transaction()", wh_src)
        self.assertIn("paid_amount_cents=int(raw_total)", wh_src)


class TestRound43RecordsExpirationAndDateValidation(unittest.TestCase):
    def test_records_date_validation_and_fail_closed_static(self):
        vis_src = _func_source("api/app/records.py", "_is_publicly_visible")
        self.assertIn("except ValueError:", vis_src)
        self.assertIn("return False", vis_src)

        create_src = _func_source("api/app/records.py", "create_record")
        self.assertIn('_validate_optional_iso_date(body.effective_date, "effective_date")', create_src)
        self.assertIn('_validate_optional_iso_date(body.expiration_date, "expiration_date")', create_src)

        update_src = _func_source("api/app/records.py", "update_record")
        self.assertIn('_validate_optional_iso_date(body.effective_date, "effective_date")', update_src)
        self.assertIn('_validate_optional_iso_date(body.expiration_date, "expiration_date")', update_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_is_publicly_visible_fails_closed_on_malformed_expiration(self):
        from fastapi import HTTPException
        from app import records

        self.assertFalse(
            records._is_publicly_visible(
                {"is_public": True, "auto_unpublish_on_expire": True, "expiration_date": "12/01/2025"}
            )
        )
        with self.assertRaises(HTTPException) as ctx:
            records._validate_optional_iso_date("12/01/2025", "expiration_date")
        self.assertEqual(ctx.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
