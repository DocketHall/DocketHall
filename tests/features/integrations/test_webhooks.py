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

"""Webhooks."""

from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock, patch

from tests.support.outbox import deliver
from tests.support.paths import REPO
from tests.support.waiting import wait_until

REPO_ROOT = REPO

APP_ROOT = REPO_ROOT / "api" / "app"

def _load_rate_limit_module():
    path = APP_ROOT / "limits/rate_limit.py"
    spec = importlib.util.spec_from_file_location("app._rate_limit_r33", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_outbound_webhooks_ssrf_blocked(admin_client):
    for bad_url in (
        "http://169.254.169.254/latest/meta-data",
        "http://127.0.0.1:8080/api/me",
        "http://localhost/admin",
    ):
        res = admin_client.post(
            "/api/integrations/webhooks",
            json={"name": "Bad SSRF", "target_url": bad_url, "events": ["webhook.test"], "enabled": True},
        )
        assert res.status_code == 400, f"Expected 400 for {bad_url}, got {res.status_code}: {res.text}"


def test_outbound_webhooks_crud_signing_and_dispatch(admin_client, applicant_client, anon_client, monkeypatch):
    import app.other_sites.external_search as ext_search
    assert anon_client.get("/api/integrations/webhooks").status_code == 401
    assert applicant_client.get("/api/integrations/webhooks").status_code == 403

    monkeypatch.setenv("ALLOW_INSECURE_HTTP_WEBHOOKS", "true")
    monkeypatch.setattr(ext_search, "_is_public_ip", lambda ip_str: ip_str == "127.0.0.1")

    received: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            received.append({
                "event": self.headers.get("X-DocketHall-Event"),
                "sig": self.headers.get("X-DocketHall-Signature"),
                "raw": raw,
                "json": json.loads(raw.decode("utf-8")),
            })
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

        def log_message(self, format, *args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    try:
        secret = "test_signing_secret_12345"
        created = admin_client.post(
            "/api/integrations/webhooks",
            json={
                "name": "Local Test Receiver",
                "target_url": f"http://127.0.0.1:{port}/hook",
                "secret": secret,
                "events": ["work_order.created"],
                "enabled": True,
            },
        )
        assert created.status_code == 201, created.text
        hook = created.json()
        assert hook["signing_secret"] == secret
        listed = admin_client.get("/api/integrations/webhooks").json()["webhooks"]
        assert [h["secret_preview"] for h in listed if h["id"] == hook["id"]] == ["test••••••••2345"]

        # Test ping endpoint
        ping = admin_client.post(f"/api/integrations/webhooks/{hook['id']}/test")
        assert ping.status_code == 200, ping.text
        assert ping.json()["success"] is True
        assert ping.json()["status_code"] == 200
        assert len(received) == 1
        assert received[0]["event"] == "webhook.test"
        expected_sig = "sha256=" + hmac.new(secret.encode("utf-8"), received[0]["raw"], hashlib.sha256).hexdigest()
        assert received[0]["sig"] == expected_sig

        # Trigger real work_order.created event
        wo = admin_client.post(
            "/api/complaints/work-orders",
            json={"category": "Pothole / Street", "location": "1st & Main", "description": "Fill pothole"},
        )
        assert wo.status_code == 201, wo.text
        deliver()

        wait_until(lambda: len(received) >= 2, timeout=3, required=False)
        assert len(received) == 2
        assert received[1]["event"] == "work_order.created"
        assert received[1]["json"]["data"]["work_order_number"] == wo.json()["work_order_number"]

        # Verify delivery log is recorded (background dispatcher writes to DB right after HTTP 200)
        def delivery_log():
            listing = admin_client.get("/api/integrations/webhooks")
            assert listing.status_code == 200
            deliveries = listing.json()["recent_deliveries"]
            return deliveries if len(deliveries) >= 2 else []

        wait_until(delivery_log, "the deliveries were not logged", timeout=3)

        # Delete webhook
        del_res = admin_client.delete(f"/api/integrations/webhooks/{hook['id']}")
        assert del_res.status_code == 200
    finally:
        srv.shutdown()
        srv.server_close()


class WebhooksTests(unittest.TestCase):
    def test_webhook_rate_limit_rule_matches(self):
        rl = _load_rate_limit_module()
        match_create = rl.match_rate_limit_rule("POST", "/api/integrations/webhooks")
        self.assertIsNotNone(match_create)
        self.assertEqual(match_create[0], "/api/integrations/webhooks")
        self.assertEqual(match_create[1], 20)
        self.assertEqual(match_create[2], 60)

        match_test = rl.match_rate_limit_rule("POST", "/api/integrations/webhooks/42/test")
        self.assertIsNotNone(match_test)
        self.assertEqual(match_test[0], "/api/integrations/webhooks")

    def test_list_webhooks_redacts_in_managed_hosting(self):
        from app.messages.webhooks import list_webhooks

        mock_conn = MagicMock()
        mock_conn.__enter__.return_value = mock_conn
        mock_conn.execute.return_value.fetchone.return_value = (3,)
        with patch("app.messages.webhooks.is_managed_hosting", return_value=True), patch("app.messages.webhooks.pool.connection", return_value=mock_conn):
            res = list_webhooks({"username": "admin", "role": "admin"})
        self.assertTrue(res["managed"])
        self.assertEqual(res["webhook_count"], 3)
        self.assertEqual(res["webhooks"], [])
        self.assertEqual(res["recent_deliveries"], [])

    def test_webhook_scheme_reenforced_and_payload_minimized(self):
        from app.messages.webhook_delivery import _minimize_delivery_payload, is_allowed_scheme

        with patch.dict(os.environ, {"ALLOW_INSECURE_HTTP_WEBHOOKS": "false"}, clear=False):
            self.assertFalse(is_allowed_scheme("http://hooks.example.com/ev"))
            self.assertTrue(is_allowed_scheme("https://hooks.example.com/ev"))

        with patch.dict(os.environ, {"ALLOW_INSECURE_HTTP_WEBHOOKS": "true"}, clear=False):
            self.assertTrue(is_allowed_scheme("http://hooks.example.com/ev"))

        minimized = _minimize_delivery_payload({
            "event": "permit.created",
            "timestamp": "2026-12-15T00:00:00Z",
            "tenant": "default",
            "data": {"id": 42, "permit_number": "PRM-1", "applicant_email": "pii@example.com"},
        })
        self.assertNotIn("applicant_email", minimized["data"])
        self.assertEqual(minimized["data"]["permit_number"], "PRM-1")
        self.assertIn("applicant_email", minimized["data_keys"])
