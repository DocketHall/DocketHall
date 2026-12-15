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

"""Regression tests for Round 49 security hardening."""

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


class TestRound49NestedPoolAndStarvation(unittest.TestCase):
    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_apply_utility_late_fees_dispatches_email_after_pool_exit(self):
        from app import integrations, utilities

        state = {"in_conn": False}
        fake_conn = MagicMock()

        def _exec(q, params=None):
            res = MagicMock()
            if "FROM utility_billing_settings" in str(q):
                res.fetchone.return_value = ("flat", 10.0, 0.0, 5, 100.0, 25.0)
            return res

        fake_conn.execute.side_effect = _exec

        @contextmanager
        def _fake_pool():
            state["in_conn"] = True
            try:
                yield fake_conn
            finally:
                state["in_conn"] = False

        def _fake_apply_impl(conn, **kwargs):
            self.assertIsNotNone(kwargs.get("deferred_emails"))
            kwargs["deferred_emails"].append(("r@example.com", "Subj", "Body"))
            return 1, 1

        def _fake_send(*args, **kwargs):
            self.assertFalse(state["in_conn"], "send_direct_email must not run while pool.connection() is held")

        with (
            patch.object(utilities.pool, "connection", side_effect=_fake_pool),
            patch.object(
                utilities,
                "_row_to_settings",
                return_value={"late_fee_mode": "flat", "late_fee_flat": 10.0, "late_penalty_pct": 0.0, "late_fee_grace_days": 5},
            ),
            patch("app.payments.bills._apply_late_fees_impl", side_effect=_fake_apply_impl),
            patch.object(integrations, "send_direct_email", side_effect=_fake_send) as mock_send,
        ):
            res = utilities.apply_utility_late_fees(MagicMock(), send_emails=True, user={"username": "staff"})
        self.assertEqual(res["applied"], 1)
        mock_send.assert_called_once()

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_mail_utility_batch_releases_conn_before_http_send(self):
        from app import utilities

        state = {"in_conn": False}
        fake_conn = MagicMock()

        @contextmanager
        def _fake_tx():
            yield fake_conn

        fake_conn.transaction.side_effect = _fake_tx

        def _exec(q, params=None):
            res = MagicMock()
            s = str(q)
            if "FROM municipal_bills" in s and "SELECT" in s:
                res.fetchall.return_value = [(1, "UTIL-0001")]
            elif "UPDATE municipal_bills SET mail_provider" in s and "RETURNING id" in s:
                res.fetchone.return_value = (1,)
            return res

        fake_conn.execute.side_effect = _exec

        @contextmanager
        def _fake_pool():
            state["in_conn"] = True
            try:
                yield fake_conn
            finally:
                state["in_conn"] = False

        def _fake_http(*args, **kwargs):
            self.assertFalse(state["in_conn"], "print-mail HTTP call must not hold a DB connection")
            return "ltr_123"

        with (
            patch.object(utilities, "require_not_demo_mode"),
            patch.object(utilities.pool, "connection", side_effect=_fake_pool),
            patch.object(utilities, "_load_print_mail_runtime", return_value=(True, "lob", "key", {})),
            patch.object(utilities, "_row_to_bill", return_value={"id": 1, "reference_number": "UTIL-0001"}),
            patch.object(utilities, "_resolve_bill_mailing_address", return_value=({"name": "A"}, "")),
            patch.object(utilities, "_render_utility_statement_pdf", return_value=b"%PDF-1.4"),
            patch.object(utilities, "_send_letter_to_print_mail_api", side_effect=_fake_http),
            patch.object(utilities, "record_audit"),
        ):
            res = utilities.mail_utility_batch("batch-1", user={"username": "staff"})
        self.assertEqual(res["sent_count"], 1)

    def test_apply_bill_payment_and_review_as_built_pass_conn_to_audit(self):
        bills_src = _func_source("api/app/payments/bills.py", "apply_bill_payment")
        self.assertIn("conn=conn", bills_src)
        rev_src = _func_source("api/app/permits/routes.py", "review_as_built")
        self.assertIn("conn.transaction()", rev_src)
        self.assertIn("FOR UPDATE", rev_src)
        self.assertIn("conn=conn", rev_src)


class TestRound49LocksAtomicityAndThreads(unittest.TestCase):
    def test_permit_mutations_acquire_for_update_locks(self):
        for fn in ("submit_draft_permit", "update_permit", "delete_permit"):
            src = _func_source("api/app/permits/routes.py", fn)
            self.assertIn("FOR UPDATE", src, f"{fn} missing FOR UPDATE")
            self.assertIn("conn.transaction()", src, f"{fn} missing conn.transaction()")
        del_src = _func_source("api/app/permits/routes.py", "delete_permit")
        self.assertIn("AND status = 'draft'", del_src)

    def test_agenda_packet_mutations_are_transactional_and_locked(self):
        send_src = _func_source("api/app/agendas/packets_and_comments.py", "send_minutes_for_approval")
        self.assertIn("with pool.connection() as conn, conn.transaction():", send_src)
        up_src = _func_source("api/app/agendas/packets_and_comments.py", "_upload_standalone_agenda_pdf")
        self.assertIn("FOR UPDATE", up_src)
        self.assertIn("_is_council_finalized", up_src)
        clr_src = _func_source("api/app/agendas/packets_and_comments.py", "_clear_standalone_agenda_pdf")
        self.assertIn("FOR UPDATE", clr_src)
        self.assertIn("conn.transaction()", clr_src)

    def test_delete_record_file_removes_storage_outside_db_conn(self):
        src = _func_source("api/app/records.py", "delete_record_file")
        self.assertIn("conn.transaction()", src)
        self.assertIn("record_audit(", src)
        self.assertLess(src.index("rec = _get_record_or_404"), src.index("_remove_storage_objects([row[0]])"))

    def test_update_inspection_uses_transaction_and_audit_logs_present(self):
        insp_src = _func_source("api/app/permits/workflow_and_inspections.py", "update_inspection")
        self.assertIn("with pool.connection() as conn, conn.transaction():", insp_src)

        for rel, fns in (
            ("api/app/records.py", ("create_record", "update_record", "delete_record", "upload_record_file", "delete_record_file")),
            ("api/app/permits/routes.py", ("update_portal_settings", "create_permit_type", "update_permit_type", "delete_permit_type", "create_permit_use", "update_permit_use", "delete_permit_use")),
            ("api/app/permits/fees_and_renewals.py", ("add_fee_entry", "update_fee_entry", "delete_fee_entry", "calculate_permit_fees")),
            ("api/app/calendar_mod.py", ("create_calendar_event", "update_calendar_event", "delete_calendar_event")),
        ):
            for fn in fns:
                self.assertIn("record_audit(", _func_source(rel, fn), f"{rel}:{fn} missing record_audit")


if __name__ == "__main__":
    unittest.main()
