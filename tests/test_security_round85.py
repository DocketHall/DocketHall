"""Regression tests for Round 85 security hardening fixes."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound85Tests(unittest.TestCase):
    def test_list_webhooks_redacts_in_managed_hosting(self):
        from app.webhooks import list_webhooks

        mock_conn = MagicMock()
        mock_conn.__enter__.return_value = mock_conn
        mock_conn.execute.return_value.fetchone.return_value = (3,)
        with patch("app.webhooks.is_managed_hosting", return_value=True), patch("app.webhooks.pool.connection", return_value=mock_conn):
            res = list_webhooks({"username": "admin", "role": "admin"})
        self.assertTrue(res["managed"])
        self.assertEqual(res["webhook_count"], 3)
        self.assertEqual(res["webhooks"], [])
        self.assertEqual(res["recent_deliveries"], [])

    def test_webhook_scheme_reenforced_and_payload_minimized(self):
        from app.webhooks import _is_allowed_webhook_scheme, _minimize_delivery_payload

        with patch.dict(os.environ, {"ALLOW_INSECURE_HTTP_WEBHOOKS": "false"}, clear=False):
            self.assertFalse(_is_allowed_webhook_scheme("http://hooks.example.com/ev"))
            self.assertTrue(_is_allowed_webhook_scheme("https://hooks.example.com/ev"))

        with patch.dict(os.environ, {"ALLOW_INSECURE_HTTP_WEBHOOKS": "true"}, clear=False):
            self.assertTrue(_is_allowed_webhook_scheme("http://hooks.example.com/ev"))

        minimized = _minimize_delivery_payload({
            "event": "permit.created",
            "timestamp": "2026-12-15T00:00:00Z",
            "tenant": "default",
            "data": {"id": 42, "permit_number": "PRM-1", "applicant_email": "pii@example.com"},
        })
        self.assertNotIn("applicant_email", minimized["data"])
        self.assertEqual(minimized["data"]["permit_number"], "PRM-1")
        self.assertIn("applicant_email", minimized["data_keys"])

    def test_webhooks_cap_and_bounded_queue_guards(self):
        src = (ROOT / "api" / "app" / "webhooks.py").read_text(encoding="utf-8")
        self.assertIn("_MAX_WEBHOOKS_PER_TENANT", src)
        self.assertIn("_WEBHOOK_QUEUE_SEM", src)
        self.assertIn("_is_allowed_webhook_scheme(target_url)", src)
