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

"""Request handling."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import types
import unittest
import uuid
from unittest.mock import MagicMock, patch

from app import main, observability, rate_limit
from app.csv_utils import csv_safe
from pydantic import ValidationError
from starlette.responses import Response

from tests.support.paths import REPO

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"


def test_nonexistent_ids_return_404_not_500(admin_client):
    """Missing resource IDs across all core modules return 404 cleanly."""
    missing = 99999999
    assert admin_client.get(f"/api/agendas/{missing}").status_code == 404
    assert admin_client.delete(f"/api/agendas/{missing}").status_code == 404
    assert admin_client.get(f"/api/agendas/{missing}/packet.pdf").status_code == 404
    assert admin_client.get(f"/api/agendas/{missing}/minutes.pdf").status_code == 404
    assert admin_client.delete(f"/api/agendas/{missing}/minutes-pdf").status_code == 404
    assert admin_client.get(f"/api/permits/{missing}").status_code == 404
    assert admin_client.delete(f"/api/permits/{missing}").status_code == 404
    assert admin_client.patch(f"/api/complaints/{missing}", json={"status": "resolved"}).status_code == 404
    assert admin_client.patch(f"/api/records/requests/{missing}", json={"status": "fulfilled"}).status_code == 404
    assert admin_client.patch(f"/api/calendar/reservations/{missing}", json={"status": "approved"}).status_code == 404
    assert admin_client.delete(f"/api/forms/{missing}").status_code == 404


def test_malformed_dates_and_empty_uploads_rejected_cleanly(admin_client, anon_client):
    """Malformed dates, past deadlines, and empty/non-PDF uploads return 400/422, never 500."""
    # Past or invalid reservation date
    bad_res = anon_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": 1,
            "event_date": "not-a-date",
            "rental_mode": "full_day",
            "requester_name": "Test User",
            "requester_email": "test@example.com",
        },
    )
    assert bad_res.status_code in (400, 422)

    # Empty & non-PDF uploads to agenda packet-pdf and minutes-pdf
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Upload Validation Agenda", "body": "City Council", "meeting_date": "2026-11-01"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]

    for endpoint in (f"/api/agendas/{aid}/packet-pdf", f"/api/agendas/{aid}/minutes-pdf"):
        empty = admin_client.post(endpoint, files={"file": ("empty.pdf", b"", "application/pdf")})
        assert empty.status_code == 400
        non_pdf = admin_client.post(endpoint, files={"file": ("evil.pdf", b"<script>alert(1)</script>", "application/pdf")})
        assert non_pdf.status_code == 400


def test_csv_exports_neutralize_formula_injection(admin_client, anon_client):
    """Formula-like user inputs in permits and forms are neutralized in CSV exports."""
    fid = admin_client.post(
        "/api/forms",
        json={
            "title": "CSV Safety Form",
            "slug": f"csv-safety-{uuid.uuid4().hex[:6]}",
            "fields": [{"key": "note", "label": "Note", "type": "text", "required": True}],
            "allow_anonymous": True,
            "is_public": True,
        },
    ).json()["id"]

    sub = anon_client.post(
        f"/api/forms/public/{fid}/submit",
        json={"responses": {"note": "=CMD|'/C calc'!A0"}},
    )
    assert sub.status_code == 201

    csv_resp = admin_client.get(f"/api/forms/{fid}/submissions.csv")
    assert csv_resp.status_code == 200
    assert "'=CMD" in csv_resp.text


def test_double_delete_is_safe_404(admin_client):
    """Deleting a resource twice returns 404 on the second call without raising 500."""
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Temp Delete Agenda", "body": "City Council", "meeting_date": "2026-12-01"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]

    assert admin_client.delete(f"/api/agendas/{aid}").status_code == 200
    assert admin_client.delete(f"/api/agendas/{aid}").status_code == 404


def test_readiness_and_request_id_header(anon_client):
    """GET /api/ready verifies DB + storage connectivity and returns X-Request-ID."""
    res = anon_client.get("/api/ready", headers={"X-Request-ID": "req-test-123"})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "ready"
    assert res.json()["checks"]["database"]["ok"] is True
    assert res.json()["checks"]["storage"]["ok"] is True
    assert res.headers.get("X-Request-ID") == "req-test-123"


def test_cross_origin_csrf_rejected(admin_client):
    res = admin_client.post(
        "/api/logout",
        headers={"Origin": "https://evil.dockethall.com", "Host": "docketwood.dockethall.com"},
    )
    assert res.status_code == 403


def test_csv_formula_injection_neutralized():
    from app.csv_utils import csv_safe

    assert csv_safe("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert csv_safe("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert csv_safe("@SUM(1+1)") == "'@SUM(1+1)"
    assert csv_safe("-1+1") == "'-1+1"
    assert csv_safe("-123.45") == "-123.45"
    assert csv_safe("Normal Contractor") == "Normal Contractor"
    assert csv_safe(123.45) == 123.45


class RequestHandlingTests(unittest.TestCase):
    def test_bounded_staff_and_public_adjacent_models(self):
        from app.modules.communications.blog.helpers import CommentIn
        from app.modules.codification.bulk_import import ImportUrlItem, ImportUrlsIn
        from app.modules.complaints.models import (
            ComplaintMessageIn,
            ComplaintPatchIn,
            ComplaintSettingsIn,
            NoticeOfViolationIn,
            ReinspectionIn,
            WorkOrderIn,
        )
        from app.modules.communications.notices import NoticeIn
        from app.modules.records.models import RecordCreateIn

        with self.assertRaises(ValidationError):
            CommentIn(author_name="A", body="Hello", website="x" * 201)
        with self.assertRaises(ValidationError):
            ComplaintSettingsIn(ordinance_presets=["p"] * 201)
        with self.assertRaises(ValidationError):
            ImportUrlItem(url="https://example.com/" + "a" * 2050)
        with self.assertRaises(ValidationError):
            ImportUrlsIn(items=[ImportUrlItem(url="https://example.com/a.pdf")] * 201)
        with self.assertRaises(ValidationError):
            NoticeIn(title="x" * 301)
        with self.assertRaises(ValidationError):
            RecordCreateIn(title="x" * 301)
        with self.assertRaises(ValidationError):
            ComplaintPatchIn(status="x" * 33)
        with self.assertRaises(ValidationError):
            ReinspectionIn(notes="x" * 5001)
        with self.assertRaises(ValidationError):
            NoticeOfViolationIn(issuing_official="x" * 201, required_action="fix", compliance_deadline="2026-12-31")
        with self.assertRaises(ValidationError):
            ComplaintMessageIn(body="x" * 5001)
        with self.assertRaises(ValidationError):
            WorkOrderIn(description="fix", latitude=99.0)

    def test_bounded_models_and_email_validation(self):
        from app.sign_in.session_routes import DemoLoginIn
        from app.backup.offsite import BackupPolicyIn
        from app.modules.reservations.models import PublicReservationIn
        from app.modules.codification.url_discovery import DiscoverUrlsIn
        from app.my_account import ProfileUpdateIn
        from app.modules.communications.pages import PageIn
        from app.payments.late_fees import BillingAutomationIn

        with self.assertRaises(ValidationError):
            DemoLoginIn(role="x" * 33)
        with self.assertRaises(ValidationError):
            BillingAutomationIn(flat_fee="1" * 33)
        with self.assertRaises(ValidationError):
            PageIn(title="t" * 251, body="ok")
        with self.assertRaises(ValidationError):
            DiscoverUrlsIn(page_url="https://example.com/" + "a" * 2049)
        with self.assertRaises(ValidationError):
            BackupPolicyIn(s3_bucket="b" * 256)
        with self.assertRaises(ValidationError):
            ProfileUpdateIn(email="e" * 255)

        with self.assertRaises(ValidationError):
            PublicReservationIn(
                facility_id=1,
                requester_name="Jane",
                requester_email="not-an-email",
                event_date="2026-12-20",
            )

    def test_resolve_request_id_accepts_safe_values_and_rejects_unsafe(self):
        from app.middleware.request_log import resolve_request_id

        self.assertEqual(resolve_request_id("req-123_abc.456"), "req-123_abc.456")
        max_valid = "A" * 64
        self.assertEqual(resolve_request_id(max_valid), max_valid)

        for bad in ("", "   ", "a" * 65, "bad\r\nheader", "bad value", "<script>", "id/with/slash"):
            resolved = resolve_request_id(bad)
            self.assertEqual(len(resolved), 12)
            self.assertRegex(resolved, r"^[0-9a-f]{12}$")

    def test_send_error_alert_redacts_raw_message_and_enforces_https_in_prod(self):
        observability._LAST_ALERT_AT.clear()
        sent_bodies: list[bytes] = []

        def _fake_urlopen(req, timeout=5, max_redirects=0):
            sent_bodies.append(req.data)
            cm = MagicMock()
            cm.__enter__.return_value = MagicMock()
            return cm

        # Plaintext http:// rejected in production
        with (
            patch.dict(os.environ, {"ERROR_ALERT_WEBHOOK_URL": "http://alerts.example.com/hook", "ENVIRONMENT": "production"}, clear=False),
            patch.object(observability._ALERT_EXECUTOR, "submit", side_effect=lambda fn, *a, **kw: fn(*a, **kw)),
            patch("app.external_search.ssrf_safe_urlopen", side_effect=_fake_urlopen),
        ):
            observability.send_error_alert("RuntimeError", path="/api/test", request_id="req1")
        self.assertEqual(sent_bodies, [])

        # https:// succeeds; the alert has no field for the error message
        observability._LAST_ALERT_AT.clear()
        with (
            patch.dict(os.environ, {"ERROR_ALERT_WEBHOOK_URL": "https://alerts.example.com/hook", "ENVIRONMENT": "production"}, clear=False),
            patch.object(observability._ALERT_EXECUTOR, "submit", side_effect=lambda fn, *a, **kw: fn(*a, **kw)),
            patch("app.external_search.ssrf_safe_urlopen", side_effect=_fake_urlopen),
        ):
            observability.send_error_alert("RuntimeError", path="/api/test", request_id="req2")
        self.assertEqual(len(sent_bodies), 1)
        payload = json.loads(sent_bodies[0].decode("utf-8"))
        self.assertNotIn("message", payload)
        self.assertEqual(payload["error_type"], "RuntimeError")
        self.assertEqual(payload["path"], "/api/test")
        self.assertEqual(payload["request_id"], "req2")

    def test_csv_safe_neutralizes_unicode_and_vertical_whitespace(self):
        self.assertEqual(csv_safe("\x0b=1+1"), "'\x0b=1+1")
        self.assertEqual(csv_safe("\x0c+SUM(A1)"), "'\x0c+SUM(A1)")
        self.assertEqual(csv_safe("\u00a0@CMD"), "'\u00a0@CMD")
        self.assertEqual(csv_safe(" =1+1"), "' =1+1")
        self.assertEqual(csv_safe("-123.45"), "-123.45")
        self.assertEqual(csv_safe("Normal Text"), "Normal Text")

    def test_escape_like_escapes_wildcards_and_backslash(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.permits.notifications import _escape_like

        self.assertEqual(_escape_like("100%_test\\dir"), "100\\%\\_test\\\\dir")

    def test_get_client_ip_rejects_wildcard_proxy_and_normalizes_xff_hops(self):
        with patch.dict(os.environ, {"TRUSTED_PROXIES": "*"}):
            self.assertFalse(rate_limit._is_trusted_proxy("10.0.0.1"))
            req = types.SimpleNamespace(
                client=types.SimpleNamespace(host="10.0.0.1"),
                headers={"x-forwarded-for": "1.2.3.4"},
            )
            self.assertEqual(rate_limit.get_client_ip(req), "10.0.0.1")

        with patch.dict(os.environ, {"TRUSTED_PROXIES": "10.0.0.0/8"}):
            # Non-canonical IPv6 is normalized
            req_v6 = types.SimpleNamespace(
                client=types.SimpleNamespace(host="10.0.0.2"),
                headers={"x-forwarded-for": "2001:0db8:0000:0000:0000:0000:0000:0001, 10.0.0.5"},
            )
            self.assertEqual(rate_limit.get_client_ip(req_v6), "2001:db8::1")

            # Malformed hop falls back to peer
            req_bad = types.SimpleNamespace(
                client=types.SimpleNamespace(host="10.0.0.2"),
                headers={"x-forwarded-for": "not-an-ip"},
            )
            self.assertEqual(rate_limit.get_client_ip(req_bad), "10.0.0.2")

    def test_origin_csrf_middleware_enforces_https_scheme(self):
        async def _ok(_req):
            return Response("ok")

        req_http = MagicMock()
        req_http.method = "POST"
        req_http.scope = {"path": "/api/agendas"}
        req_http.headers = {"host": "city.gov", "origin": "http://city.gov"}
        req_http.cookies = {}

        with (
            patch.dict(os.environ, {"APP_BASE_URL": "https://city.gov"}),
            patch.object(main.tenancy, "is_multi_tenant", return_value=False),
        ):
            resp = asyncio.run(main.origin_csrf_middleware(req_http, _ok))
        self.assertEqual(resp.status_code, 403)

        req_https = MagicMock()
        req_https.method = "POST"
        req_https.scope = {"path": "/api/agendas"}
        req_https.headers = {"host": "city.gov", "origin": "https://city.gov"}
        req_https.cookies = {}
        with (
            patch.dict(os.environ, {"APP_BASE_URL": "https://city.gov"}),
            patch.object(main.tenancy, "is_multi_tenant", return_value=False),
        ):
            resp_ok = asyncio.run(main.origin_csrf_middleware(req_https, _ok))
        self.assertEqual(resp_ok.status_code, 200)

    def test_cache_control_no_store_on_non_allowlisted_and_header_auth_gets(self):
        async def _call_next(_req):
            return Response(content=b"{}", media_type="application/json", status_code=200)

        def _make_req(path: str, headers: dict | None = None):
            r = MagicMock()
            r.method = "GET"
            r.scope = {"path": path}
            r.headers = headers or {}
            r.cookies = {}
            r.client = types.SimpleNamespace(host="127.0.0.1")
            return r

        with (
            patch.object(rate_limit, "get_client_ip", return_value="127.0.0.1"),
            patch.object(rate_limit, "match_rate_limit_rule", return_value=None),
        ):
            # Non-allowlisted GET defaults to private, no-store
            r1 = asyncio.run(main.observability_and_rate_limit_middleware(_make_req("/api/permits/public/lookup"), _call_next))
            self.assertEqual(r1.headers.get("cache-control"), "private, no-store")
            self.assertEqual(r1.headers.get("vary"), "Host, Cookie, Authorization")

            # Allowlisted public GET with Authorization header is NOT publicly cached
            r2 = asyncio.run(
                main.observability_and_rate_limit_middleware(
                    _make_req("/api/branding", {"authorization": "Bearer tok"}),
                    _call_next,
                )
            )
            self.assertEqual(r2.headers.get("cache-control"), "private, no-store")

    def test_readiness_hides_checks_from_non_admin_remote_callers(self):
        req = MagicMock()
        req.client = types.SimpleNamespace(host="198.51.100.10")
        req.headers = {}

        with (
            patch.object(main.auth_sessions, "current_user", return_value={"username": "resident", "role": "applicant", "permissions": []}),
            patch.object(main.observability, "check_readiness", return_value=(True, {"db": "ok", "storage": "ok"})),
        ):
            res_non_admin = main.readiness(req)
        self.assertEqual(res_non_admin, {"status": "ready"})

        with (
            patch.object(main.auth_sessions, "current_user", return_value={"username": "admin", "role": "admin", "permissions": ["*"]}),
            patch.object(main.observability, "check_readiness", return_value=(True, {"db": "ok", "storage": "ok"})),
        ):
            res_admin = main.readiness(req)
        self.assertEqual(res_admin, {"status": "ready", "checks": {"db": "ok", "storage": "ok"}})

        with (
            patch.object(main.auth_sessions, "current_user", return_value={"username": "resident", "role": "applicant", "permissions": []}),
            patch.object(main.observability, "check_readiness", return_value=(False, {"db": "down"})),
        ):
            res_deg = main.readiness(req)
        self.assertEqual(res_deg.status_code, 503)
        self.assertEqual(json.loads(res_deg.body), {"status": "degraded"})
