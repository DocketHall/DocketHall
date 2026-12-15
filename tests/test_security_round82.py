"""Regression tests for Round 82 security hardening fixes."""
import sys
import unittest
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound82Tests(unittest.TestCase):
    def test_validate_bill_amount_rejects_negative_and_composite_and_canonicalizes(self):
        from app.payments.bills import _validate_bill_amount

        self.assertEqual(_validate_bill_amount("$45.5", field_name="amount_due"), "$45.50")
        self.assertEqual(_validate_bill_amount("1,234.50", field_name="amount_due"), "$1234.50")
        self.assertEqual(_validate_bill_amount("0.00", field_name="flat_fee", allow_zero=True), "$0.00")

        for bad in ("-50.00", "$50.00 (2 units)", "abc", "$10 + $20"):
            with self.assertRaises(HTTPException) as ctx:
                _validate_bill_amount(bad, field_name="amount_due", allow_zero=True)
            self.assertEqual(ctx.exception.status_code, 400)

    def test_bill_line_items_typed_and_rejects_extra_or_bad_amounts(self):
        from app.payments.bills import BillIn, BillPatchIn

        ok = BillIn(line_items=[{"label": "Water", "amount": "$25.00"}])
        self.assertEqual(ok.line_items[0].amount, "$25.00")

        with self.assertRaises(ValidationError):
            BillIn(line_items=[{"label": "Water", "amount": "10.00", "nested": {"deep": 1}}])

        with self.assertRaises(ValidationError):
            BillPatchIn(line_items=[{"label": "Water", "amount": "-10.00"}])

    def test_import_bills_csv_atomic_transaction_and_csv_headers(self):
        bills_src = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        self.assertIn("with pool.connection() as conn, conn.transaction():", bills_src.split("def import_bills_csv", 1)[1])
        self.assertIn('"X-Content-Type-Options": "nosniff"', bills_src)
        self.assertIn('"Cache-Control": "private, no-store"', bills_src)

        rec_src = (ROOT / "api" / "app" / "payments" / "pdf_and_reconciliation.py").read_text(encoding="utf-8")
        csv_part = rec_src.split("def export_gl_reconciliation_csv", 1)[1]
        self.assertIn('"X-Content-Type-Options": "nosniff"', csv_part)
        self.assertIn('"Cache-Control": "private, no-store"', csv_part)
