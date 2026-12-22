"""Regression tests for Round 93 records & forms security hardening."""
from __future__ import annotations

import pathlib
import sys
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from pydantic import ValidationError

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import forms, records  # noqa: E402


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


class SecurityRound93Tests(unittest.TestCase):
    def test_renewal_notice_days_bounded_and_hydrate_handles_overflow(self):
        with self.assertRaises(ValidationError):
            records.RecordCreateIn(title="Contract", renewal_notice_days=5000000)
        with self.assertRaises(ValidationError):
            records.RecordPatchIn(renewal_notice_days=5000000)

        now = datetime.now(timezone.utc)
        conn = _FakeConn([[]])  # repository_files query
        rows = [(
            1, "REC-1", "Resolution", "Overflow Row", "", "", "2026-12-31",
            999999999, "active", "", "", False, "admin", now, now, False,
        )]
        out = records._hydrate_records(conn, rows)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["expiry_flag"], "")

    def test_records_write_endpoints_enforce_demo_mode(self):
        req = MagicMock()
        user = {"username": "demo"}
        with patch.object(records, "require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
            with self.assertRaises(HTTPException) as c1:
                records.create_record(records.RecordCreateIn(title="T"), req, user)
            self.assertEqual(c1.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c2:
                records.update_record(1, records.RecordPatchIn(title="T"), user)
            self.assertEqual(c2.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c3:
                records.update_foia_request(1, records.FoiaRequestPatch(status="in_review"), user)
            self.assertEqual(c3.exception.status_code, 403)

    def test_six_record_audit_calls_use_five_arg_signature(self):
        rec_src = (ROOT / "api" / "app" / "records.py").read_text(encoding="utf-8")
        self.assertIn('record_audit(user["username"], "records.foia_upload", "public_records_requests",', rec_src)
        self.assertIn('record_audit(user["username"], "records.foia_update", "public_records_requests",', rec_src)
        self.assertIn('record_audit(user["username"], "records.foia_delete", "public_records_requests",', rec_src)

        forms_src = (ROOT / "api" / "app" / "forms.py").read_text(encoding="utf-8")
        self.assertIn('record_audit(user["username"], "form.create", "city_forms",', forms_src)
        self.assertIn('record_audit(user["username"], "form.update", "city_forms",', forms_src)
        self.assertIn('record_audit(user["username"], "form.delete", "city_forms",', forms_src)

    def test_forms_per_field_type_validation_serialization_and_csv_headers(self):
        fields = [
            {"key": "name", "label": "Full Name", "type": "text", "required": True},
            {"key": "prior", "label": "Prior", "type": "yes_no_explain", "required": False},
            {"key": "imp", "label": "Impervious", "type": "impervious_table", "required": False},
        ]
        form_row = (1, "test-form", "Test Form", "general", "", fields, True, False, None, True, 0, None, None, "admin", "")
        req = MagicMock()
        city_today = patch.object(forms, "city_today", return_value=datetime.now(timezone.utc).date())
        city_today.start()
        self.addCleanup(city_today.stop)
        visitor = patch.object(forms, "current_user", return_value=None)
        visitor.start()
        self.addCleanup(visitor.stop)

        # Scalar text field rejects dict payload
        conn1 = _FakeConn([[form_row]])

        @contextmanager
        def _ctx1():
            yield conn1

        with (
            patch.object(forms, "pool", type("_P", (), {"connection": staticmethod(_ctx1)})()),
            self.assertRaises(HTTPException) as ctx_bad_text,
        ):
            forms.submit_public_form(1, forms.FormSubmitIn(responses={"name": {"nested": "bad"}}), req)
        self.assertEqual(ctx_bad_text.exception.status_code, 400)

        # yes_no_explain rejects list payload
        conn2 = _FakeConn([[form_row]])

        @contextmanager
        def _ctx2():
            yield conn2

        with (
            patch.object(forms, "pool", type("_P", (), {"connection": staticmethod(_ctx2)})()),
            self.assertRaises(HTTPException) as ctx_bad_yn,
        ):
            forms.submit_public_form(1, forms.FormSubmitIn(responses={"name": "Alice", "prior": ["not-dict"]}), req)
        self.assertEqual(ctx_bad_yn.exception.status_code, 400)

        # _format_response_value preserves impervious_table dict
        self.assertEqual(forms._format_response_value({"roof": 1200}), '{"roof": 1200}')

        # export_submissions_csv sets nosniff and private, no-store
        now = datetime.now(timezone.utc)
        conn_csv = _FakeConn([
            [("Test Form", fields)],
            [(1, "Alice", "a@example.com", {"name": "Alice", "imp": {"roof": 1200}}, "new", now)],
        ])

        @contextmanager
        def _ctx_csv():
            yield conn_csv

        with patch.object(forms, "pool", type("_P", (), {"connection": staticmethod(_ctx_csv)})()):
            resp = forms.export_submissions_csv(1, {"username": "staff"})
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("cache-control"), "private, no-store")
        self.assertIn('"{""roof"": 1200}"', resp.body.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
