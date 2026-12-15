# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 40 security regression tests (static/AST + behavioral unit tests)."""

from __future__ import annotations

import ast
import asyncio
import pathlib
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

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


class TestRound40UtilityLateFeeScope(unittest.TestCase):
    """Finding 1: Utility late-fee endpoint must scope to utility bills only."""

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

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_apply_late_fees_impl_rejects_none_and_utility_endpoint_scopes_to_utility(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app import utilities
        from app.payments import bills

        class _BoomConn(_FakeConnBase):
            def execute(self, *args, **kwargs):
                raise AssertionError("DB must not be queried when allowed_bill_types is None")

        with self.assertRaises(ValueError):
            bills._apply_late_fees_impl(_BoomConn(), flat_cents=500, pct=0.0, allowed_bill_types=None)

        executed: list[tuple[str, tuple]] = []

        class _SettingsAndBillsConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = q.as_string(None) if hasattr(q, "as_string") else str(q)
                executed.append((s, tuple(params) if isinstance(params, (list, tuple)) else (params,)))
                res = MagicMock()
                if "FROM utility_billing_settings" in s:
                    # 28 columns matching _SETTINGS_COLS
                    res.fetchone.return_value = (
                        "City Water", "", "", "", "", "", "", "", "", "", "",
                        "flat", 0.0, 10.0, 0, 0.0, 11, 0.0, "",
                        0.0, 1000.0, 0.0, [], 0.0, 1000.0, 0.0, [], "4000-UTIL",
                    )
                else:
                    res.fetchall.return_value = []
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _SettingsAndBillsConn()

        with patch.object(utilities, "pool", fake_pool):
            out = utilities.apply_utility_late_fees(
                request=MagicMock(),
                send_emails=False,
                user={"username": "util_clerk"},
            )
        self.assertEqual(out["applied"], 0)
        bill_queries = [(s, p) for s, p in executed if "FROM municipal_bills" in s]
        self.assertEqual(len(bill_queries), 1)
        self.assertIn("bill_type = ANY(%s)", bill_queries[0][0])
        self.assertEqual(bill_queries[0][1][1], ["utility"])


class TestRound40PermitRenewalHardening(unittest.TestCase):
    """Finding 2: Permit renewal must enforce renewable status, active catalog, validation, and finalization."""

    def test_renew_permit_static_guards(self):
        src, tree = _parse_file("permits/workflow_and_inspections.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "renew_permit")) or ""
        self.assertIn("_RENEWABLE_PERMIT_STATUSES", fn_src)
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("is_active = TRUE", fn_src)
        self.assertIn("_validate_submission_fields(", fn_src)
        self.assertIn("_finalize_permit_submission(", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_renew_permit_rejects_non_renewable_statuses_and_inactive_catalog(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app.permits import workflow_and_inspections as wf

        base_src = {
            "id": 10,
            "permit_number": "PRM-2026-0010",
            "applicant_user_id": 7,
            "applicant_username": "alice",
            "permit_type_id": 1,
            "permit_use_id": 2,
            "permit_type_name": "Building",
            "permit_use_name": "Deck",
            "applicant_name": "Alice Smith",
            "applicant_email": "alice@example.com",
            "applicant_phone": "555-0100",
            "property_address": "123 Main St",
            "building_name": "",
            "suite_name": "",
            "parcel_id": "P-1",
            "owner_name": "Alice Smith",
            "contractor_id": None,
            "contractor_name": "",
            "contractor_license": "",
            "project_description": "Deck",
            "estimated_value": "5000",
            "project_name": "",
            "custom_data": {},
            "accepted_terms": True,
            "fee_amount": "$50.00",
            "permit_kind": "construction",
            "status": "draft",
        }
        user = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}

        class _NoOpConn(_FakeConnBase):
            def execute(self, *args, **kwargs):
                res = MagicMock()
                res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _NoOpConn()

        for bad_status in ("draft", "denied", "submitted", "under_review", "needs_info", "withdrawn"):
            src = dict(base_src, status=bad_status)
            with (
                patch.object(wf, "pool", fake_pool),
                patch.object(wf, "_get_permit_or_404", return_value=src),
                patch.object(wf, "_check_permit_access"),
            ):
                with self.assertRaises(HTTPException) as ctx:
                    wf.renew_permit(10, MagicMock(), user)
                self.assertEqual(ctx.exception.status_code, 400, f"Status {bad_status!r} should be rejected")

        # Issued permit with inactive permit_type is rejected
        issued_src = dict(base_src, status="issued")
        with (
            patch.object(wf, "pool", fake_pool),
            patch.object(wf, "_get_permit_or_404", return_value=issued_src),
            patch.object(wf, "_check_permit_access"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                wf.renew_permit(10, MagicMock(), user)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("no longer active", ctx.exception.detail.lower())

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_renew_permit_validates_and_finalizes_valid_issued_permit(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app.permits import routes as permit_routes
        from app.permits import workflow_and_inspections as wf

        issued_src = {
            "id": 10,
            "permit_number": "PRM-2026-0010",
            "applicant_user_id": 7,
            "applicant_username": "alice",
            "permit_type_id": 1,
            "permit_use_id": 2,
            "permit_type_name": "Building",
            "permit_use_name": "Deck",
            "applicant_name": "Alice Smith",
            "applicant_email": "alice@example.com",
            "applicant_phone": "555-0100",
            "property_address": "123 Main St",
            "building_name": "",
            "suite_name": "",
            "parcel_id": "P-1",
            "owner_name": "Alice Smith",
            "contractor_id": 3,
            "contractor_name": "Acme Builders",
            "contractor_license": "LIC-99",
            "project_description": "Deck",
            "estimated_value": "5000",
            "project_name": "Backyard",
            "custom_data": {},
            "accepted_terms": True,
            "fee_amount": "$50.00",
            "permit_kind": "construction",
            "status": "issued",
        }
        t_row = (1, "Building", "construction", ["property_address"], [], [], "fixed_instant", 5000, 100, False)
        u_row = (2, "Deck", "$50.00")
        user = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}

        class _RenewConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "FROM permits" in s:
                    res.fetchone.return_value = None
                elif "FROM permit_types" in s:
                    res.fetchone.return_value = t_row
                elif "FROM permit_uses" in s:
                    res.fetchone.return_value = u_row
                elif "INSERT INTO permits" in s:
                    res.fetchone.return_value = (42,)
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _RenewConn()

        # Missing accepted_terms fails _validate_submission_fields
        no_terms = dict(issued_src, accepted_terms=False)
        with (
            patch.object(wf, "pool", fake_pool),
            patch.object(wf, "_get_permit_or_404", return_value=no_terms),
            patch.object(wf, "_check_permit_access"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                wf.renew_permit(10, MagicMock(), user)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("terms", ctx.exception.detail.lower())

        # Valid issued permit succeeds, calls _finalize_permit_submission, and notifies reviewer
        finalized = MagicMock(return_value=[("reviewer@city.gov", "Building")])
        review_email_mock = MagicMock()
        new_permit = dict(issued_src, id=42, permit_number="PRM-2026-0042", status="submitted")
        with (
            patch.object(wf, "pool", fake_pool),
            patch.object(wf, "_get_permit_or_404", side_effect=[issued_src, new_permit]),
            patch.object(wf, "_check_permit_access"),
            patch.object(permit_routes, "_finalize_permit_submission", finalized),
            patch.object(wf, "_send_review_request_email", review_email_mock),
            patch.object(wf, "_resolve_applicant_email", return_value="alice@example.com"),
            patch.object(wf, "_build_payment_context", return_value={"payable": False}),
            patch.object(wf, "send_notification_email"),
            patch.object(wf, "send_direct_email"),
        ):
            out = wf.renew_permit(10, MagicMock(), user)
        self.assertEqual(out["id"], 42)
        finalized.assert_called_once()
        review_email_mock.assert_called_once()


class TestRound40BillsCsvImportImmutabilityAndSync(unittest.TestCase):
    """Finding 3: CSV bill import must not mutate terminal bills and must sync utility balances."""

    def test_import_bills_csv_static_guards(self):
        src, tree = _parse_file("payments/bills.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "import_bills_csv")) or ""
        self.assertIn("_TERMINAL_BILL_STATUSES", fn_src)
        self.assertIn("payment_status NOT IN ('paid', 'certified_to_tax', 'rolled_over')", fn_src)
        self.assertIn("sync_utility_account_balance", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_import_bills_csv_skips_terminal_bills_and_syncs_utility_accounts(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app import utilities
        from app.payments import bills

        csv_body = (
            "reference_number,bill_type,account_number,payer_name,payer_email,service_address,description,amount_due,due_date\n"
            "UTIL-PAID-1,utility,ACCT-100,Jane Paid,jane@example.com,100 Main,Water,99.00,2026-12-31\n"
            "UTIL-TAX-1,utility,ACCT-200,Bob Tax,bob@example.com,200 Main,Water,55.00,2026-12-31\n"
            "UTIL-NEW-1,utility,ACCT-300,Sam New,sam@example.com,300 Main,Water,75.00,2026-12-31\n"
        ).encode("utf-8")

        fake_file = MagicMock()
        fake_file.read = AsyncMock(return_value=csv_body)
        inserted_refs: list[str] = []

        class _CsvConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "SELECT id, bill_type, payment_status, account_number" in s:
                    ref = params[0]
                    if ref == "UTIL-PAID-1":
                        res.fetchone.return_value = (1, "utility", "paid", "ACCT-100")
                    elif ref == "UTIL-TAX-1":
                        res.fetchone.return_value = (2, "utility", "certified_to_tax", "ACCT-200")
                    else:
                        res.fetchone.return_value = None
                elif "INSERT INTO municipal_bills" in s:
                    inserted_refs.append(params[0])
                    res.fetchone.return_value = (3,)
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _CsvConn()
        sync_mock = MagicMock()
        email_mock = MagicMock()
        user = {"username": "admin", "role": "admin", "permissions": ["*"]}

        with (
            patch("app.auth.is_demo_mode", return_value=False),
            patch.object(bills, "pool", fake_pool),
            patch.object(bills, "record_audit"),
            patch.object(utilities, "sync_utility_account_balance", sync_mock),
            patch("app.integrations.send_direct_email", email_mock),
        ):
            res = asyncio.run(
                bills.import_bills_csv(
                    request=MagicMock(),
                    file=fake_file,
                    send_emails=True,
                    user=user,
                )
            )

        self.assertEqual(res["created"], 1)
        self.assertEqual(res["updated"], 0)
        self.assertEqual(res["skipped"], 2)
        self.assertEqual(res["emailed"], 1)
        self.assertEqual(inserted_refs, ["UTIL-NEW-1"])
        sync_mock.assert_called_once()
        self.assertEqual(sync_mock.call_args.args[1], "ACCT-300")
        email_mock.assert_called_once()


class TestRound40StaffSpeakerCrossAgendaCheck(unittest.TestCase):
    """Finding 4: Staff speaker creation must verify agenda_item_id belongs to agenda_id."""

    def test_add_staff_speaker_static_check(self):
        src, tree = _parse_file("agendas/speakers_and_board.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "add_staff_speaker")) or ""
        self.assertIn("FROM agenda_items WHERE id = %s AND agenda_id = %s", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_add_staff_speaker_rejects_foreign_agenda_item_and_allows_owned_item(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app.agendas import speakers_and_board as sb

        class _ForeignItemConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "FROM agendas WHERE id = %s" in s:
                    res.fetchone.return_value = (1,)
                elif "FROM agenda_items WHERE id = %s AND agenda_id = %s" in s:
                    res.fetchone.return_value = None
                elif "INSERT INTO agenda_speakers" in s:
                    raise AssertionError("Must not insert speaker for foreign agenda_item_id")
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _ForeignItemConn()
        body = sb.StaffSpeakerIn(speaker_name="Jordan Lee", agenda_item_id=999)
        user = {"username": "clerk", "role": "admin_staff"}

        with patch.object(sb, "pool", fake_pool):
            with self.assertRaises(HTTPException) as ctx:
                sb.add_staff_speaker(agenda_id=1, body=body, user=user)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("does not belong", ctx.exception.detail.lower())

        class _OwnedItemConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "FROM agendas WHERE id = %s" in s:
                    res.fetchone.return_value = (1,)
                elif "FROM agenda_items WHERE id = %s AND agenda_id = %s" in s:
                    res.fetchone.return_value = (1,)
                elif "COALESCE(MAX(queue_order)" in s:
                    res.fetchone.return_value = (1,)
                elif "INSERT INTO agenda_speakers" in s:
                    res.fetchone.return_value = (55,)
                else:
                    res.fetchone.return_value = (
                        55, 1, 10, "Jordan Lee", "", "", "", "neutral", "", 1, "waiting", 180, None, "Budget", 2
                    )
                return res

        fake_pool.connection.return_value = _OwnedItemConn()
        ok_body = sb.StaffSpeakerIn(speaker_name="Jordan Lee", agenda_item_id=10)
        with (
            patch.object(sb, "pool", fake_pool),
            patch.object(sb, "record_audit"),
        ):
            out = sb.add_staff_speaker(agenda_id=1, body=ok_body, user=user)
        self.assertEqual(out["id"], 55)
        self.assertEqual(out["agenda_item_id"], 10)


if __name__ == "__main__":
    unittest.main()
