"""Regression tests for Round 67 permits security hardening fixes."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound67Tests(unittest.TestCase):
    def test_check_contractor_compliance_strips_pii_when_include_private_false(self):
        from app.permits.helpers import _check_contractor_compliance

        future = date.today() + timedelta(days=90)
        sample_row = (
            7, "LIC-100", "Acme Builders", "General", "Jane Doe", "jane@acme.test",
            "555-0100", "123 Main St", future, "Acme Ins", "POL-999", future,
            "$50,000", future, "active", "Internal staff note", None, None,
            "coi.pdf", "application/pdf", 1234, "coi/key.pdf",
        )

        class _FakeCursor:
            def __init__(self, row):
                self._row = row

            def fetchone(self):
                return self._row

        class _FakeConn:
            def execute(self, *_args, **_kwargs):
                return _FakeCursor(sample_row)

        res = _check_contractor_compliance(_FakeConn(), contractor_id=7, include_private=False)
        self.assertTrue(res["matched"])
        c = res["contractor"]
        self.assertEqual(c["business_name"], "Acme Builders")
        self.assertTrue(c["coi_on_file"])
        for private_key in (
            "contact_name", "email", "phone", "address",
            "insurance_carrier", "insurance_policy_no", "bond_amount",
            "notes", "documents",
        ):
            self.assertNotIn(private_key, c)

    def test_renewals_generate_validates_positive_fees_and_no_double_dollar(self):
        from app.permits.fees_and_renewals import RenewalsGenerateIn

        ok = RenewalsGenerateIn(
            default_license_fee="100.00",
            default_compliance_fee="$75.50",
            default_contractor_fee="1,250.00",
        )
        self.assertEqual(ok.default_license_fee, "$100.00")
        self.assertEqual(ok.default_compliance_fee, "$75.50")
        self.assertEqual(ok.default_contractor_fee, "$1250.00")

        for bad in ("0", "-10.00", "free", ""):
            with self.assertRaises(ValueError):
                RenewalsGenerateIn(default_license_fee=bad)

        src = (ROOT / "api" / "app" / "permits" / "fees_and_renewals.py").read_text(encoding="utf-8")
        self.assertNotIn("Renewal Fee: ${amt}", src)

    def test_permit_and_compliance_models_validate_emails(self):
        from app.permits.models import (
            ComplianceProgramIn,
            ComplianceProgramPatch,
            PermitCreateIn,
            PermitDraftPatchIn,
            PermitPatchIn,
        )

        with self.assertRaises(ValueError):
            PermitCreateIn(permit_type_id=1, permit_use_id=1, applicant_email="not-an-email")
        with self.assertRaises(ValueError):
            PermitDraftPatchIn(applicant_email="bad\x00@example.com")
        with self.assertRaises(ValueError):
            PermitPatchIn(applicant_email="bad@@example.com")
        with self.assertRaises(ValueError):
            ComplianceProgramIn(property_address="100 Main St", local_agent_email="invalid")
        with self.assertRaises(ValueError):
            ComplianceProgramPatch(local_agent_email="invalid")

    def test_workflow_step_queries_exclude_non_staff_roles(self):
        src = (ROOT / "api" / "app" / "permits" / "workflow_and_inspections.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(src.count("AND role NOT IN ('applicant', 'read_only')"), 5)
