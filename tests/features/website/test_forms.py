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

"""Forms."""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from datetime import datetime, UTC
from unittest.mock import MagicMock, patch

from app.modules.communications.forms import FormSubmitIn, answering, definitions, questions, routes, submissions
from fastapi import HTTPException
from pydantic import ValidationError
from tests.support.questions import agree
from tests.support.rows import row


class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield


def test_form_forward_emails_on_submit(admin_client, monkeypatch):
    sent_calls = []
    from app import mail

    def fake_send_direct_email(recipients, subject, body, **kwargs):
        sent_calls.append((list(recipients), subject, body))

    monkeypatch.setattr(mail, "send_direct_email", fake_send_direct_email)

    f_res = admin_client.post(
        "/api/forms",
        json={
            "title": "Planner Consultation Test",
            "allow_anonymous": False,
            "forward_emails": "planner@oakridge.gov, engineer@oakridge.gov",
            "fields": [{"key": "topic", "label": "Topic", "type": "text", "required": True}],
        },
    )
    assert f_res.status_code == 201
    fid = f_res.json()["id"]
    assert f_res.json()["forward_emails"] == "planner@oakridge.gov, engineer@oakridge.gov"
    try:
        pub = admin_client.get("/api/forms/public").json()
        pub_match = next(f for f in pub if f["id"] == fid)
        assert "forward_emails" not in pub_match

        sub = admin_client.post(
            f"/api/forms/public/{fid}/submit",
            json={"submitter_name": "Pat", "submitter_email": "pat@example.com", "responses": {"topic": "Setback"}},
        )
        assert sub.status_code == 201
        assert any(
            recips == ["planner@oakridge.gov", "engineer@oakridge.gov"] and "Setback" in body
            for recips, _subj, body in sent_calls
        )

        # Verify AI list_forms + update_form tools work together
        from app.ai_assistant import execute_tool
        from app.ai_assistant.executor import run_table_tool
        from app.db import pool

        staff_user = {"id": 1, "username": "admin", "role": "admin", "permissions": []}
        listed, _ = execute_tool("list_forms", {"query": "Planner Consultation Test"}, staff_user)
        assert listed["ok"] and any(f["id"] == fid for f in listed["forms"])
        with pool.connection() as conn:
            updated, act = run_table_tool(
                conn,
                "update_form",
                {"form_id": fid, "description": "First 60 minutes per property per year are free."},
                staff_user,
                staff_user["username"],
            )
            assert updated["ok"] and updated["form_id"] == fid
            assert act["route"] == "/app/forms-manage"
    finally:
        agree(admin_client, "DELETE", f"/api/forms/{fid}")


def test_form_fields_and_options_round_trip(admin_client, anon_client):
    created = admin_client.post(
        "/api/forms",
        json={
            "title": "Mascot Poll Round-Trip Test",
            "form_kind": "poll",
            "description": "Vote for mascot",
            "is_public": True,
            "fields": [
                {
                    "key": "squirrel_color",
                    "section": "Vote",
                    "label": "Favorite squirrel?",
                    "type": "radio",
                    "required": True,
                    "options": ["red", "gray"],
                }
            ],
        },
    )
    assert created.status_code == 201, created.text
    fid = created.json()["id"]
    try:
        patched = admin_client.patch(
            f"/api/forms/{fid}",
            json={
                "fields": [
                    {
                        "key": "squirrel_color",
                        "section": "Vote",
                        "label": "Favorite squirrel?",
                        "type": "radio",
                        "required": True,
                        "options": ["red", "gray", "black"],
                    },
                    {
                        "key": "backup_choice",
                        "section": "Vote",
                        "label": "Second choice?",
                        "type": "select",
                        "required": False,
                        "options": ["fox", "flying"],
                    },
                ]
            },
        )
        assert patched.status_code == 200, patched.text
        p_fields = patched.json()["fields"]
        assert p_fields[0]["options"] == ["red", "gray", "black"]
        assert p_fields[1]["options"] == ["fox", "flying"]

        pub = anon_client.get("/api/forms/public")
        assert pub.status_code == 200
        match = [f for f in pub.json() if f["id"] == fid]
        assert len(match) == 1
        assert match[0]["fields"][0]["options"] == ["red", "gray", "black"]
        assert match[0]["fields"][1]["options"] == ["fox", "flying"]
    finally:
        agree(admin_client, "DELETE", f"/api/forms/{fid}")


class FormsTests(unittest.TestCase):
    def test_forward_emails_validation_and_cap(self):
        from app.modules.communications.forms import FormIn, FormPatch, normalize_forward_emails, parse_and_validate_forward_emails
        from app.sla import SlaRulePatch

        self.assertEqual(
            parse_and_validate_forward_emails("one@example.com, two@example.com, one@example.com"),
            ["one@example.com", "two@example.com"],
        )
        self.assertEqual(
            normalize_forward_emails("one@example.com, two@example.com"),
            "one@example.com, two@example.com",
        )

        for bad in (
            "not-an-email",
            "one@example.com, bad-addr",
            ", ".join(f"u{i}@example.com" for i in range(11)),
        ):
            with self.assertRaises(ValueError):
                parse_and_validate_forward_emails(bad, strict=True)
            with self.assertRaises(ValidationError):
                FormIn(title="Contact", forward_emails=bad)
            with self.assertRaises(ValidationError):
                FormPatch(forward_emails=bad)
            with self.assertRaises(ValidationError):
                SlaRulePatch(escalation_email=bad)

        many = ", ".join([f"u{i}@example.com" for i in range(12)] + ["not-valid"])
        parsed = parse_and_validate_forward_emails(many, strict=False)
        self.assertEqual(len(parsed), 10)
        self.assertNotIn("not-valid", parsed)

    def test_forms_per_field_type_validation_serialization_and_csv_headers(self):
        fields = [
            {"key": "name", "label": "Full Name", "type": "text", "required": True},
            {"key": "prior", "label": "Prior", "type": "yes_no_explain", "required": False},
            {"key": "imp", "label": "Impervious", "type": "impervious_table", "required": False},
        ]
        form_row = row(
            id=1, slug="test-form", title="Test Form", form_kind="general", description="", fields=fields,
            allow_anonymous=True, show_poll_results=False, closes_at=None, is_public=True, sort_order=0,
            created_by=None, created_at=None, updated_at="admin", forward_emails="",
        )
        req = MagicMock()
        city_today = patch.object(definitions, "city_today", return_value=datetime.now(UTC).date())
        city_today.start()
        self.addCleanup(city_today.stop)
        visitor = patch.object(routes, "current_user", return_value=None)
        visitor.start()
        self.addCleanup(visitor.stop)

        # Scalar text field rejects dict payload
        conn1 = _FakeConn([[form_row]])

        @contextmanager
        def _ctx1():
            yield conn1

        with (
            patch.object(answering, "pool", type("_P", (), {"connection": staticmethod(_ctx1)})()),
            self.assertRaises(HTTPException) as ctx_bad_text,
        ):
            routes.submit_public_form(1, FormSubmitIn(responses={"name": {"nested": "bad"}}), req)
        self.assertEqual(ctx_bad_text.exception.status_code, 400)

        # yes_no_explain rejects list payload
        conn2 = _FakeConn([[form_row]])

        @contextmanager
        def _ctx2():
            yield conn2

        with (
            patch.object(answering, "pool", type("_P", (), {"connection": staticmethod(_ctx2)})()),
            self.assertRaises(HTTPException) as ctx_bad_yn,
        ):
            routes.submit_public_form(1, FormSubmitIn(responses={"name": "Alice", "prior": ["not-dict"]}), req)
        self.assertEqual(ctx_bad_yn.exception.status_code, 400)

        # answer_text preserves impervious_table dict
        self.assertEqual(questions.answer_text({"roof": 1200}), '{"roof": 1200}')

        # export_submissions_csv sets nosniff and private, no-store
        now = datetime.now(UTC)
        conn_csv = _FakeConn([
            [row(title="Test Form", fields=fields)],
            [row(
                id=1, submitter_name="Alice", submitter_email="a@example.com", submitter_phone="",
                responses={"name": "Alice", "imp": {"roof": 1200}}, status="new", created_at=now,
            )],
        ])

        @contextmanager
        def _ctx_csv():
            yield conn_csv

        with patch.object(submissions, "pool", type("_P", (), {"connection": staticmethod(_ctx_csv)})()):
            resp = routes.export_submissions_csv(1, {"username": "staff"})
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("cache-control"), "private, no-store")
        self.assertIn('"{""roof"": 1200}"', resp.body.decode("utf-8"))
