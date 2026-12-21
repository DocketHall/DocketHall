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

"""Regression tests and structural CI guards for Round 22 security review fixes."""

from __future__ import annotations

import hashlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
API_APP = API_ROOT / "app"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

try:
    import fastapi  # noqa: F401
    from pydantic import ValidationError  # noqa: F401
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False

try:
    import psycopg  # noqa: F401
    import reportlab  # noqa: F401
    HAS_API_DEPS = HAS_FASTAPI
except ImportError:
    HAS_API_DEPS = False


class SecurityAuditRound22StaticTests(unittest.TestCase):
    def test_platform_signing_key_never_uses_static_empty_constant(self):
        auth_src = (API_APP / "auth.py").read_text(encoding="utf-8")
        self.assertIn("_PROCESS_FALLBACK_SIGNING_SECRET = secrets.token_hex(32)", auth_src)
        self.assertIn("if not secret:", auth_src)

    def test_complaints_use_per_complaint_upload_token_hash(self):
        schema_src = (API_APP / "complaints" / "schema.py").read_text(encoding="utf-8")
        self.assertIn("upload_token_hash", schema_src)
        self.assertIn("ALTER TABLE complaints ADD COLUMN IF NOT EXISTS upload_token_hash", schema_src)

        helpers_src = (API_APP / "complaints" / "helpers.py").read_text(encoding="utf-8")
        self.assertNotIn("_platform_signing_key", helpers_src)
        self.assertNotIn("_complaint_upload_token", helpers_src)
        self.assertIn("secrets.token_urlsafe(32)", helpers_src)
        self.assertIn("_hash_upload_token", helpers_src)

        enf_src = (API_APP / "complaints" / "enforcement.py").read_text(encoding="utf-8")
        self.assertIn("upload_token_hash", enf_src)
        self.assertIn("_hash_upload_token", enf_src)
        self.assertNotIn("_complaint_upload_token", enf_src)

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

    def test_pdf_remediate_form_fields_bounded(self):
        pdf_src = (API_APP / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(pdf_src.count('title: str = Form("", max_length=240)'), 2)
        self.assertIn('language: str = Form("", max_length=24)', pdf_src)


@unittest.skipUnless(HAS_API_DEPS, "API dependencies (fastapi/psycopg/reportlab) not installed in host Python")
class SecurityAuditRound22RuntimeTests(unittest.TestCase):
    def test_platform_signing_key_not_empty_constant_when_env_unset(self):
        from app import auth as auth_mod

        known_empty_hash = hashlib.sha256(b"dockethall-platform-support::").digest()
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in (
                "SESSION_SECRET",
                "SESSION_SECRET_FILE",
                "PLATFORM_ADMIN_TOKEN",
                "PLATFORM_ADMIN_TOKEN_FILE",
                "PLATFORM_SUPPORT_PASSWORD",
                "PLATFORM_SUPPORT_PASSWORD_FILE",
                "MANAGED_HOSTING",
            )
        }
        with mock.patch.dict(os.environ, clean_env, clear=True):
            key = auth_mod._platform_signing_key()
            self.assertNotEqual(key, known_empty_hash)
            self.assertEqual(len(key), 32)

    def test_bill_and_stripe_and_tenant_models_bounds_and_email_validation(self):
        from pydantic import ValidationError
        from app.payments.bills import BillIn, BillPatchIn, LateFeeIn, RecordPaymentIn, RefundIn
        from app.payments.stripe_routes import CheckoutIn, StripeConfigIn, VerifySessionIn
        from app.tenancy import TenantCreateIn, TenantUpdateIn

        # Valid optional emails
        self.assertEqual(BillIn(payer_email="resident@example.org").payer_email, "resident@example.org")
        self.assertEqual(BillIn(payer_email="").payer_email, "")
        self.assertIsNone(BillPatchIn().payer_email)

        # Invalid emails rejected
        for bad in ("not-an-email", "a@b.com, c@d.com", "a@b.com\r\nBcc: x@y.com"):
            with self.assertRaises(ValidationError):
                BillIn(payer_email=bad)
            with self.assertRaises(ValidationError):
                BillPatchIn(payer_email=bad)

        # LateFeeIn bounds
        self.assertEqual(LateFeeIn(bill_type="citation", percent_fee=50.0).percent_fee, 50.0)
        with self.assertRaises(ValidationError):
            LateFeeIn(bill_type="citation", percent_fee=50.1)
        with self.assertRaises(ValidationError):
            LateFeeIn(bill_type="citation", percent_fee=-1.0)
        with self.assertRaises(ValidationError):
            LateFeeIn(bill_type="citation", flat_fee="1" * 33)

        # BillIn / BillPatchIn / RecordPaymentIn / RefundIn bounds
        with self.assertRaises(ValidationError):
            BillIn(notes="x" * 2001)
        with self.assertRaises(ValidationError):
            BillIn(line_items=[{"label": "x"}] * 101)
        with self.assertRaises(ValidationError):
            BillPatchIn(dispute_notes="x" * 2001)
        with self.assertRaises(ValidationError):
            RecordPaymentIn(payment_amount="1" * 33)
        with self.assertRaises(ValidationError):
            RefundIn(refund_amount="10.00", reason="r" * 501)

        # Stripe models bounds
        with self.assertRaises(ValidationError):
            StripeConfigIn(external_payment_url="https://example.com/" + "a" * 500)
        with self.assertRaises(ValidationError):
            CheckoutIn(item_type="bill", item_id=1, reference_number="R" * 65)
        with self.assertRaises(ValidationError):
            VerifySessionIn(session_id="s" * 257)

        # Tenancy models bounds
        with self.assertRaises(ValidationError):
            TenantCreateIn(slug="okslug", display_name="d" * 161)
        with self.assertRaises(ValidationError):
            TenantUpdateIn(custom_domain="a" * 254)


if __name__ == "__main__":
    unittest.main()
