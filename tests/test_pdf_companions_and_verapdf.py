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

"""Unit tests for veraPDF validation parsing/fallback and accessible HTML companions."""
import json
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from app.pdf_companions import html_to_plain_text, sanitize_accessible_html
from app.pdf_verapdf import parse_verapdf_json, validate_pdf_with_verapdf


class VeraPdfTests(unittest.TestCase):
    def test_parse_verapdf_json_compliant(self) -> None:
        raw = json.dumps({
            "report": {
                "jobs": [{
                    "validationResult": [{
                        "compliant": True,
                        "profileName": "PDF/UA-1",
                        "details": {"failedRules": 0, "failedChecks": 0, "ruleSummaries": []},
                    }],
                }],
            },
        })
        res = parse_verapdf_json(raw)
        self.assertTrue(res["available"])
        self.assertTrue(res["compliant"])
        self.assertEqual(res["failed_rules"], 0)
        self.assertEqual(res["issues"], [])

    def test_parse_verapdf_json_with_failures(self) -> None:
        raw = json.dumps({
            "report": {
                "jobs": [{
                    "validationResult": [{
                        "compliant": False,
                        "profileName": "PDF/UA-1",
                        "details": {
                            "failedRules": 1,
                            "failedChecks": 3,
                            "ruleSummaries": [{
                                "status": "failed",
                                "specification": "ISO 14289-1",
                                "clause": "7.1",
                                "testNumber": 1,
                                "description": "Missing PDF/UA metadata",
                                "failedChecks": 3,
                            }],
                        },
                    }],
                }],
            },
        })
        res = parse_verapdf_json(raw)
        self.assertFalse(res["compliant"])
        self.assertEqual(res["failed_rules"], 1)
        self.assertEqual(res["failed_checks"], 3)
        self.assertEqual(len(res["issues"]), 1)
        self.assertIn("7.1.1", res["issues"][0]["rule"])

    def test_validate_pdf_reports_unavailable_without_binary(self) -> None:
        with patch("app.pdf_verapdf.find_verapdf_binary", return_value=None):
            res = validate_pdf_with_verapdf(b"%PDF-1.4\n%%EOF")
        self.assertFalse(res["available"])
        self.assertIsNone(res["compliant"])
        self.assertIn("veraPDF is not installed", res["message"])


class AccessibleCompanionsHelperTests(unittest.TestCase):
    def test_sanitize_strips_script_and_preserves_semantics(self) -> None:
        dirty = '<article><h1>Minutes</h1><script>alert(1)</script><p onclick="x()">Approved.</p></article>'
        clean = sanitize_accessible_html(dirty)
        self.assertNotIn("<script", clean)
        self.assertNotIn("onclick", clean)
        self.assertIn("<h1>Minutes</h1>", clean)
        self.assertIn("<p>Approved.</p>", clean)
        self.assertEqual(html_to_plain_text(clean), "Minutes Approved.")

    def test_list_public_companions_filters_visibility_and_rejects_bad_type(self) -> None:
        from fastapi import HTTPException, Response
        from app.pdf_companions import list_public_companions

        class _FakeCursor:
            def __init__(self, rows):
                self._rows = rows

            def fetchall(self):
                return self._rows

        class _FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, sql, params=None):
                return _FakeCursor([
                    ("agenda_packet", 10, "Visible Packet", "approved", "alongside"),
                    ("agenda_packet", 11, "Hidden Draft Packet", "approved", "alongside"),
                ])

        class _FakePool:
            def connection(self):
                return _FakeConn()

        resp = Response()
        with patch("app.pdf_companions.pool", _FakePool()), patch(
            "app.pdf_companions._is_parent_publicly_visible",
            side_effect=lambda _conn, _st, sid: sid == 10,
        ):
            out = list_public_companions(resp, source_type="agenda_packet")
        self.assertEqual(
            out,
            {
                "items": [{
                    "source_type": "agenda_packet",
                    "source_id": 10,
                    "title": "Visible Packet",
                    "web_only": False,
                    "url": "/api/pdf/public/companions/agenda_packet/10",
                }],
                "updating": [],
            },
        )
        self.assertEqual(resp.headers.get("Cache-Control"), "public, max-age=30")

        with self.assertRaises(HTTPException) as ctx:
            list_public_companions(Response(), source_type="invalid_type")
        self.assertEqual(ctx.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
