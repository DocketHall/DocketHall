"""Regression tests for Round 68 utilities, integrations, and rate-limit hardening."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound68Tests(unittest.TestCase):
    def test_decimal_helper_rejects_non_finite_and_models_validate_lists(self):
        from app.utilities import GenerateBillIn, UtilitySettingsIn, _d

        self.assertEqual(_d("NaN"), Decimal("0"))
        self.assertEqual(_d("sNaN"), Decimal("0"))
        self.assertEqual(_d("Infinity"), Decimal("0"))
        self.assertEqual(_d("-Infinity"), Decimal("0"))
        self.assertEqual(_d("12.34"), Decimal("12.34"))

        with self.assertRaises(ValueError):
            UtilitySettingsIn(water_tiers=[{"up_to": 1000, "rate": -1.0}])
        with self.assertRaises(ValueError):
            UtilitySettingsIn(water_tiers=[{"up_to": 1000, "rate": float("nan")}])
        with self.assertRaises(ValueError):
            UtilitySettingsIn(fixed_charges=[{"label": "", "amount": 5.0}])
        with self.assertRaises(ValueError):
            GenerateBillIn(line_items_override=[{"label": "Bad", "amount": "NaN"}])
        with self.assertRaises(ValueError):
            GenerateBillIn(line_items_override=[{"label": "Bad", "amount": float("inf")}])

        ok = GenerateBillIn(line_items_override=[{"label": "Water", "amount": "$25.00"}])
        self.assertEqual(ok.line_items_override[0].label, "Water")

    def test_rate_limit_covers_my_account_profile(self):
        from app import rate_limit

        self.assertEqual(
            rate_limit.match_rate_limit_rule("PUT", "/api/my-account/profile"),
            ("/api/my-account/profile", 10, 300),
        )

    def test_integrations_webhook_secret_and_utilities_guards(self):
        from app.integrations import PrintMailConfigIn

        cfg = PrintMailConfigIn(webhook_secret="whsec_test_123")
        self.assertEqual(cfg.webhook_secret, "whsec_test_123")

        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("webhook_secret_masked", integ_src)

        util_src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn("if is_multi_tenant():\n            secret = tenant_secret", util_src)
        self.assertIn("force_close_with_balance: bool = False", util_src)
        self.assertEqual(util_src.count("Query(default=None, ge=2000, le=2100)"), 4)
