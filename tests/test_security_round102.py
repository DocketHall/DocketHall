"""Regression tests for Round 102 observability, SLA, and updates security hardening."""
from __future__ import annotations

import json
import os
import pathlib
import stat
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import observability, updates  # noqa: E402


class SecurityRound102Tests(unittest.TestCase):
    def test_send_error_alert_redacts_raw_message_and_enforces_https_in_prod(self):
        observability._LAST_ALERT_AT.clear()
        sent_bodies: list[bytes] = []

        class _FakeThread:
            def __init__(self, target=None, daemon=None):
                self._target = target

            def start(self):
                self._target()

        def _fake_urlopen(req, timeout=5, max_redirects=0):
            sent_bodies.append(req.data)
            cm = MagicMock()
            cm.__enter__.return_value = MagicMock()
            return cm

        # Plaintext http:// rejected in production
        with (
            patch.dict(os.environ, {"ERROR_ALERT_WEBHOOK_URL": "http://alerts.example.com/hook", "ENVIRONMENT": "production"}, clear=False),
            patch.object(observability.threading, "Thread", _FakeThread),
            patch("api.app.external_search.ssrf_safe_urlopen", side_effect=_fake_urlopen),
        ):
            observability.send_error_alert("RuntimeError", "secret=abc123", path="/api/test", request_id="req1")
        self.assertEqual(sent_bodies, [])

        # https:// succeeds and does NOT forward raw secret message
        observability._LAST_ALERT_AT.clear()
        with (
            patch.dict(os.environ, {"ERROR_ALERT_WEBHOOK_URL": "https://alerts.example.com/hook", "ENVIRONMENT": "production"}, clear=False),
            patch.object(observability.threading, "Thread", _FakeThread),
            patch("api.app.external_search.ssrf_safe_urlopen", side_effect=_fake_urlopen),
        ):
            observability.send_error_alert("RuntimeError", "SELECT * FROM users WHERE ssn='123-45-6789'", path="/api/test", request_id="req2")
        self.assertEqual(len(sent_bodies), 1)
        payload = json.loads(sent_bodies[0].decode("utf-8"))
        self.assertNotIn("message", payload)
        self.assertNotIn("123-45-6789", json.dumps(payload))
        self.assertEqual(payload["error_type"], "RuntimeError")
        self.assertEqual(payload["path"], "/api/test")
        self.assertEqual(payload["request_id"], "req2")

    def test_sla_queries_are_bounded_and_digest_uses_sla_digest_key(self):
        sla_src = (ROOT / "api" / "app" / "sla.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(sla_src.count("LIMIT 500"), 3)
        self.assertIn('"sla_digest"', sla_src)
        self.assertNotIn('"permits_updated"', sla_src)

    def test_trigger_system_upgrade_creates_status_json_with_0640_mode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(updates, "UPGRADE_DIR", tmpdir),
                patch.object(updates, "require_not_demo_mode"),
                patch.object(updates, "_read_upgrade_state", return_value=(True, {}, "")),
                patch.object(updates, "record_audit"),
            ):
                res = updates.trigger_system_upgrade(user={"username": "admin1"}, _reauth={})
            self.assertTrue(res["queued"])
            st_mode = stat.S_IMODE(os.stat(os.path.join(tmpdir, "status.json")).st_mode)
            self.assertEqual(st_mode & 0o007, 0)


if __name__ == "__main__":
    unittest.main()
