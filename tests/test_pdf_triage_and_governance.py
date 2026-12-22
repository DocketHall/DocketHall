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

"""Unit tests for PDF triage, archived_exempt auto-revocation, and strict publish policy."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

API_DIR = str(Path(__file__).resolve().parent.parent / "api")
if API_DIR not in sys.path:
    sys.path.insert(0, API_DIR)

from app.pdf_companions import (
    _clean_companion_body_html,
    _render_companion_html_page,
    check_pdf_publish_policy,
    mark_companion_stale_if_changed,
)


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class TestPdfTriageAndGovernance(unittest.TestCase):
    def test_mark_stale_also_revokes_archived_exempt(self):
        conn = MagicMock()
        conn.execute.side_effect = [_FakeResult((1,)), _FakeResult(None)]
        changed = mark_companion_stale_if_changed(conn, "record", 42, "newsha256")
        self.assertTrue(changed)
        self.assertEqual(conn.execute.call_count, 2)
        second_sql = conn.execute.call_args_list[1][0][0]
        self.assertIn("UPDATE pdf_triage_status", second_sql)
        self.assertIn("archived_exempt", second_sql)

    def test_publish_policy_advisory_allows_untagged(self):
        conn = MagicMock()
        conn.execute.return_value = _FakeResult(("advisory", 5, "", None))
        res = check_pdf_publish_policy(conn, {"role": "clerk"}, "record", 1, is_tagged=False)
        self.assertTrue(res["allowed"])

    def test_publish_policy_strict_blocks_non_admin_without_companion_or_exempt(self):
        conn = MagicMock()
        conn.execute.side_effect = [
            _FakeResult(("strict", 5, "admin", None)),
            _FakeResult(None),  # no companion
            _FakeResult(None),  # no triage exempt
        ]
        res = check_pdf_publish_policy(conn, {"role": "clerk"}, "record", 1, is_tagged=False)
        self.assertFalse(res["allowed"])
        self.assertEqual(res["policy"], "strict")

    def test_publish_policy_strict_allows_admin(self):
        conn = MagicMock()
        conn.execute.side_effect = [
            _FakeResult(("strict", 5, "admin", None)),
            _FakeResult(None),  # no companion
            _FakeResult(None),  # no triage exempt
        ]
        res = check_pdf_publish_policy(conn, {"role": "admin"}, "record", 1, is_tagged=False)
        self.assertFalse(res["allowed"])
        self.assertEqual(res["policy"], "strict")

        conn2 = MagicMock()
        conn2.execute.side_effect = [
            _FakeResult(("strict", 5, "admin", None)),
            _FakeResult(None),
            _FakeResult(None),
        ]
        res_override = check_pdf_publish_policy(
            conn2,
            {"role": "admin"},
            "record",
            1,
            is_tagged=False,
            override_reason="Urgent council deadline; companion in progress",
        )
        self.assertTrue(res_override["allowed"])
        self.assertEqual(res_override["reason"], "admin_override")

    def test_publish_policy_strict_allows_approved_companion(self):
        conn = MagicMock()
        conn.execute.side_effect = [
            _FakeResult(("strict", 5, "admin", None)),
            _FakeResult(("approved", "abc")),
        ]
        res = check_pdf_publish_policy(conn, {"role": "clerk"}, "notice", 7, is_tagged=False, source_sha256="abc")
        self.assertTrue(res["allowed"])
        self.assertEqual(res["reason"], "companion_approved")

    def test_publish_policy_strict_allows_archived_exempt_with_reason(self):
        conn = MagicMock()
        conn.execute.side_effect = [
            _FakeResult(("strict", 5, "admin", None)),
            _FakeResult(None),
            _FakeResult(("archived_exempt", "Historical pre-deadline reference", "abc")),
        ]
        res = check_pdf_publish_policy(conn, {"role": "clerk"}, "record", 9, is_tagged=False, source_sha256="abc")
        self.assertTrue(res["allowed"])
        self.assertEqual(res["reason"], "archived_exempt")

    def test_clean_companion_body_html_dedupes_h1_and_builds_lists(self):
        raw = (
            '<article class="accessible-pdf-doc">'
            '<h1>Fall Meeting — Packet</h1>'
            '<section><h2>Page 1</h2>'
            '<p>Agenda:<br />▪<br />Call to Order<br />▪<br />Old Business<br />o<br />Minutes<br />Email<br />:<br />Done</p>'
            '</section></article>'
        )
        cleaned = _clean_companion_body_html(raw, "Fall Meeting — Packet")
        self.assertNotIn("<h1>", cleaned)
        self.assertNotIn("<article", cleaned)
        self.assertIn("<ul>", cleaned)
        self.assertIn("<li>Call to Order", cleaned)
        self.assertIn("<li>Minutes</li>", cleaned)
        self.assertNotIn("Email<br />:", cleaned)

    def test_wrapped_list_continuation_stays_inside_single_list(self):
        raw = (
            "<section><h2>Page 1</h2>"
            "<p>Items:<br />"
            "▪<br />New Business<br />"
            "o<br />2024 dock application review (Ash, Birch, Elm,<br />Dellwood)<br />"
            "o<br />Boat Slip Assignments<br />"
            "▪<br />Adjourn<br />"
            "Board of Directors:<br />Jane Doe - President</p></section>"
        )
        cleaned = _clean_companion_body_html(raw, "Packet")
        self.assertIn("<li>2024 dock application review (Ash, Birch, Elm, Dellwood)</li>", cleaned)
        self.assertNotIn("<p>Dellwood)</p>", cleaned)
        self.assertEqual(cleaned.count("<ul>"), 2)  # 1 outer + 1 nested
        self.assertNotIn("<li>\n<ul>", cleaned)
        self.assertIn("<p>Board of Directors:<br />Jane Doe - President</p>", cleaned)

    def test_orphan_sub_bullet_does_not_create_empty_outer_li(self):
        raw = "<p>o<br />First item<br />o<br />Second item</p>"
        cleaned = _clean_companion_body_html(raw, "Doc")
        self.assertEqual(cleaned.count("<ul>"), 1)
        self.assertIn("<li>First item</li>", cleaned)
        self.assertIn("<li>Second item</li>", cleaned)
        self.assertNotIn("<li>\n<ul>", cleaned)

    def test_render_companion_html_page_wcag_basics_and_sanitization(self):
        page = _render_companion_html_page({
            "language": "en-US",
            "title": "Test Packet",
            "html_content": '<article><h1>Test Packet</h1><section><h2>Page 1</h2><p>Hello<script>alert(1)</script></p></section></article>',
            "source_page_count": 1,
            "used_ocr": True,
            "reviewed_at": "2026-12-20T00:00:00Z",
            "is_archived_exempt": True,
            "archived_label": "Archived reference document",
        })
        self.assertIn('<html lang="en-US">', page)
        self.assertIn('<title>Test Packet</title>', page)
        self.assertIn('href="#companion-content"', page)
        self.assertIn('<main id="companion-content">', page)
        self.assertEqual(page.count("<h1>"), 1)
        self.assertEqual(page.count("<article"), 1)
        self.assertIn("Archived reference document", page)
        self.assertNotIn("<script", page)


if __name__ == "__main__":
    unittest.main()
