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

"""Action items."""

from __future__ import annotations

import os
import sys
import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from app import notifications, rate_limit
from app.db import pool
from fastapi import HTTPException
from pydantic import ValidationError

from tests.support.paths import REPO


class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeCursor:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        self._cur = self._responses.pop(0) if self._responses else []

    def fetchone(self):
        return self._cur[0] if getattr(self, "_cur", None) else None

    def fetchall(self):
        return list(getattr(self, "_cur", []))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []
        self.cur = _FakeCursor(responses)

    def cursor(self):
        return self.cur

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    def commit(self):
        pass

    @contextmanager
    def transaction(self):
        yield

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"

ROOT = REPO


def test_notifications_role_based_pending_and_resolve(admin_client, anon_client):
    # Register resident and engineer accounts via /api/register
    r_app = anon_client.post(
        "/api/register",
        json={"username": "res_notif", "email": "res_notif@example.com", "password": "Password123!"},
    )
    assert r_app.status_code == 201, r_app.text

    r_eng = anon_client.post(
        "/api/register",
        json={"username": "eng_notif", "email": "eng_notif@example.com", "password": "Password123!"},
    )
    assert r_eng.status_code == 201, r_eng.text

    # Seed an approved unpaid permit, a routed workflow step, a permit message, and an agenda proposal
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE username = 'res_notif'")
            res_id = cur.fetchone()[0]
            cur.execute(
                "UPDATE users SET role = 'non_admin_staff', title = 'City Engineer', permissions = '[\"permits.manage\"]'::jsonb WHERE username = 'eng_notif'"
            )
            cur.execute(
                """
                INSERT INTO permits (permit_number, applicant_user_id, applicant_username, applicant_name, property_address, status, payment_status, fee_amount)
                VALUES ('P-NOTIF-1', %s, 'res_notif', 'Resident One', '100 Main St', 'approved', 'unpaid', '$50')
                RETURNING id
                """,
                (res_id,),
            )
            pid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status)
                VALUES (%s, 'Engineering Review', 'Engineering', 'eng_notif', 'pending')
                """,
                (pid,),
            )
            cur.execute(
                """
                INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body)
                VALUES (%s, 'eng_notif', 'non_admin_staff', FALSE, 'Drainage plan looks good.')
                """,
                (pid,),
            )
            cur.execute(
                """
                INSERT INTO council_submissions (submitted_username, title, status)
                VALUES ('council_notif', 'Sidewalk Repair Proposal', 'pending')
                """
            )
        conn.commit()

    # 1. Resident sees Payment Due + New Message
    res_login = anon_client.post("/api/login", json={"username": "res_notif", "password": "Password123!"})
    assert res_login.status_code == 200
    res_pending = anon_client.get("/api/notifications/pending")
    assert res_pending.status_code == 200
    res_badges = {it["badge"] for it in res_pending.json()["items"]}
    assert "Payment Due" in res_badges
    assert "New Message" in res_badges

    # 2. Engineer sees Routed to You
    eng_login = anon_client.post("/api/login", json={"username": "eng_notif", "password": "Password123!"})
    assert eng_login.status_code == 200
    eng_pending = anon_client.get("/api/notifications/pending")
    assert eng_pending.status_code == 200
    assert any(it["badge"] == "Routed to You" for it in eng_pending.json()["items"])

    # 3. Admin/Clerk sees Feedback + Agenda Proposal, and can resolve one
    adm_pending = admin_client.get("/api/notifications/pending")
    assert adm_pending.status_code == 200
    adm_items = adm_pending.json()["items"]
    assert any(it["badge"] == "Feedback" for it in adm_items)
    proposal = next(it for it in adm_items if it["badge"] == "Agenda Proposal")

    r_res = admin_client.post("/api/notifications/resolve", json={"item_key": proposal["key"]})
    assert r_res.status_code == 200
    adm_after = admin_client.get("/api/notifications/pending").json()["items"]
    assert all(it["key"] != proposal["key"] for it in adm_after)


def test_all_public_submissions_gavel_and_channel_routing(admin_client, anon_client):
    """All public submissions appear in Gavel and respect per-event user/email/gavel routing."""
    from app import integrations

    # Enable full module set so all tables exist
    assert admin_client.post("/api/modules/admin/preset", json={"preset": "full"}).status_code == 200

    # Create a staff user with complaints.manage
    r_staff = anon_client.post(
        "/api/register",
        json={"username": "staff_notif2", "email": "staff_notif2@example.com", "password": "Password123!"},
    )
    assert r_staff.status_code == 201, r_staff.text

    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE username = 'staff_notif2'")
            staff2_id = cur.fetchone()[0]
            cur.execute(
                "UPDATE users SET role = 'admin_staff' WHERE id = %s",
                (staff2_id,),
            )
            # Seed a 311 work order, a complaint, a FOIA request, and a contested citation
            cur.execute(
                """
                INSERT INTO public_works_orders (work_order_number, category, location, description, priority, status)
                VALUES ('WO-NOTIF-1', 'Pothole', '200 Elm St', 'Large pothole', 'urgent', 'open')
                """
            )
            cur.execute(
                """
                INSERT INTO complaints (complaint_number, subject_property_address, conduct_description, complainant_name, status)
                VALUES ('CMP-NOTIF-1', '300 Pine St', 'Tall weeds', 'Neighbor', 'submitted')
                """
            )
            cur.execute(
                """
                INSERT INTO public_records_requests (request_number, requester_name, subject, status)
                VALUES ('FOIA-NOTIF-1', 'Jane Doe', 'Budget records', 'submitted')
                """
            )
            cur.execute(
                """
                INSERT INTO municipal_bills (reference_number, bill_type, description, amount_due, payment_status, dispute_status, dispute_notes)
                VALUES ('CIT-NOTIF-1', 'citation', 'Overtime parking', '$25.00', 'unpaid', 'contested', 'Meter was broken')
                """
            )
        conn.commit()

    # Default: admin sees all four items
    pending = admin_client.get("/api/notifications/pending")
    assert pending.status_code == 200
    badges = {it["badge"] for it in pending.json()["items"]}
    assert {"311 / Work Order", "New Complaint", "FOIA Request", "Citation Contested"}.issubset(badges)

    # Route complaints_work_order ONLY to staff2_id with gavel=True, email=False
    # and complaints_submitted with gavel=False, email=True
    r_put = admin_client.put(
        "/api/integrations/notifications/complaints",
        json={
            "rules": {
                "complaints_work_order": {
                    "user_ids": [staff2_id],
                    "extra_emails": "crew@city.gov",
                    "gavel_enabled": True,
                    "email_enabled": False,
                },
                "complaints_submitted": {
                    "user_ids": [staff2_id],
                    "extra_emails": "",
                    "gavel_enabled": False,
                    "email_enabled": True,
                },
            }
        },
    )
    assert r_put.status_code == 200, r_put.text
    saved = r_put.json()["rules"]
    assert saved["complaints_work_order"]["gavel_enabled"] is True
    assert saved["complaints_work_order"]["email_enabled"] is False
    assert saved["complaints_submitted"]["gavel_enabled"] is False
    assert saved["complaints_submitted"]["email_enabled"] is True

    # Verify email recipient resolution respects email_enabled flag
    with pool.connection() as conn:
        assert integrations._resolve_event_recipients(conn, "complaints_work_order") == []
        assert integrations._resolve_event_recipients(conn, "complaints_submitted") == ["staff_notif2@example.com"]

    # Admin (not staff2_id) should no longer see 311 / Work Order or New Complaint
    adm_badges = {it["badge"] for it in admin_client.get("/api/notifications/pending").json()["items"]}
    assert "311 / Work Order" not in adm_badges
    assert "New Complaint" not in adm_badges

    # staff2_id sees 311 / Work Order, but NOT New Complaint (gavel_enabled=False)
    assert anon_client.post("/api/login", json={"username": "staff_notif2", "password": "Password123!"}).status_code == 200
    s2_badges = {it["badge"] for it in anon_client.get("/api/notifications/pending").json()["items"]}
    assert "311 / Work Order" in s2_badges
    assert "New Complaint" not in s2_badges


class ActionItemsTests(unittest.TestCase):
    def test_notifications_models_enforce_bounds(self) -> None:
        from app.notifications import ResolveManyIn, ResolveOneIn

        with self.assertRaises(ValidationError):
            ResolveOneIn(item_key="x" * 121)
        with self.assertRaises(ValidationError):
            ResolveManyIn(item_keys=["x" * 121])
        with self.assertRaises(ValidationError):
            ResolveManyIn(item_keys=["k"] * 201)
        ok = ResolveManyIn(item_keys=["permit-pay-1", "foia-2"])
        self.assertEqual(len(ok.item_keys), 2)

    def test_should_show_gavel_event_cannot_bypass_module_permission(self):
        from app.integrations import should_show_gavel_event

        routing = {"complaints_submitted": {"gavel_enabled": True, "user_ids": [42]}}
        self.assertFalse(should_show_gavel_event(routing, "complaints_submitted", 42, False))
        self.assertTrue(should_show_gavel_event(routing, "complaints_submitted", 42, True))
        self.assertFalse(should_show_gavel_event(routing, "complaints_submitted", 99, True))

    def test_notifications_resolve_validates_key_prunes_and_rate_limits(self):
        self.assertIsNotNone(rate_limit.match_rate_limit_rule("POST", "/api/notifications/resolve"))
        self.assertIsNotNone(rate_limit.match_rate_limit_rule("POST", "/api/notifications/resolve-all"))

        req = MagicMock()
        user = {"id": 5, "username": "resident", "role": "applicant"}

        with (
            patch.object(notifications, "_require_user", return_value=user),
            self.assertRaises(HTTPException) as ctx1,
        ):
            notifications.resolve_notification(notifications.ResolveOneIn(item_key="arbitrary-key-1"), req)
        self.assertEqual(ctx1.exception.status_code, 400)

        with (
            patch.object(notifications, "_require_user", return_value=user),
            self.assertRaises(HTTPException) as ctx2,
        ):
            notifications.resolve_all_notifications(notifications.ResolveManyIn(item_keys=["complaint-1", "bad-prefix-2"]), req)
        self.assertEqual(ctx2.exception.status_code, 400)

        conn = _FakeConn([])

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(notifications, "_require_user", return_value=user),
            patch.object(notifications, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
        ):
            res = notifications.resolve_notification(notifications.ResolveOneIn(item_key="complaint-42"), req)
        self.assertTrue(res["ok"])
        self.assertTrue(any("DELETE FROM user_notification_resolutions" in q for q, _ in conn.cur.executed))

    def test_last_alert_at_respects_max_keys_cap(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app import observability

        original_cache = dict(observability._LAST_ALERT_AT)
        try:
            observability._LAST_ALERT_AT.clear()
            fake_thread = MagicMock()
            with (
                patch.dict(os.environ, {"ERROR_ALERT_WEBHOOK_URL": "https://alerts.example.com/hook"}),
                patch.object(observability, "_MAX_ALERT_KEYS", 10),
                patch.object(observability.threading, "Thread", return_value=fake_thread),
            ):
                for i in range(25):
                    observability.send_error_alert("RuntimeError", f"err {i}", path=f"/api/path/{i}")
                self.assertLessEqual(len(observability._LAST_ALERT_AT), 10)
        finally:
            observability._LAST_ALERT_AT.clear()
            observability._LAST_ALERT_AT.update(original_cache)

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
