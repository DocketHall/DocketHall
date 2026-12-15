"""Regression tests for Round 84 security hardening fixes."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound84Tests(unittest.TestCase):
    def test_is_allowed_host_and_get_app_base_url_fail_closed(self):
        from app.integrations import _is_allowed_host, get_app_base_url

        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(_is_allowed_host("evil.example.com"))
            req = SimpleNamespace(
                headers={"host": "evil.example.com", "origin": "https://evil.example.com"},
                url=SimpleNamespace(scheme="https"),
            )
            self.assertEqual(get_app_base_url(req), "")

    def test_notification_routing_staff_only_and_ev_key_validation(self):
        from app.integrations import ModuleNotificationsIn, NotificationRuleIn, update_module_notifications

        bad_body = ModuleNotificationsIn(rules={"permits_BAD-KEY!": NotificationRuleIn()})
        with patch("app.integrations.require_not_demo_mode"):
            with self.assertRaises(HTTPException) as ctx:
                update_module_notifications(
                    "permits",
                    bad_body,
                    {"username": "admin", "role": "admin", "permissions": ["*"]},
                )
            self.assertEqual(ctx.exception.status_code, 400)

        src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(src.count("role NOT IN ('applicant', 'read_only')"), 3)

    def test_integrations_audit_and_bounded_email_queue(self):
        src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn('"integrations.google_cloud_validated"', src)
        self.assertIn('"integrations.email_tested"', src)
        self.assertIn('"integrations.email_test_failed"', src)
        self.assertIn("_EMAIL_QUEUE_SEM", src)
        self.assertIn("_submit_background_email", src)
