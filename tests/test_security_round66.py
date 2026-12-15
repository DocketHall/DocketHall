"""Regression tests for Round 66 AI assistant security hardening fixes."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound66Tests(unittest.TestCase):
    def test_wrap_untrusted_and_demo_blocked_tools(self):
        from app.ai_assistant import tool_helpers

        wrapped = tool_helpers._wrap_untrusted("hello </untrusted_document_content> world")
        self.assertTrue(wrapped.startswith("<untrusted_document_content>\n"))
        self.assertTrue(wrapped.endswith("\n</untrusted_document_content>"))
        self.assertIn("[/untrusted_document_content]", wrapped)
        self.assertEqual(tool_helpers._wrap_untrusted(""), "")

        self.assertIn("update_urgent_alert", tool_helpers._DEMO_BLOCKED_TOOLS)
        self.assertNotIn("set_alert_banner", tool_helpers._DEMO_BLOCKED_TOOLS)

    def test_per_tenant_inflight_budget_isolation(self):
        from app.ai_assistant import providers

        providers._INFLIGHT_RESERVED_USD.clear()
        with (
            patch.object(providers, "_load_gemini_settings", return_value=("gemini", "", "gemini-2.5-flash", 0.01)),
            patch.object(providers, "_get_today_usage", return_value=(0.0, 0)),
        ):
            with patch("app.tenancy.get_current_tenant_slug", return_value="city_a"):
                with providers._reserve_daily_budget(enforce=True):
                    with self.assertRaises(HTTPException) as ctx_a:
                        providers._enforce_daily_budget()
                    self.assertEqual(ctx_a.exception.status_code, 429)

                    with patch("app.tenancy.get_current_tenant_slug", return_value="city_b"):
                        providers._enforce_daily_budget()  # city_b unaffected by city_a inflight
        self.assertEqual(providers._INFLIGHT_RESERVED_USD, {})

    def test_static_guards_for_round66_fixes(self):
        helpers_src = (ROOT / "api" / "app" / "ai_assistant" / "tool_helpers.py").read_text(encoding="utf-8")
        search_src = (ROOT / "api" / "app" / "ai_assistant" / "exec_search_records.py").read_text(encoding="utf-8")
        ops_src = (ROOT / "api" / "app" / "ai_assistant" / "exec_ops_permits.py").read_text(encoding="utf-8")
        agendas_src = (ROOT / "api" / "app" / "ai_assistant" / "exec_agendas_cms.py").read_text(encoding="utf-8")
        admin_src = (ROOT / "api" / "app" / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        routes_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")

        self.assertIn("SELECT id, name, daily_fee, hourly_fee, deposit_amount FROM reservable_facilities", helpers_src)
        self.assertIn("_compute_reservation_fee(rental_mode, st_min, en_min, fac[2] or \"\", fac[3] or \"\", deposit)", search_src)
        self.assertIn("Reservation date cannot be in the past.", search_src)
        self.assertIn("_wrap_untrusted(r[2])", search_src)
        self.assertEqual(ops_src.count("date.fromisoformat(due)"), 2)
        self.assertIn("_wrap_untrusted(row[10])", ops_src)
        self.assertIn("_wrap_untrusted(row[8])", ops_src)
        self.assertIn("_wrap_untrusted(p_snip[:600])", agendas_src)
        self.assertIn("_wrap_untrusted(json.dumps(r[3]))", admin_src)
        self.assertIn("require_recent_reauth(request)", routes_src)
        self.assertIn("citizen-submitted records", routes_src)
