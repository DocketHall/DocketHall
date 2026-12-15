"""Regression tests for Round 100 public search & pages security hardening."""
from __future__ import annotations

import ast
import pathlib
import sys
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi import HTTPException

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import pages  # noqa: E402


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


class SecurityRound100Tests(unittest.TestCase):
    def test_global_public_search_checks_codification_ancestor_publication(self):
        search_src = (ROOT / "api" / "app" / "search.py").read_text(encoding="utf-8")
        self.assertIn("WITH RECURSIVE vis AS", search_src)
        self.assertIn("WHERE s.is_published = TRUE AND c.is_published = TRUE AND s.parent_id IS NULL", search_src)
        self.assertIn("NOT (cs.id = ANY(vis.path))", search_src)

    def test_get_public_pages_omits_updated_by(self):
        now = datetime.now(timezone.utc)
        page_row = (1, "about", "About Us", "Summary", "Body", "General", 1, True, "internal_staff", now, now)
        self.assertEqual(pages._row_to_page(page_row)["updated_by"], "internal_staff")
        self.assertNotIn("updated_by", pages._row_to_page(page_row, public_only=True))

        conn = _FakeConn([
            [page_row],
            [],
        ])

        @contextmanager
        def _ctx():
            yield conn

        with patch.object(pages, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()):
            out = pages.get_public_pages(q="")
        self.assertEqual(len(out["pages"]), 1)
        self.assertNotIn("updated_by", out["pages"][0])

    def test_all_pages_record_audit_calls_use_five_arg_signature(self):
        src = (ROOT / "api" / "app" / "pages.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit"
        ]
        self.assertEqual(len(calls), 7)
        for call in calls:
            self.assertGreaterEqual(len(call.args), 5)

    def test_update_page_and_quick_link_reject_whitespace_only_labels(self):
        with (
            patch.object(pages, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_page,
        ):
            pages.update_page(1, pages.PagePatch(title="   "), {"username": "staff"})
        self.assertEqual(ctx_page.exception.status_code, 400)

        with (
            patch.object(pages, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_link,
        ):
            pages.update_quick_link(1, pages.QuickLinkPatch(label="   "), {"username": "staff"})
        self.assertEqual(ctx_link.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
