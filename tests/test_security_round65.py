"""Regression tests for Round 65 security hardening fixes."""
import sys
import unittest
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound65Tests(unittest.TestCase):
    def test_parse_cents_sums_composite_deposit_fees(self):
        from app.payments.schema import _parse_cents

        self.assertEqual(_parse_cents("$50.00"), 5000)
        self.assertEqual(_parse_cents("$50.00 + $100.00 deposit"), 15000)
        self.assertEqual(_parse_cents("$0.00 + $25.00 deposit"), 2500)
        self.assertEqual(_parse_cents("$1,250.50 + $250.00 deposit"), 150050)
        self.assertEqual(_parse_cents("Free"), 0)

    def test_bills_due_date_validation_and_rolled_over_refund_guard(self):
        from app.payments.bills import _validate_optional_iso_date

        self.assertEqual(_validate_optional_iso_date(""), "")
        self.assertEqual(_validate_optional_iso_date("2026-12-15"), "2026-12-15")
        for bad in ("12/15/2026", "2026-02-30", "next friday"):
            with self.assertRaises(HTTPException) as ctx:
                _validate_optional_iso_date(bad)
            self.assertEqual(ctx.exception.status_code, 400)

        bills_src = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(bills_src.count("due_date ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$'"), 2)
        self.assertIn('if cur_status == "rolled_over":', bills_src)

    def test_backup_reauth_and_active_admin_restore_guard(self):
        archive_src = (ROOT / "api" / "app" / "backup" / "archive.py").read_text(encoding="utf-8")
        offsite_src = (ROOT / "api" / "app" / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        storage_src = (ROOT / "api" / "app" / "backup" / "storage_admin.py").read_text(encoding="utf-8")

        self.assertIn('require_not_demo_mode("Backup export")\n    require_recent_reauth(request)', archive_src)
        self.assertIn("Archive users.json must contain at least one active admin user", archive_src)
        self.assertIn("Depends(require_recent_reauth)", offsite_src)
        self.assertIn("if force:\n        require_recent_reauth(request)", storage_src)
        self.assertIn("if not body.dry_run:\n        require_recent_reauth(request)", storage_src)
