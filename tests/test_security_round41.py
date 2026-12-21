# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 41 security regression tests (static/AST + behavioral unit tests)."""

from __future__ import annotations

import ast
import asyncio
import io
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


class TestRound41PermitStripeBalance(unittest.TestCase):
    """Finding 1: Permit Stripe checkout and settlement must use remaining ledger balance."""

    def test_stripe_routes_static_balance_helper(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        load_src = ast.get_source_segment(src, _find_func(tree, "_load_payable_item")) or ""
        mark_src = ast.get_source_segment(src, _find_func(tree, "_mark_item_paid")) or ""
        chk_src = ast.get_source_segment(src, _find_func(tree, "create_checkout_session")) or ""
        self.assertIn("_compute_permit_balance_cents(", load_src)
        self.assertIn("_compute_permit_balance_cents(", mark_src)
        self.assertIn("INSERT INTO permit_fee_entries", mark_src)
        self.assertIn("_compute_permit_balance_cents(", chk_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_compute_balance_checkout_and_settlement_with_partial_payment_and_waiver(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.payments import stripe_routes as sr

        # Fee $200.00, partial payment $50.00, partial waiver $25.00 => remaining $125.00 (12500 cents)
        ledger_rows = [
            ("fee", 20000, "unpaid"),
            ("payment", 5000, "paid"),
            ("waiver", 2500, "waived"),
        ]

        class _LedgerConn(_FakeConnBase):
            def __init__(self, entries):
                self.entries = entries
                self.inserted_payments: list[tuple] = []

            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "SELECT entry_type, amount_cents, status FROM permit_fee_entries" in s:
                    res.fetchall.return_value = self.entries
                elif "SELECT permit_number, payment_status, fee_amount FROM permits" in s:
                    res.fetchone.return_value = ("PRM-2026-0001", "unpaid", "$200.00")
                elif "SELECT id, permit_number, permit_type_name" in s:
                    res.fetchone.return_value = (1, "PRM-2026-0001", "Building", "Deck", "$200.00", "unpaid", 7, "approved")
                elif "SELECT fee_amount FROM permits" in s and "FOR UPDATE" in s:
                    res.fetchone.return_value = ("$200.00",)
                elif "SELECT 1 FROM permit_fee_entries" in s:
                    res.fetchone.return_value = (1,) if any(e[0] == "fee" for e in self.entries) else None
                elif "UPDATE permits SET payment_status = 'paid'" in s:
                    res.fetchone.return_value = ("PRM-2026-0001",)
                elif "INSERT INTO permit_fee_entries" in s:
                    self.inserted_payments.append(params)
                return res

        conn = _LedgerConn(ledger_rows)
        self.assertEqual(sr._compute_permit_balance_cents(conn, 1, "$200.00"), 12500)

        # Fallback to fee_amount when no fee entries exist
        empty_conn = _LedgerConn([])
        self.assertEqual(sr._compute_permit_balance_cents(empty_conn, 1, "$150.00"), 15000)

        # _load_payable_item returns remaining 12500 cents
        _, _, _, _, expected_cents = sr._load_payable_item(conn, "permit", 1)
        self.assertEqual(expected_cents, 12500)

        # create_checkout_session sends unit_amount = "12500"
        fake_pool = MagicMock()
        fake_pool.connection.return_value = conn
        stripe_mock = MagicMock(return_value={"url": "/mock-checkout", "id": "cs_test_123"})
        user = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}

        with (
            patch.object(sr, "require_not_demo_mode"),
            patch.object(sr, "current_user", return_value=user),
            patch.object(sr, "_get_active_stripe_secrets", return_value=("sk_test_123", "whsec_1", "usd")),
            patch.object(sr, "get_app_base_url", return_value="http://localhost:8000"),
            patch.object(sr, "is_module_enabled", return_value=True),
            patch.object(sr, "pool", fake_pool),
            patch.object(sr, "_stripe_request", stripe_mock),
        ):
            out = sr.create_checkout_session(sr.CheckoutIn(item_type="permit", item_id=1), MagicMock())
        self.assertEqual(out["session_id"], "cs_test_123")
        form_data = stripe_mock.call_args.kwargs["form_data"]
        self.assertEqual(form_data["line_items[0][price_data][unit_amount]"], "12500")

        # _mark_item_paid records the 12500-cent Stripe payment entry in permit_fee_entries
        with patch("app.permits.helpers._maybe_auto_issue_permit"):
            changed = sr._mark_item_paid(conn, "permit", 1, "cs_test_123")
        self.assertTrue(changed)
        self.assertEqual(len(conn.inserted_payments), 1)
        self.assertEqual(conn.inserted_payments[0], (1, 12500, "cs_test_123"))


class TestRound41PermitUploadsAndAsBuilt(unittest.TestCase):
    """Finding 2: Block applicant uploads on terminal permits and preserve approved as-built status."""

    def test_upload_permit_document_static_guards(self):
        src, tree = _parse_file("permits/documents.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "upload_permit_document")) or ""
        self.assertIn("require_not_demo_mode(", fn_src)
        self.assertIn('"denied", "withdrawn", "expired", "closed"', fn_src)
        self.assertIn('"pending_submission", "revision_requested"', fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_applicant_blocked_on_terminal_permits_and_approved_as_built_not_reset(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app.permits import documents as pdocs

        applicant = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}
        base_permit = {
            "id": 10,
            "permit_number": "PRM-2026-0010",
            "applicant_user_id": 7,
            "property_address": "100 Main St",
            "parcel_id": "P-1",
            "owner_name": "Alice",
            "status": "denied",
            "requires_as_built": True,
            "as_built_status": "approved",
            "as_built_approver_role": "city_engineer",
        }

        class _NoOpConn(_FakeConnBase):
            def __init__(self):
                self.queries: list[str] = []

            def execute(self, q, params=()):
                self.queries.append(str(q))
                res = MagicMock()
                res.fetchone.return_value = None
                res.fetchall.return_value = []
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _NoOpConn()

        for terminal_status in ("denied", "withdrawn", "expired", "closed"):
            p = dict(base_permit, status=terminal_status)
            fake_file = MagicMock()
            fake_file.filename = "plan.pdf"
            fake_file.read = AsyncMock(return_value=b"%PDF-1.4 test")
            with (
                patch.object(pdocs, "require_not_demo_mode"),
                patch.object(pdocs, "pool", fake_pool),
                patch.object(pdocs, "_get_permit_or_404", return_value=p),
            ):
                with self.assertRaises(HTTPException) as ctx:
                    asyncio.run(
                        pdocs.upload_permit_document(
                            permit_id=10,
                            request=MagicMock(),
                            file=fake_file,
                            doc_category="Plans",
                            title="Plan",
                            inspection_id=None,
                            revision_round=1,
                            user=applicant,
                        )
                    )
                self.assertEqual(ctx.exception.status_code, 400, f"Status {terminal_status!r} must be rejected")

        # Uploading an As-Built doc on an issued permit with as_built_status='approved' must NOT reset status
        approved_permit = dict(base_permit, status="issued", as_built_status="approved")
        conn_approved = _NoOpConn()
        fake_pool.connection.return_value = conn_approved
        fake_file = MagicMock()
        fake_file.filename = "asbuilt.pdf"
        fake_file.read = AsyncMock(return_value=b"%PDF-1.4 asbuilt")
        email_mock = MagicMock()

        with (
            patch.object(pdocs, "require_not_demo_mode"),
            patch.object(pdocs, "pool", fake_pool),
            patch.object(pdocs, "_get_permit_or_404", return_value=approved_permit),
            patch.object(pdocs, "validate_document_upload", return_value="application/pdf"),
            patch.object(pdocs, "_storage", return_value=MagicMock()),
            patch.object(pdocs, "_bucket", return_value="b"),
            patch.object(pdocs, "_find_or_create_parcel_for_permit", return_value=None),
            patch.object(pdocs, "_notify_permit_staff"),
            patch.object(pdocs, "send_direct_email", email_mock),
        ):
            asyncio.run(
                pdocs.upload_permit_document(
                    permit_id=10,
                    request=MagicMock(),
                    file=fake_file,
                    doc_category="As-Built",
                    title="As-Built",
                    inspection_id=None,
                    revision_round=1,
                    user=applicant,
                )
            )
        self.assertFalse(any("as_built_status = 'under_review'" in q for q in conn_approved.queries))
        email_mock.assert_not_called()

        # Uploading an As-Built doc when as_built_status='pending_submission' DOES transition to under_review
        pending_permit = dict(base_permit, status="issued", as_built_status="pending_submission")
        conn_pending = _NoOpConn()
        fake_pool.connection.return_value = conn_pending
        fake_file2 = MagicMock()
        fake_file2.filename = "asbuilt2.pdf"
        fake_file2.read = AsyncMock(return_value=b"%PDF-1.4 asbuilt2")
        with (
            patch.object(pdocs, "require_not_demo_mode"),
            patch.object(pdocs, "pool", fake_pool),
            patch.object(pdocs, "_get_permit_or_404", return_value=pending_permit),
            patch.object(pdocs, "validate_document_upload", return_value="application/pdf"),
            patch.object(pdocs, "_storage", return_value=MagicMock()),
            patch.object(pdocs, "_bucket", return_value="b"),
            patch.object(pdocs, "_find_or_create_parcel_for_permit", return_value=None),
            patch.object(pdocs, "_notify_permit_staff"),
            patch.object(pdocs, "send_direct_email"),
        ):
            asyncio.run(
                pdocs.upload_permit_document(
                    permit_id=10,
                    request=MagicMock(),
                    file=fake_file2,
                    doc_category="As-Built",
                    title="As-Built",
                    inspection_id=None,
                    revision_round=1,
                    user=applicant,
                )
            )
        self.assertTrue(any("as_built_status = 'under_review'" in q for q in conn_pending.queries))


class TestRound41ConcurrentUniqueTempNumbers(unittest.TestCase):
    """Finding 3: No constant '' or 'TEMP' placeholders on UNIQUE number columns."""

    def test_no_constant_temp_placeholders_in_programs_and_ai_permits(self):
        prog_src, prog_tree = _parse_file("calendar_programs.py")
        reg_src = ast.get_source_segment(prog_src, _find_func(prog_tree, "register_for_program")) or ""
        self.assertNotIn("VALUES ('',", reg_src)
        self.assertIn("secrets.token_hex(6)", reg_src)

        ai_src, _ = _parse_file("ai_assistant/exec_ops_permits.py")
        self.assertNotIn("VALUES ('TEMP'", ai_src)
        self.assertIn('temp_pnum = f"PRM-{year}-{secrets.token_hex(6).upper()}"', ai_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_ai_create_permit_inserts_unique_temp_number(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool

        inserted_temp_nums: list[str] = []

        class _PermitConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "FROM permit_types" in s:
                    res.fetchone.return_value = (1, "Building", "construction")
                elif "FROM permit_uses" in s:
                    res.fetchone.return_value = (2, "Deck", "$50.00")
                elif "INSERT INTO permits" in s:
                    inserted_temp_nums.append(params[0])
                    res.fetchone.return_value = (len(inserted_temp_nums),)
                return res

        conn = _PermitConn()
        user = {"id": 1, "username": "admin"}
        args = {"permit_type_name": "Building", "property_address": "10 Oak St"}
        res1, _ = execute_ops_permits_tool(conn, "create_permit", args, user, "admin")
        res2, _ = execute_ops_permits_tool(conn, "create_permit", args, user, "admin")
        self.assertTrue(res1["ok"] and res2["ok"])
        self.assertEqual(len(inserted_temp_nums), 2)
        self.assertNotEqual(inserted_temp_nums[0], inserted_temp_nums[1])
        self.assertNotIn("TEMP", inserted_temp_nums)


class TestRound41FinalizedAgendaImmutability(unittest.TestCase):
    """Finding 4: Finalized agenda immutability on all item mutations + warn_on_leave category check."""

    def test_agenda_item_mutation_routes_and_helpers_static(self):
        items_src, items_tree = _parse_file("agendas/items.py")
        for fn_name in ("reorder_items", "delete_item", "move_item", "move_item_to_backlog", "move_section"):
            fn_src = ast.get_source_segment(items_src, _find_func(items_tree, fn_name)) or ""
            self.assertIn("_require_agenda_not_finalized(conn, agenda_id)", fn_src, f"{fn_name} missing source finalized guard")

        helpers_src, helpers_tree = _parse_file("agendas/helpers.py")
        req_src = ast.get_source_segment(helpers_src, _find_func(helpers_tree, "_require_agenda_not_finalized")) or ""
        self.assertIn("_final_category_names(conn)", req_src)
        cat_src = ast.get_source_segment(helpers_src, _find_func(helpers_tree, "_final_category_names")) or ""
        self.assertIn('c.get("warn_on_leave")', cat_src)

        ai_ag_src, _ = _parse_file("ai_assistant/exec_agendas_cms.py")
        self.assertEqual(ai_ag_src.count('c.get("warn_on_leave") or c.get("is_final")'), 2)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_warn_on_leave_custom_category_blocks_mutations_and_ai_tools(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app.agendas import helpers as ag_helpers
        from app.agendas import items as ag_items
        from app.ai_assistant.exec_agendas_cms import execute_agendas_cms_tool

        custom_cats = [
            {"name": "Drafts", "warn_on_leave": False},
            {"name": "Adopted Packet", "warn_on_leave": True},
        ]

        class _FinalizedAgendaConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "SELECT status, finalized_at FROM agendas" in s:
                    # Agenda 1 is in custom finalized category 'Adopted Packet'; Agenda 2 is Drafts
                    res.fetchone.return_value = ("Adopted Packet", None) if params[0] == 1 else ("Drafts", None)
                elif "SELECT id, title, status, finalized_at FROM agendas" in s:
                    res.fetchone.return_value = (1, "Council Meeting", "Adopted Packet", None)
                elif "SELECT categories FROM agenda_preferences" in s:
                    res.fetchone.return_value = (custom_cats,)
                elif "SELECT title FROM agenda_items" in s:
                    res.fetchone.return_value = ("Budget Item",)
                elif "SELECT title FROM agendas" in s:
                    res.fetchone.return_value = ("Next Meeting",)
                elif "SELECT body FROM agendas" in s:
                    res.fetchone.return_value = ("City Council",)
                return res

        conn = _FinalizedAgendaConn()
        # _require_agenda_not_finalized rejects custom warn_on_leave category
        with self.assertRaises(HTTPException) as ctx:
            ag_helpers._require_agenda_not_finalized(conn, 1)
        self.assertEqual(ctx.exception.status_code, 400)

        fake_pool = MagicMock()
        fake_pool.connection.return_value = conn
        staff = {"id": 1, "username": "clerk", "role": "admin_staff"}

        with patch.object(ag_items, "pool", fake_pool), patch.object(ag_items, "require_not_demo_mode"):
            with self.assertRaises(HTTPException) as c1:
                ag_items.reorder_items(1, ag_items.ReorderItemsIn(item_ids=[10, 11]), staff)
            self.assertEqual(c1.exception.status_code, 400)

            with self.assertRaises(HTTPException) as c2:
                ag_items.delete_item(1, 10, staff)
            self.assertEqual(c2.exception.status_code, 400)

            with self.assertRaises(HTTPException) as c3:
                ag_items.move_item(1, 10, ag_items.MoveItemIn(target_agenda_id=2, copy=False), staff)
            self.assertEqual(c3.exception.status_code, 400)

            with self.assertRaises(HTTPException) as c4:
                ag_items.move_item_to_backlog(1, 10, None, staff)
            self.assertEqual(c4.exception.status_code, 400)

            with self.assertRaises(HTTPException) as c5:
                ag_items.move_section(1, ag_items.MoveSectionIn(section="Consent", target_agenda_id=2, copy=False), staff)
            self.assertEqual(c5.exception.status_code, 400)

        # AI add_agenda_item and update_agenda_item also block custom warn_on_leave category
        r_add, _ = execute_agendas_cms_tool(conn, "add_agenda_item", {"agenda_id": 1, "title": "Late Item"}, staff, "clerk")
        self.assertFalse(r_add["ok"])
        self.assertIn("finalized", r_add["error"].lower())

        r_upd, _ = execute_agendas_cms_tool(conn, "update_agenda_item", {"agenda_id": 1, "item_id": 10, "title": "Edited"}, staff, "clerk")
        self.assertFalse(r_upd["ok"])
        self.assertIn("finalized", r_upd["error"].lower())


class TestRound41DemoModeGuards(unittest.TestCase):
    """Finding 5: Demo-mode guards on uploads, contractor self-registration, and background jobs."""

    def test_demo_mode_guards_static(self):
        checks = [
            ("notices.py", "upload_notice_attachment", "require_not_demo_mode("),
            ("notices.py", "run_scheduled_publishing", "is_demo_mode()"),
            ("agendas/routes.py", "run_scheduled_publishing", "is_demo_mode()"),
            ("permits/compliance.py", "run_daily_compliance_digest", "is_demo_mode()"),
            ("permits/documents.py", "upload_permit_document", "require_not_demo_mode("),
            ("permits/documents.py", "upload_historical_survey", "require_not_demo_mode("),
            ("permits/imports_and_contractors.py", "self_register_contractor", "require_not_demo_mode("),
            ("permits/imports_and_contractors.py", "upload_contractor_coi", "require_not_demo_mode("),
            ("permits/imports_and_contractors.py", "upload_contractor_document", "require_not_demo_mode("),
        ]
        for rel_path, fn_name, needle in checks:
            src, tree = _parse_file(rel_path)
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn(needle, fn_src, f"{rel_path}:{fn_name} missing {needle}")

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_demo_mode_blocks_uploads_registration_and_scheduled_jobs(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app import notices
        from app.agendas import routes as agenda_routes
        from app.permits import compliance, documents as pdocs, imports_and_contractors as ic

        user = {"id": 1, "username": "demo", "role": "admin", "permissions": ["*"]}
        fake_file = MagicMock()

        with patch("app.auth.is_demo_mode", return_value=True):
            # Upload & self-registration endpoints raise 403
            with self.assertRaises(HTTPException) as c1:
                asyncio.run(notices.upload_notice_attachment(1, fake_file, user))
            self.assertEqual(c1.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c2:
                asyncio.run(pdocs.upload_permit_document(1, MagicMock(), fake_file, "Other", "", None, 1, user))
            self.assertEqual(c2.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c3:
                asyncio.run(pdocs.upload_historical_survey(1, fake_file, "boundary", "", "", "", user))
            self.assertEqual(c3.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c4:
                ic.self_register_contractor(
                    ic.ContractorSelfRegisterIn(license_number="LIC-1", business_name="Acme"),
                    MagicMock(),
                    user,
                )
            self.assertEqual(c4.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c5:
                asyncio.run(ic.upload_contractor_coi(1, fake_file, True, user))
            self.assertEqual(c5.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c6:
                asyncio.run(ic.upload_contractor_document(1, fake_file, "Bond", True, user))
            self.assertEqual(c6.exception.status_code, 403)

        # Scheduled background jobs no-op without touching DB when is_demo_mode() is True
        boom_pool = MagicMock()
        boom_pool.connection.side_effect = AssertionError("DB must not be queried in demo mode")
        with (
            patch.object(notices, "is_demo_mode", return_value=True),
            patch.object(notices, "pool", boom_pool),
            patch.object(agenda_routes, "is_demo_mode", return_value=True),
            patch.object(agenda_routes, "pool", boom_pool),
            patch.object(compliance, "is_demo_mode", return_value=True),
            patch.object(compliance, "pool", boom_pool),
        ):
            self.assertEqual(notices.run_scheduled_publishing(), 0)
            self.assertEqual(agenda_routes.run_scheduled_publishing(), 0)
            self.assertEqual(compliance.run_daily_compliance_digest(), {"sent": False, "items": 0})


class TestRound41ValidationLockingAndImportFix(unittest.TestCase):
    """Finding 6: Reservation locking, enforcement_stage validation, email validation, and PDF compliance import."""

    def test_validation_locking_and_import_fix_static(self):
        admin_src, _ = _parse_file("ai_tools_ext/exec_admin.py")
        self.assertIn("FROM facility_reservations WHERE id = %s FOR UPDATE", admin_src)
        self.assertIn("FROM reservable_facilities WHERE id = %s FOR UPDATE", admin_src)

        civic_src, _ = _parse_file("ai_tools_ext/exec_civic.py")
        self.assertIn("VALID_ENFORCEMENT_STAGES", civic_src)
        self.assertIn("validate_optional_email", civic_src)

        ops_src, _ = _parse_file("ai_assistant/exec_ops_permits.py")
        self.assertIn("validate_optional_email", ops_src)

        ic_src, ic_tree = _parse_file("permits/imports_and_contractors.py")
        for fn_name in ("import_contractors_csv", "import_historical_permits_csv"):
            fn_src = ast.get_source_segment(ic_src, _find_func(ic_tree, fn_name)) or ""
            self.assertIn("validate_optional_email(", fn_src, f"{fn_name} missing email validation")

        pac_src, pac_tree = _parse_file("agendas/packets_and_comments.py")
        comp_src = ast.get_source_segment(pac_src, _find_func(pac_tree, "check_agenda_document_pdf_compliance")) or ""
        self.assertIn("from .item_documents import view_document_as_pdf", comp_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_ai_reservation_locking_and_complaint_and_email_validation(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool
        from app.ai_tools_ext.exec_admin import execute_admin_ext_tool
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool
        from app.permits import imports_and_contractors as ic

        user = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}

        # 1. decide_facility_reservation locks reservation and facility rows before conflict check
        executed_sql: list[str] = []

        class _ResConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                executed_sql.append(s)
                res = MagicMock()
                if "FROM facility_reservations" in s:
                    res.fetchone.return_value = (5, "Pavilion", "2026-07-04", "full_day", "", "")
                elif "FROM reservable_facilities" in s:
                    res.fetchone.return_value = (5,)
                elif "UPDATE facility_reservations" in s:
                    res.fetchone.return_value = (9, "RES-2026-0009", "approved")
                return res

        with patch("app.calendar_mod._find_reservation_conflict", return_value=None):
            out, _ = execute_admin_ext_tool(_ResConn(), "decide_facility_reservation", {"reservation_id": 9, "status": "approved"}, user, "admin")
        self.assertTrue(out["ok"])
        self.assertTrue(any("FROM facility_reservations WHERE id = %s FOR UPDATE" in q for q in executed_sql))
        self.assertTrue(any("FROM reservable_facilities WHERE id = %s FOR UPDATE" in q for q in executed_sql))

        # 2. update_complaint rejects invalid enforcement_stage
        noop_conn = MagicMock()
        bad_stage, _ = execute_civic_ext_tool(
            noop_conn,
            "update_complaint",
            {"complaint_number": "CMP-2026-0001", "enforcement_stage": "bogus_stage"},
            user,
            "admin",
        )
        self.assertFalse(bad_stage["ok"])
        self.assertIn("enforcement_stage", bad_stage["error"])
        noop_conn.execute.assert_not_called()

        # 3. AI add_contractor_license & update_contractor_license reject invalid emails
        bad_add, _ = execute_ops_permits_tool(
            noop_conn,
            "add_contractor_license",
            {"business_name": "Acme", "license_number": "L-1", "email": "not-an-email"},
            user,
            "admin",
        )
        self.assertFalse(bad_add["ok"])
        self.assertIn("email", bad_add["error"].lower())

        bad_upd, _ = execute_civic_ext_tool(
            noop_conn,
            "update_contractor_license",
            {"contractor_id": 1, "email": "bad\r\nBcc:evil@example.com"},
            user,
            "admin",
        )
        self.assertFalse(bad_upd["ok"])
        self.assertIn("email", bad_upd["error"].lower())

        # 4. CSV imports skip rows with invalid emails and record errors
        contractor_csv = (
            "license_number,business_name,email\n"
            "LIC-BAD,Bad Co,not-an-email\n"
            "LIC-OK,Good Co,ok@example.com\n"
        ).encode("utf-8")
        permit_csv = (
            "permit_number,applicant_name,applicant_email,property_address\n"
            "PRM-BAD-1,Jane,not-an-email,10 Main St\n"
            "PRM-OK-1,John,john@example.com,20 Main St\n"
        ).encode("utf-8")

        class _CsvImportConn(_FakeConnBase):
            def execute(self, q, params=()):
                res = MagicMock()
                res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _CsvImportConn()
        c_file = MagicMock()
        c_file.file = io.BytesIO(contractor_csv)
        p_file = MagicMock()
        p_file.file = io.BytesIO(permit_csv)

        with (
            patch.object(ic, "require_not_demo_mode"),
            patch.object(ic, "pool", fake_pool),
            patch.object(ic, "record_audit"),
        ):
            c_res = ic.import_contractors_csv(c_file, user)
            p_res = ic.import_historical_permits_csv(p_file, user)

        self.assertEqual(c_res["imported"], 1)
        self.assertEqual(c_res["skipped"], 1)
        self.assertTrue(any("email" in e.lower() for e in c_res["errors"]))

        self.assertEqual(p_res["imported"], 1)
        self.assertEqual(p_res["skipped"], 1)
        self.assertTrue(any("email" in e.lower() for e in p_res["errors"]))

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_check_agenda_document_pdf_compliance_imports_view_document_as_pdf(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.agendas import item_documents, packets_and_comments as pac

        fake_resp = MagicMock(body=b"%PDF-1.4 fake")
        with (
            patch.object(item_documents, "view_document_as_pdf", return_value=fake_resp) as view_mock,
            patch.object(pac, "check_pdf_compliance", return_value={"compliant": True}) as chk_mock,
        ):
            res = pac.check_agenda_document_pdf_compliance(1, 2, {"username": "clerk"})
        self.assertEqual(res, {"compliant": True})
        view_mock.assert_called_once_with(1, 2, {"username": "clerk"})
        chk_mock.assert_called_once_with(b"%PDF-1.4 fake", "document_2.pdf")


if __name__ == "__main__":
    unittest.main()
