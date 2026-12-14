"""API tests for Outbound Webhooks / Integration Hub CRUD, HMAC signing, test delivery, and event dispatch."""
from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer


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
    import app.external_search as ext_search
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

        deadline = time.time() + 3.0
        while len(received) < 2 and time.time() < deadline:
            time.sleep(0.05)
        assert len(received) == 2
        assert received[1]["event"] == "work_order.created"
        assert received[1]["json"]["data"]["work_order_number"] == wo.json()["work_order_number"]

        # Verify delivery log is recorded (background dispatcher writes to DB right after HTTP 200)
        deliveries = []
        log_deadline = time.time() + 3.0
        while time.time() < log_deadline:
            listing = admin_client.get("/api/integrations/webhooks")
            assert listing.status_code == 200
            deliveries = listing.json()["recent_deliveries"]
            if len(deliveries) >= 2:
                break
            time.sleep(0.05)
        assert len(deliveries) >= 2

        # Delete webhook
        del_res = admin_client.delete(f"/api/integrations/webhooks/{hook['id']}")
        assert del_res.status_code == 200
    finally:
        srv.shutdown()
        srv.server_close()
