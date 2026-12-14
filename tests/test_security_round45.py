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

"""Regression tests for Round 45 security hardening."""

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


def _class_source(rel_path: str, class_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{class_name} not found in {rel_path}")


class TestRound45UtilityMailingRace(unittest.TestCase):
    def test_mail_utility_batch_atomic_claim_and_demo_guard_static(self):
        mail_src = _func_source("api/app/utilities.py", "mail_utility_batch")
        self.assertIn("require_not_demo_mode(", mail_src)
        self.assertIn("with conn.transaction():", mail_src)
        self.assertIn("NOT IN ('sending', 'mailed', 'in_transit', 'delivered')", mail_src)
        self.assertIn("RETURNING id", mail_src)
        # Claim must occur before external print-mail dispatch
        self.assertLess(mail_src.index("mail_status = 'sending'"), mail_src.index("_send_letter_to_print_mail_api"))

        resolve_src = _func_source("api/app/utilities.py", "_resolve_bill_mailing_address")
        for st in ("sending", "mailed", "in_transit", "delivered"):
            self.assertIn(st, resolve_src)
        self.assertIn("already_mailed", resolve_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_resolve_bill_mailing_address_skips_in_flight_or_mailed_status(self):
        from app import utilities

        conn = MagicMock()
        for st in ("sending", "mailed", "in_transit", "delivered"):
            addr, reason = utilities._resolve_bill_mailing_address(conn, {"mail_status": st})
            self.assertIsNone(addr)
            self.assertEqual(reason, "already_mailed")


class TestRound45UtilityLifecycleLocking(unittest.TestCase):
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
        self.assertIn("AND tax_certified_year IS NULL RETURNING id", cert_src)


class TestRound45ContractorHardening(unittest.TestCase):
    def test_contractor_models_validate_email_static(self):
        for cls_name in (
            "ContractorIn",
            "ContractorSelfRegisterIn",
            "ContractorSelfPatchIn",
            "ContractorPatch",
        ):
            src = _class_source("api/app/permits/models.py", cls_name)
            self.assertIn('field_validator("email")', src, f"{cls_name} missing email validator")
            self.assertIn("validate_optional_email", src, f"{cls_name} not using validate_optional_email")

    def test_contractor_self_service_locking_cap_and_storage_cleanup_static(self):
        find_src = _func_source("api/app/permits/imports_and_contractors.py", "_find_user_contractor_row")
        self.assertIn("for_update: bool = False", find_src)
        self.assertIn("FOR UPDATE", find_src)

        upd_src = _func_source("api/app/permits/imports_and_contractors.py", "update_my_contractor_profile")
        self.assertIn("_find_user_contractor_row(conn, user, for_update=True)", upd_src)

        coi_src = _func_source("api/app/permits/imports_and_contractors.py", "upload_my_contractor_coi")
        self.assertIn("max_docs=MAX_SELF_CONTRACTOR_DOCS", coi_src)
        self.assertIn("set_pending_status=True", coi_src)
        self.assertIn("reject_suspended=True", coi_src)
        self.assertNotIn("UPDATE contractor_licenses SET status = 'pending'", coi_src)

        store_src = _func_source("api/app/permits/imports_and_contractors.py", "_store_contractor_coi_doc")
        self.assertIn("SELECT status FROM contractor_licenses WHERE id = %s FOR UPDATE", store_src)
        self.assertIn("reject_suspended", store_src)
        self.assertIn("max_docs", store_src)
        self.assertIn("set_pending_status", store_src)
        self.assertIn("_remove_storage_objects([obj_key])", store_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_contractor_models_reject_invalid_email(self):
        from pydantic import ValidationError
        from app.permits.models import (
            ContractorIn,
            ContractorPatch,
            ContractorSelfPatchIn,
            ContractorSelfRegisterIn,
        )

        with self.assertRaises(ValidationError):
            ContractorIn(license_number="LIC-1", business_name="Acme", email="bad\r\n@example.com")
        with self.assertRaises(ValidationError):
            ContractorSelfRegisterIn(license_number="LIC-1", business_name="Acme", email="not-an-email")
        with self.assertRaises(ValidationError):
            ContractorSelfPatchIn(email="bad@")
        with self.assertRaises(ValidationError):
            ContractorPatch(email="bad@example..com")


class TestRound45PreventiveMaintenanceRace(unittest.TestCase):
    def test_generate_due_pm_work_orders_uses_for_update_skip_locked(self):
        pm_src = _func_source("api/app/complaints/assets.py", "generate_due_pm_work_orders")
        self.assertIn("FOR UPDATE OF a SKIP LOCKED", pm_src)


class TestRound45CalendarLockOrderAndEmailValidation(unittest.TestCase):
    def test_reservation_update_locks_facility_before_reservation(self):
        upd_src = _func_source("api/app/calendar_mod.py", "update_reservation")
        fac_lock = upd_src.index("FROM reservable_facilities WHERE id = %s FOR UPDATE")
        res_lock = upd_src.index("FROM facility_reservations WHERE id = %s FOR UPDATE")
        self.assertLess(fac_lock, res_lock, "Must lock parent reservable_facilities before child facility_reservations")

    def test_program_registration_update_and_delete_lock_program_before_registration(self):
        for fn in ("update_program_registration", "delete_program_registration"):
            src = _func_source("api/app/calendar_programs.py", fn)
            prog_lock = src.index("FROM recreation_programs WHERE id = %s FOR UPDATE")
            reg_lock = src.index("FROM program_registrations WHERE id = %s FOR UPDATE")
            self.assertLess(
                prog_lock,
                reg_lock,
                f"{fn} must lock parent recreation_programs before child program_registrations",
            )

    def test_public_program_register_uses_validate_optional_email_static(self):
        full_src = (REPO_ROOT / "api/app/calendar_programs.py").read_text(encoding="utf-8")
        self.assertNotIn("_EMAIL_RE", full_src)
        cls_src = _class_source("api/app/calendar_programs.py", "PublicProgramRegisterIn")
        self.assertIn('field_validator("contact_email")', cls_src)
        self.assertIn("validate_optional_email", cls_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_public_program_register_rejects_malformed_email(self):
        from pydantic import ValidationError
        from app.calendar_programs import PublicProgramRegisterIn

        with self.assertRaises(ValidationError):
            PublicProgramRegisterIn(participant_name="Alex", contact_email="bad\n@example.com")
        valid = PublicProgramRegisterIn(participant_name="Alex", contact_email="alex@example.com")
        self.assertEqual(valid.contact_email, "alex@example.com")


class TestRound45OrphanedStorageCleanup(unittest.TestCase):
    def test_records_and_gallery_uploads_clean_up_object_on_db_error_static(self):
        rec_src = _func_source("api/app/records.py", "upload_record_file")
        self.assertIn("put_object(", rec_src)
        self.assertIn("_remove_storage_objects([obj_key])", rec_src)
        self.assertLess(rec_src.index("put_object("), rec_src.index("_remove_storage_objects([obj_key])"))

        gal_src = _func_source("api/app/gallery.py", "upload_photo")
        self.assertIn("put_object(", gal_src)
        self.assertIn("remove_object(", gal_src)
        self.assertLess(gal_src.index("put_object("), gal_src.index("remove_object("))

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_upload_record_file_cleans_up_storage_when_db_insert_fails(self):
        import asyncio
        from app import records

        fake_storage = MagicMock()
        fake_conn = MagicMock()
        fake_conn.execute.side_effect = RuntimeError("db failure")

        @contextmanager
        def _fake_pool():
            yield fake_conn

        fake_file = MagicMock()
        fake_file.filename = "doc.pdf"

        async def _fake_read(n=-1):
            return b"%PDF-1.4\n%%EOF"

        fake_file.read = _fake_read

        with (
            patch.object(records, "require_not_demo_mode"),
            patch.object(records, "_get_record_or_404", return_value={"id": 1}),
            patch.object(records, "validate_document_upload", return_value="application/pdf"),
            patch.object(records, "_storage", return_value=fake_storage),
            patch.object(records, "_bucket", return_value="bucket"),
            patch.object(records, "_remove_storage_objects") as mock_rm,
            patch.object(records.pool, "connection", side_effect=_fake_pool),
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(records.upload_record_file(1, fake_file, title="", user={"username": "staff"}))
            self.assertEqual(mock_rm.call_count, 1)


if __name__ == "__main__":
    unittest.main()
