"""Regression tests for Round 83 security hardening fixes."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound83Tests(unittest.TestCase):
    def test_parse_money_cents_handles_dirty_trailing_text_and_strict_amounts(self):
        from app.utilities import _parse_money_cents

        self.assertEqual(_parse_money_cents("$50.00"), 5000)
        self.assertEqual(_parse_money_cents("1,234.56"), 123456)
        self.assertEqual(_parse_money_cents("50.00 - water"), 5000)
        self.assertEqual(_parse_money_cents("-50.00"), 0)
        self.assertEqual(_parse_money_cents(""), 0)

    def test_utilities_round83_static_guards(self):
        src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn("utility_accounts_account_number_upper_idx", src)
        self.assertIn("ON CONFLICT (UPPER(account_number)) DO UPDATE SET", src)
        self.assertIn("if not enabled:\n            raise HTTPException(status_code=403, detail=\"Print & Mail integration is disabled\")", src)
        self.assertIn("LIMIT %s OFFSET %s", src)
        self.assertIn('"remaining_count": remaining_count', src)

        # Both CSV exports include nosniff and private, no-store
        tmpl_part = src.split("def download_utility_csv_template", 1)[1].split("def _num_field", 1)[0]
        self.assertIn('"X-Content-Type-Options": "nosniff"', tmpl_part)
        self.assertIn('"Cache-Control": "private, no-store"', tmpl_part)

        tax_part = src.split("def export_tax_certification_csv", 1)[1].split("def export_tax_certification_pdf", 1)[0]
        self.assertIn('"X-Content-Type-Options": "nosniff"', tax_part)
        self.assertIn('"Cache-Control": "private, no-store"', tax_part)
