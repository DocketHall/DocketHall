"""Regression tests for Round 94 codification & notices security hardening."""
from __future__ import annotations

import pathlib
import sys
import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app.codification import routes as codif_routes, url_discovery  # noqa: E402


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


class SecurityRound94Tests(unittest.TestCase):
    def test_section_pdf_and_image_require_published_ancestors(self):
        req = MagicMock()

        conn_pdf = _FakeConn([
            [("1.01", "Child", "body", "", "", "", "", "Ch1", "Chapter 1", 1)],
            [(False,)],  # ancestor unpublished
        ])

        @contextmanager
        def _ctx_pdf():
            yield conn_pdf

        with (
            patch.object(codif_routes, "is_public_card_enabled", return_value=True),
            patch.object(codif_routes, "pool", type("_P", (), {"connection": staticmethod(_ctx_pdf)})()),
            patch.object(codif_routes, "current_user", return_value=None),
            self.assertRaises(HTTPException) as ctx_pdf,
        ):
            codif_routes.get_section_pdf(10, req)
        self.assertEqual(ctx_pdf.exception.status_code, 404)

        conn_img = _FakeConn([
            [(True, True)],
            [(False,)],  # ancestor unpublished
        ])

        @contextmanager
        def _ctx_img():
            yield conn_img

        with (
            patch.object(codif_routes, "is_public_card_enabled", return_value=True),
            patch.object(codif_routes, "current_user", return_value=None),
            patch.object(codif_routes, "pool", type("_P", (), {"connection": staticmethod(_ctx_img)})()),
            self.assertRaises(HTTPException) as ctx_img,
        ):
            codif_routes.serve_section_image(10, "abcdef123456.png", req)
        self.assertEqual(ctx_img.exception.status_code, 404)

    def test_discover_urls_caps_lines_and_filters_private_discovered_links(self):
        html = (
            '<a href="http://127.0.0.1/internal.pdf">Internal</a>'
            '<a href="https://city.example.gov/code.pdf">Public Code</a>'
        )
        many_urls = "\n".join(f"https://city.example.gov/{i}.pdf" for i in range(250))

        def _fake_safe(u: str) -> bool:
            return "127.0.0.1" not in u

        with (
            patch.object(url_discovery, "_is_safe_public_http_url", side_effect=_fake_safe) as safe_spy,
            patch.object(url_discovery, "_fetch_public_html", return_value=("https://city.example.gov/", html)),
        ):
            res = url_discovery._discover_urls_worker(
                url_discovery.DiscoverUrlsIn(page_url="https://city.example.gov/", urls_text=many_urls)
            )

        urls = [it["url"] for it in res["items"]]
        self.assertNotIn("http://127.0.0.1/internal.pdf", urls)
        self.assertIn("https://city.example.gov/code.pdf", urls)
        # 1 (page_url) + 2 (discovered) + 200 (capped urls_text) = 203 checks
        self.assertEqual(safe_spy.call_count, 203)
        self.assertTrue(any("Truncated" in w for w in res["warnings"]))
        self.assertTrue(any("Skipped disallowed discovered URL" in w for w in res["warnings"]))

    def test_codification_mutations_enforce_demo_mode(self):
        req = MagicMock()
        user = {"username": "demo"}
        with patch.object(codif_routes, "require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
            with self.assertRaises(HTTPException) as c1:
                codif_routes.create_chapter(codif_routes.ChapterIn(code_prefix="Ch1", title="General"), user)
            self.assertEqual(c1.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c2:
                codif_routes.update_chapter(1, codif_routes.ChapterPatch(title="General"), user)
            self.assertEqual(c2.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c3:
                codif_routes.create_section(codif_routes.SectionIn(chapter_id=1, section_number="1.01", title="Sec"), req, user)
            self.assertEqual(c3.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c4:
                codif_routes.update_section(1, codif_routes.SectionPatch(title="Sec"), req, user)
            self.assertEqual(c4.exception.status_code, 403)

    def test_notices_audit_calls_use_five_arg_signature(self):
        notices_src = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        self.assertEqual(notices_src.count('"city_notices"'), 5)


if __name__ == "__main__":
    unittest.main()
