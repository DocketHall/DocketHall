# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 42 security regression tests (static/AST + behavioral unit tests)."""

from __future__ import annotations

import ast
import pathlib
import sys
import unittest
from unittest.mock import MagicMock, patch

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
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401

    _HAS_API_DEPS = True
except ImportError:
    _HAS_API_DEPS = False


class _FakeConnBase:
    """Minimal context-manager connection stub supporting conn.transaction()."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def transaction(self):
        return self


class TestRound42UtilityBillingHardening(unittest.TestCase):
    """Finding 1: Utility billing concurrency, print-mail claim, card gate, delete guard, and negative totals."""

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

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_utilities_behavioral_guards(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app import utilities

        # 1) apply_for_utility_account blocks non-staff when utilities public card is disabled
        body = utilities.AccountApplicationIn(
            customer_name="Jane Citizen",
            service_address="100 Main St",
        )
        applicant = {"username": "citizen1", "role": "applicant", "permissions": ["permits.submit"]}
        with (
            patch.object(utilities, "require_not_demo_mode"),
            patch.object(utilities, "is_public_card_enabled", return_value=False),
        ):
            with self.assertRaises(HTTPException) as ctx:
                utilities.apply_for_utility_account(body, user=applicant)
            self.assertEqual(ctx.exception.status_code, 404)

        # 2) delete_utility_account rejects tax-certified account
        class _CertifiedConn(_FakeConnBase):
            def execute(self, q, params=None):
                res = MagicMock()
                if "SELECT account_number, tax_certified_year" in str(q):
                    res.fetchone.return_value = ("1001-01", 2026)
                else:
                    res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _CertifiedConn()
        staff = {"username": "clerk", "role": "staff", "permissions": ["utilities.manage"]}
        with (
            patch.object(utilities, "require_not_demo_mode"),
            patch.object(utilities, "pool", fake_pool),
        ):
            with self.assertRaises(HTTPException) as ctx:
                utilities.delete_utility_account(7, user=staff)
            self.assertEqual(ctx.exception.status_code, 409)

        # 3) mail_utility_batch skips external API when atomic claim fails (already claimed concurrently)
        class _MailRaceConn(_FakeConnBase):
            def execute(self, q, params=None):
                qs = str(q)
                res = MagicMock()
                if "FROM core_integrations" in qs:
                    res.fetchone.return_value = (True, "live_key", {"vendor": "lob"})
                elif "FROM municipal_bills" in qs:
                    res.fetchall.return_value = [(
                        10, "UTIL-1", "utility", "1001", "Jane", "j@example.com",
                        "1 Main", "Water", "$50.00", "2026-12-31", "unpaid", None,
                        "", "", "", "clerk", None, None, [], "", False, "", "",
                        "4000", {"mailing_address_line1": "1 Main", "mailing_city": "Oak", "mailing_state": "MN", "mailing_zip": "55000"},
                        "", "", "", None,
                    )]
                elif "mail_status = 'sending'" in qs:
                    res.fetchone.return_value = None  # already claimed by another worker
                else:
                    res.fetchone.return_value = None
                return res

        fake_pool2 = MagicMock()
        fake_pool2.connection.return_value = _MailRaceConn()
        send_mock = MagicMock()
        with (
            patch.object(utilities, "pool", fake_pool2),
            patch.object(utilities, "_send_letter_to_print_mail_api", send_mock),
            patch.object(utilities, "record_audit"),
        ):
            out = utilities.mail_utility_batch("BATCH-1", user=staff)
            self.assertEqual(out["sent_count"], 0)
            self.assertEqual(out["skipped_count"], 1)
            send_mock.assert_not_called()


class TestRound42BillingLateFeesAndDeletion(unittest.TestCase):
    """Finding 2: Late-fee double-application race and delete_bill FOR UPDATE lock."""

    def test_payments_bills_static_locking(self):
        src, tree = _parse_file("payments/bills.py")

        del_src = ast.get_source_segment(src, _find_func(tree, "delete_bill")) or ""
        self.assertIn("FOR UPDATE", del_src)

        late_src = ast.get_source_segment(src, _find_func(tree, "_apply_late_fees_impl")) or ""
        self.assertIn("with conn.transaction():", late_src)
        self.assertIn("FOR UPDATE SKIP LOCKED", late_src)
        self.assertIn("AND late_fee_applied = FALSE", late_src)
        self.assertIn("RETURNING id", late_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_apply_late_fees_skips_when_atomic_update_returns_none(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.payments import bills

        class _LateFeeRaceConn(_FakeConnBase):
            def execute(self, q, params=None):
                qs = str(q)
                res = MagicMock()
                if "FOR UPDATE SKIP LOCKED" in qs:
                    res.fetchall.return_value = [(
                        1, "UTIL-1", "utility", "1001", "Jane", "j@example.com",
                        "1 Main", "Water", "$100.00", "2020-01-01", "unpaid", None,
                        "", "", "", "clerk", None, None, [], "", False, "", "",
                        "4000", {}, "", "", "", None,
                    )]
                elif "UPDATE municipal_bills SET amount_due" in qs:
                    res.fetchone.return_value = None  # raced with another worker
                return res

        email_mock = MagicMock()
        deferred_emails: list[tuple[str, str, str]] = []
        with patch("app.integrations.send_direct_email", email_mock):
            applied, emailed = bills._apply_late_fees_impl(
                _LateFeeRaceConn(),
                flat_cents=1000,
                pct=0.0,
                send_emails=True,
                actor="clerk",
                allowed_bill_types={"utility"},
                deferred_emails=deferred_emails,
            )
        self.assertEqual(applied, 0)
        self.assertEqual(emailed, 0)
        self.assertEqual(deferred_emails, [])
        email_mock.assert_not_called()


class TestRound42PermitFeeLedgerAndRenewals(unittest.TestCase):
    """Finding 3: Permit fee ledger locking/immutability and concurrent renewal deduplication."""

    def test_permits_fees_and_renewals_static(self):
        src, tree = _parse_file("permits/fees_and_renewals.py")

        lock_src = ast.get_source_segment(src, _find_func(tree, "_lock_mutable_permit")) or ""
        self.assertIn("SELECT status FROM permits WHERE id = %s FOR UPDATE", lock_src)
        self.assertIn("_TERMINAL_PERMIT_STATUSES", lock_src)

        guard_src = ast.get_source_segment(src, _find_func(tree, "_require_mutable_fee_entry")) or ""
        self.assertIn('"stripe"', guard_src)
        self.assertIn('"payment"', guard_src)

        for fn_name in ("add_fee_entry", "update_fee_entry", "delete_fee_entry", "calculate_permit_fees"):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("conn.transaction()", fn_src, f"{fn_name} must use conn.transaction()")
            self.assertIn("_lock_mutable_permit", fn_src, f"{fn_name} must lock parent permit")

        for fn_name in ("update_fee_entry", "delete_fee_entry"):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("FOR UPDATE", fn_src)
            self.assertIn("_require_mutable_fee_entry", fn_src)

        ren_src = ast.get_source_segment(src, _find_func(tree, "run_recurring_renewals")) or ""
        self.assertIn("ON CONFLICT (reference_number) DO NOTHING RETURNING id", ren_src)
        self.assertIn("if not inserted:", ren_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_permit_ledger_and_renewals_behavioral(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app.permits import fees_and_renewals as fr

        # Terminal permit blocked
        class _TerminalPermitConn(_FakeConnBase):
            def execute(self, q, params=None):
                res = MagicMock()
                res.fetchone.return_value = ("denied",)
                return res

        with self.assertRaises(HTTPException) as ctx:
            fr._lock_mutable_permit(_TerminalPermitConn(), 12)
        self.assertEqual(ctx.exception.status_code, 409)

        # Stripe and paid payment entries immutable
        with self.assertRaises(HTTPException) as ctx:
            fr._require_mutable_fee_entry("payment", "unpaid", "stripe", action="delete")
        self.assertEqual(ctx.exception.status_code, 409)

        with self.assertRaises(HTTPException) as ctx:
            fr._require_mutable_fee_entry("payment", "paid", "check", action="modify")
        self.assertEqual(ctx.exception.status_code, 409)

        # A recorded payment or refund is protected whatever its stored status
        for entry_type in ("payment", "refund"):
            with self.assertRaises(HTTPException) as ctx:
                fr._require_mutable_fee_entry(entry_type, "unpaid", "check", action="delete")
            self.assertEqual(ctx.exception.status_code, 409)

        # Concurrent renewal does not send duplicate email when ON CONFLICT returns None
        class _RenewalRaceConn(_FakeConnBase):
            def execute(self, q, params=None):
                qs = str(q)
                res = MagicMock()
                if "to_regclass" in qs:
                    res.fetchone.return_value = ("municipal_bills",)
                elif "ON CONFLICT (reference_number) DO NOTHING RETURNING id" in qs:
                    res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _RenewalRaceConn()
        email_mock = MagicMock()
        sample_item = {
            "category": "business_license",
            "category_label": "Business License / Permit",
            "source_id": 1,
            "reference": "LIC-1",
            "bill_reference": "REN-LIC-1-2026",
            "bill_type": "license",
            "entity_name": "Acme",
            "email": "acme@example.com",
            "address": "1 Main",
            "description": "Renewal",
            "suggested_fee": "100.00",
            "expires_at": "2026-12-31",
            "days_remaining": 10,
            "bill_exists": False,
        }
        with (
            patch.object(fr, "is_module_enabled", return_value=True),
            patch.object(fr, "is_demo_mode", return_value=False),
            patch.object(fr, "pool", fake_pool),
            patch.object(fr, "_collect_upcoming_renewals", return_value=[sample_item]),
            patch.object(fr, "send_direct_email", email_mock),
        ):
            res = fr.run_recurring_renewals(days_ahead=30, send_emails=True)
            self.assertEqual(res["created_bills"], 0)
            self.assertEqual(res["skipped_existing"], 1)
            self.assertEqual(res["emailed"], 0)
            email_mock.assert_not_called()


class TestRound42FinalizedAgendasAndDemoMode(unittest.TestCase):
    """Finding 4: Custom finalized agenda categories and demo-mode guard on send_minutes_for_approval."""

    def test_agendas_packets_and_comments_static(self):
        src, tree = _parse_file("agendas/packets_and_comments.py")

        up_src = ast.get_source_segment(src, _find_func(tree, "_upload_standalone_agenda_pdf")) or ""
        self.assertIn("_is_council_finalized(conn, agenda_id)", up_src)
        self.assertNotIn("_is_finalized_agenda(", up_src)

        clr_src = ast.get_source_segment(src, _find_func(tree, "_clear_standalone_agenda_pdf")) or ""
        self.assertIn("_is_council_finalized(conn, agenda_id)", clr_src)
        self.assertNotIn("_is_finalized_agenda(", clr_src)

        send_src = ast.get_source_segment(src, _find_func(tree, "send_minutes_for_approval")) or ""
        self.assertIn("require_not_demo_mode(", send_src)
        self.assertIn("_require_agenda_not_finalized(", send_src)
        self.assertNotIn("_is_finalized_agenda(", send_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_send_minutes_demo_mode_blocked(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app.agendas import packets_and_comments as pc

        body = pc.SendMinutesForApprovalIn(target_agenda_id=2)
        with patch.object(pc, "require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="Demo mode")):
            with self.assertRaises(HTTPException) as ctx:
                pc.send_minutes_for_approval(1, body, user={"username": "clerk", "role": "staff", "id": 1})
            self.assertEqual(ctx.exception.status_code, 403)


class TestRound42AiToolLockingAndEmailValidation(unittest.TestCase):
    """Finding 5: AI tool facility booking FOR UPDATE lock and email validation."""

    def test_exec_search_records_static(self):
        src, _ = _parse_file("ai_assistant/exec_search_records.py")
        self.assertIn("from ..blog_utils import validate_optional_email", src)
        self.assertIn("SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE", src)
        # Ensure lock happens before conflict check in create_facility_reservation
        idx_res = src.index('if name == "create_facility_reservation":')
        res_block = src[idx_res:]
        self.assertLess(
            res_block.index("SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE"),
            res_block.index("_find_reservation_conflict("),
        )
        self.assertIn("validate_optional_email", res_block)
        idx_dir = src.index('if name == "create_directory_entry":')
        dir_block = src[idx_dir:src.index('if name == "create_faq":')]
        self.assertIn("validate_optional_email", dir_block)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_ai_tools_reject_invalid_email_and_lock_facility(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_assistant import exec_search_records as esr

        conn = MagicMock()
        user = {"username": "clerk", "role": "staff", "permissions": ["directory.manage", "calendar.manage"]}

        # Invalid directory email rejected
        out, meta = esr.execute_search_records_tool(
            conn,
            "create_directory_entry",
            {"name": "Bob", "email": "bad\r\nBcc:evil@example.com"},
            user,
            "clerk",
        )
        self.assertFalse(out["ok"])
        self.assertIsNone(meta)
        conn.execute.assert_not_called()

        # Invalid requester_email rejected
        out2, meta2 = esr.execute_search_records_tool(
            conn,
            "create_facility_reservation",
            {"facility_name": "Pavilion", "event_date": "2026-12-20", "requester_email": "not-an-email"},
            user,
            "clerk",
        )
        self.assertFalse(out2["ok"])
        self.assertIsNone(meta2)


if __name__ == "__main__":
    unittest.main()
