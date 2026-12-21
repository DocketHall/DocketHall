# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 17 security hardening regression tests."""

import inspect
import uuid
from datetime import date, timedelta

import pytest

from app import calendar_mod, rate_limit, webhooks
from app.backup import offsite_and_demo
from app.db import pool
from app.tenancy import tenant_context


def test_mail_webhook_rate_limit_body_cap_and_uniform_error(anon_client, monkeypatch):
    # 1. Rate-limit rule exists for print-and-mail webhook
    rule = rate_limit.match_rate_limit_rule("POST", "/api/utilities/mail-webhook")
    assert rule is not None

    # 2. Oversized payload (> 1 MiB) is rejected with 413 before parsing
    big_payload = b"{" + (b"a" * (1024 * 1024 + 64)) + b"}"
    r_big = anon_client.post(
        "/api/utilities/mail-webhook",
        content=big_payload,
        headers={"Content-Type": "application/json"},
    )
    assert r_big.status_code == 413

    # 3. Unconfigured secret and wrong secret return identical 401 responses (no config probing)
    monkeypatch.setattr("app.utilities._load_print_mail_runtime", lambda _conn: (True, "lob", "", {}))
    monkeypatch.delenv("PRINT_MAIL_WEBHOOK_SECRET", raising=False)
    r_unconf = anon_client.post(
        "/api/utilities/mail-webhook",
        json={"event_type": {"id": "letter.delivered"}, "body": {"id": "ltr_1"}},
    )
    assert r_unconf.status_code == 401
    assert r_unconf.json()["detail"] == "Invalid webhook signature"

    monkeypatch.setenv("PRINT_MAIL_WEBHOOK_SECRET", "real-secret-123")
    r_bad = anon_client.post(
        "/api/utilities/mail-webhook",
        headers={"X-Webhook-Secret": "wrong-secret"},
        json={"event_type": {"id": "letter.delivered"}, "body": {"id": "ltr_1"}},
    )
    assert r_bad.status_code == 401
    assert r_bad.json()["detail"] == r_unconf.json()["detail"]


def test_public_confirm_email_rate_limit_is_tenant_scoped(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "1")
    rate_limit.rate_limiter.reset()
    email = f"resident-{uuid.uuid4().hex[:8]}@example.com"

    with tenant_context("alpha", "tenant_alpha"):
        assert rate_limit.check_public_confirm_email_rate_limit(email) is True
        assert rate_limit.check_public_confirm_email_rate_limit(email) is True
        assert rate_limit.check_public_confirm_email_rate_limit(email) is True
        assert rate_limit.check_public_confirm_email_rate_limit(email) is False

    # Same email on another tenant must retain its own quota
    with tenant_context("beta", "tenant_beta"):
        assert rate_limit.check_public_confirm_email_rate_limit(email) is True


def test_delete_paid_facility_reservation_blocked_and_approval_locks_facility(admin_client, anon_client):
    # Verify update_reservation locks the facility row inside a transaction
    src = inspect.getsource(calendar_mod.update_reservation)
    assert "conn.transaction()" in src
    assert "reservable_facilities WHERE id = %s FOR UPDATE" in src

    fac_name = f"Audit Hall {uuid.uuid4().hex[:6]}"
    fac = admin_client.post(
        "/api/calendar/facilities",
        json={"name": fac_name, "daily_fee": "$100.00", "is_active": True},
    )
    assert fac.status_code == 201, fac.text
    fac_id = fac.json()["id"]

    ev_date = (date.today() + timedelta(days=20)).isoformat()
    res = anon_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": fac_id,
            "event_date": ev_date,
            "requester_name": "Paid Renter",
            "requester_email": "renter@example.com",
        },
    )
    assert res.status_code == 201, res.text
    res_id = res.json()["id"]

    # Mark reservation as paid
    upd = admin_client.patch(
        f"/api/calendar/reservations/{res_id}",
        json={"status": "approved", "payment_status": "paid"},
    )
    assert upd.status_code == 200, upd.text

    # Deleting a paid reservation must be blocked with 409
    d_paid = admin_client.delete(f"/api/calendar/reservations/{res_id}")
    assert d_paid.status_code == 409

    # Once marked unpaid, deletion succeeds
    admin_client.patch(f"/api/calendar/reservations/{res_id}", json={"payment_status": "unpaid"})
    d_ok = admin_client.delete(f"/api/calendar/reservations/{res_id}")
    assert d_ok.status_code == 200


def test_backup_policy_requires_infra_admin_and_sanitizes_s3_errors(admin_client, monkeypatch):
    # In managed hosting, tenant admin cannot read host S3 backup policy
    monkeypatch.setenv("MANAGED_HOSTING", "1")
    res = admin_client.get("/api/backup/policy")
    assert res.status_code == 403
    monkeypatch.delenv("MANAGED_HOSTING", raising=False)

    # Offsite backup error persisted in config must not leak raw internal exception details
    def _boom(*_args, **_kwargs):
        raise RuntimeError("Could not connect to internal-minio.cluster.local:9000 with key AKIASECRET")

    monkeypatch.setattr(offsite_and_demo, "_get_offsite_s3_client", _boom)
    monkeypatch.setattr(
        offsite_and_demo,
        "_load_backup_policy",
        lambda _conn: (
            {
                "enabled": True,
                "target_type": "local_s3",
                "s3_bucket": "backups",
                "s3_prefix": "backups/",
                "retain_backups_count": 5,
            },
            "secret",
        ),
    )
    with pytest.raises(RuntimeError):
        offsite_and_demo.run_scheduled_offsite_backup(actor_username="admin", force=True)

    with pool.connection() as conn:
        row = conn.execute(
            "SELECT config FROM core_integrations WHERE provider = 'offsite_backup_policy'"
        ).fetchone()
    err_saved = (row[0] or {}).get("last_offsite_error", "") if row else ""
    assert "internal-minio.cluster.local" not in err_saved
    assert "AKIASECRET" not in err_saved
    assert "Offsite backup failed" in err_saved


def test_public_heavy_endpoints_rate_limited_and_search_q_bounded(anon_client):
    for method, path in [
        ("GET", "/api/agendas/public/1/packet.pdf"),
        ("GET", "/api/agendas/public/1/minutes.pdf"),
        ("GET", "/api/public/transparency"),
        ("GET", "/api/public/performance"),
        ("GET", "/api/public/performance.csv"),
        ("GET", "/api/calendar/public/ics"),
    ]:
        assert rate_limit.match_rate_limit_rule(method, path) is not None, f"Missing rule for {method} {path}"

    too_long = "x" * 201
    for url in [
        f"/api/public/search?q={too_long}",
        f"/api/pages/public?q={too_long}",
        f"/api/directory/public?q={too_long}",
        f"/api/directory/locations/public?q={too_long}",
        f"/api/notices/public?q={too_long}",
    ]:
        r = anon_client.get(url)
        assert r.status_code == 422, f"Expected 422 for {url}, got {r.status_code}"


def test_relative_url_sanitization_and_bulletin_bounds(admin_client, anon_client):
    # Notices reject backslashes, %5c, and control characters
    for bad_url in ("/\\evil.example", "/%5cevil.example", "/ok\r\nX-Test: 1"):
        r = admin_client.post(
            "/api/notices",
            json={"title": "Test Notice", "category": "news", "attachment_url": bad_url},
        )
        assert r.status_code == 400, f"Expected 400 for notice url {bad_url!r}, got {r.status_code}"

    # Quick links reject backslashes, %5c, and control characters
    for bad_url in ("/\\evil.example", "/%5cevil.example", "/ok\n"):
        r = admin_client.post(
            "/api/pages/quick-links",
            json={"label": "Bad Link", "url": bad_url},
        )
        assert r.status_code == 400, f"Expected 400 for quick link {bad_url!r}, got {r.status_code}"

    # Bulletins reject unsafe link_path schemes/backslashes and oversized subjects
    r_js = admin_client.post(
        "/api/subscriptions/bulletin",
        json={"topic": "all", "subject": "Update", "body": "Hello", "link_path": "javascript:alert(1)"},
    )
    assert r_js.status_code == 400
    r_bs = admin_client.post(
        "/api/subscriptions/bulletin",
        json={"topic": "all", "subject": "Update", "body": "Hello", "link_path": "/\\evil.example"},
    )
    assert r_bs.status_code == 400
    r_long = admin_client.post(
        "/api/subscriptions/bulletin",
        json={"topic": "all", "subject": "S" * 201, "body": "Hello"},
    )
    assert r_long.status_code == 422

    # Share-card canonical link strips backslashes
    sc = anon_client.get("/api/public/share-card", params={"path": "/\\evil.example"})
    assert sc.status_code == 200
    assert "\\evil.example" not in sc.text


def test_codification_demo_guard_and_webhook_error_sanitization(admin_client, monkeypatch):
    # import-pdfs blocked in DEMO_MODE
    monkeypatch.setenv("DEMO_MODE", "1")
    r_demo = admin_client.post(
        "/api/codification/import-pdfs",
        files={"files": ("test.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
    )
    assert r_demo.status_code == 403
    monkeypatch.delenv("DEMO_MODE", raising=False)

    # Outbound webhook delivery sanitizes raw connection/DNS exceptions
    with pool.connection() as conn:
        wid = conn.execute(
            "INSERT INTO outbound_webhooks (name, target_url, secret, events, enabled, created_by) "
            "VALUES (%s, 'https://example.com/hook', 'whsec_test', '[\"*\"]'::jsonb, TRUE, 'admin') RETURNING id",
            (f"Sanitize Hook {uuid.uuid4().hex[:6]}",),
        ).fetchone()[0]

    def _fail_urlopen(*_args, **_kwargs):
        raise OSError("gaierror: internal-dns.corp.local failed on fd 17")

    from app import external_search

    monkeypatch.setattr(external_search, "ssrf_safe_urlopen", _fail_urlopen)
    delivery = webhooks._send_single_delivery(wid, "https://example.com/hook", "whsec_test", "webhook.test", {"ok": True})
    assert delivery["success"] is False
    assert "internal-dns.corp.local" not in delivery["error_message"]
    assert "Delivery failed" in delivery["error_message"]
