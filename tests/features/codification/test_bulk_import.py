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

"""Bulk import."""

from __future__ import annotations

import asyncio
import io
import unittest
import zipfile
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

from app.modules.codification import bulk_actions, bulk_import, bulk_workers, url_discovery
from fastapi import HTTPException
from pydantic import ValidationError
from tests.support.rows import row


class _FakeResult:
    def __init__(self, rows=None, rowcount=0):
        self._rows = list(rows or [])
        self.rowcount = rowcount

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
            return _FakeResult(self._responses.pop(0), rowcount=1)
        return _FakeResult([], rowcount=1)

    @contextmanager
    def transaction(self):
        yield


def test_codification_url_discovery_uses_shared_opener(monkeypatch):
    from app.other_sites import external_search
    from app.modules.codification import url_discovery

    called = {}

    class FakeResp:
        def __init__(self, url: str, payload: bytes):
            self._url = url
            self._buf = io.BytesIO(payload)

        def geturl(self):
            return self._url

        def read(self, n: int = -1):
            return self._buf.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    def fake_urlopen(req, *, timeout=10, max_redirects=3, **_kw):
        url = getattr(req, "full_url", str(req))
        called["url"] = url
        called["max_redirects"] = max_redirects
        return FakeResp(url, b"ok")

    target = "https://city.dockethall.test/code.pdf"
    monkeypatch.setattr(external_search, "ssrf_safe_urlopen", fake_urlopen)
    monkeypatch.setattr(
        external_search,
        "resolve_public_url",
        lambda raw, *, resolve_dns=True: (raw, "93.184.216.34") if raw.startswith("https://") else (_ for _ in ()).throw(ValueError("bad")),
    )
    final_url, raw = url_discovery._open_public_url(target, max_bytes=1024, timeout=5)
    assert final_url == target
    assert raw == b"ok"
    assert called["url"] == target
    assert called["max_redirects"] == 3
    assert url_discovery.is_safe_public_http_url("ftp://city.dockethall.test/code.pdf") is False


class BulkImportTests(unittest.TestCase):
    def setUp(self):
        try:
            from app.modules import codification  # noqa: F401
        except ImportError:
            self.skipTest("API dependencies (fastapi/psycopg) not installed")

    def test_extract_pdf_links_from_html(self):
        from app.modules.codification.url_discovery import extract_pdf_links_from_html

        html = """
        <html>
          <head><title>City of Example — City Code</title></head>
          <body>
            <a href="/uploads/Section-101-Series-Adoption-of-Code.pdf">Adoption of Code</a>
            <a href="uploads/Section-102-Rules-of-Construction.pdf?v=2">Rules of Construction</a>
            <a href="/uploads/Section-101-Series-Adoption-of-Code.pdf#page=2">Duplicate Link</a>
            <a href="/about-us">About Us</a>
            <a href="mailto:clerk@example.gov">Email Clerk</a>
          </body>
        </html>
        """
        title, items = extract_pdf_links_from_html(html, "https://cityofexample.gov/code/")
        self.assertEqual(title, "City of Example — City Code")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["url"], "https://cityofexample.gov/uploads/Section-101-Series-Adoption-of-Code.pdf")
        self.assertEqual(items[0]["section_number"], "101")
        self.assertEqual(items[0]["chapter_prefix"], "1XX")
        self.assertEqual(items[1]["url"], "https://cityofexample.gov/code/uploads/Section-102-Rules-of-Construction.pdf?v=2")
        self.assertEqual(items[1]["section_number"], "102")

    def test_unpack_pdf_zip_filters_safely(self):
        from app.modules.codification.url_discovery import unpack_pdf_zip

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("__MACOSX/._Section-101.pdf", b"%PDF-1.4\njunk")
            zf.writestr("code/Section-101-Adoption.pdf", b"%PDF-1.4\nvalid-pdf-1")
            zf.writestr("code/notes.txt", b"ignored text file")
            zf.writestr("code/spoofed.pdf", b"NOT A REAL PDF")

        warnings: list[str] = []
        entries = unpack_pdf_zip(buf.getvalue(), "city_code.zip", warnings)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0][0], "Section-101-Adoption.pdf")
        self.assertTrue(entries[0][1].startswith(b"%PDF-1.4"))
        self.assertTrue(any("not a valid PDF" in w for w in warnings))

    def test_is_safe_public_http_url_blocks_internal_targets(self):
        from app.modules.codification.url_discovery import is_safe_public_http_url

        self.assertFalse(is_safe_public_http_url("http://127.0.0.1/code.pdf"))
        self.assertFalse(is_safe_public_http_url("http://localhost:8080/api/health"))
        self.assertFalse(is_safe_public_http_url("http://169.254.169.254/latest/meta-data/"))
        self.assertFalse(is_safe_public_http_url("http://10.0.0.5/secret.pdf"))
        self.assertFalse(is_safe_public_http_url("file:///etc/passwd"))
        self.assertTrue(is_safe_public_http_url("https://8.8.8.8/code.pdf"))


class BulkImport2Tests(unittest.TestCase):
    def test_discover_urls_caps_lines_and_filters_private_discovered_links(self):
        html = (
            '<a href="http://127.0.0.1/internal.pdf">Internal</a>'
            '<a href="https://city.example.gov/code.pdf">Public Code</a>'
        )
        many_urls = "\n".join(f"https://city.example.gov/{i}.pdf" for i in range(250))

        def _fake_safe(u: str) -> bool:
            return "127.0.0.1" not in u

        with (
            patch.object(url_discovery, "is_safe_public_http_url", side_effect=_fake_safe) as safe_spy,
            patch.object(url_discovery, "_fetch_public_html", return_value=("https://city.example.gov/", html)),
        ):
            res = url_discovery._discover_urls_worker(
                url_discovery.DiscoverUrlsIn(page_url="https://city.example.gov/", urls_text=many_urls)
            )

        urls = [it["url"] for it in res["items"]]
        self.assertNotIn("http://127.0.0.1/internal.pdf", urls)
        self.assertIn("https://city.example.gov/code.pdf", urls)
        self.assertEqual(len(urls), 201)
        # The page itself, then each of the two websites once
        self.assertEqual(safe_spy.call_count, 3)
        self.assertTrue(any("Truncated" in w for w in res["warnings"]))
        self.assertTrue(any("Skipped disallowed discovered URL" in w for w in res["warnings"]))

    def _links_to_many_websites(self, count: int, seconds: float = 30):
        html = "".join(f'<a href="https://site{n}.example.gov/code.pdf">Code</a>' for n in range(count))
        page = "https://city.example.gov/"
        with (
            patch.object(url_discovery, "is_safe_public_http_url", return_value=True) as looked_up,
            patch.object(url_discovery, "_fetch_public_html", return_value=(page, html)),
            patch.object(url_discovery, "_MAX_LOOKUP_SECONDS", seconds),
        ):
            res = url_discovery._discover_urls_worker(url_discovery.DiscoverUrlsIn(page_url=page))
        return res, looked_up.call_count - 1

    def test_only_the_links_that_are_shown_are_looked_up(self):
        res, lookups = self._links_to_many_websites(2000)
        self.assertEqual((len(res["items"]), lookups), (500, 500))
        self.assertIn("Showing the first 500 of 2000 PDF links", res["warnings"])

    def test_looking_up_links_stops_when_it_takes_too_long(self):
        res, lookups = self._links_to_many_websites(20, seconds=0)
        self.assertEqual((res["items"], lookups), ([], 0))
        self.assertTrue(any("Skipped 20 links" in w for w in res["warnings"]))

    def test_import_code_pdfs_rejects_oversized_cumulative_upload_during_read(self):
        up1 = MagicMock(filename="a.pdf")
        up1.read = AsyncMock(return_value=b"%PDF-" + b"a" * (bulk_import.MAX_ZIP_UNCOMPRESSED_BYTES // 2 + 100))
        up2 = MagicMock(filename="b.pdf")
        up2.read = AsyncMock(return_value=b"%PDF-" + b"b" * (bulk_import.MAX_ZIP_UNCOMPRESSED_BYTES // 2 + 100))

        with (
            patch.object(bulk_import, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx,
        ):
            asyncio.run(bulk_import.import_code_pdfs(files=[up1, up2], commit=False, failing_pdfs_reason="", user={"username": "admin"}))
        self.assertEqual(ctx.exception.status_code, 413)

    def test_bulk_section_delete_cleans_inline_section_images(self):
        conn = _FakeConn([
            [row(id=10), row(id=11)],               # target_ids
            [row(id=10, object_key="k10.pdf"), row(id=11, object_key="")],  # del_rows
            [],                                     # DELETE FROM code_sections
        ])

        @contextmanager
        def _ctx():
            yield conn

        removed = []
        with (
            patch.object(bulk_actions, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
            patch.object(bulk_actions, "ask_to_change_many"),
            patch.object(bulk_actions, "record_audit"),
            patch.object(bulk_actions, "remove_unused_files", side_effect=removed.extend),
            patch.object(bulk_actions, "collect_section_image_keys", return_value=["codification/images/11/abc.png"]) as col_mock,
        ):
            res = bulk_actions._bulk_section_action_worker(
                bulk_actions.BulkSectionActionIn(section_ids=[10], action="delete"),
                {"username": "admin"},
            )
        col_mock.assert_called_once_with([10, 11])
        self.assertEqual(removed, ["k10.pdf", "codification/images/11/abc.png"])
        self.assertEqual(res["affected"], 1)

    def test_bulk_import_linked_pdfs_enforces_batch_limit(self):
        with self.assertRaises(ValidationError):
            bulk_workers.BulkImportLinkedIn(limit=51)

        conn = _FakeConn([[]])

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(bulk_workers, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
            patch.object(bulk_workers, "record_event"),
        ):
            bulk_workers._run_bulk_linked_worker(bulk_workers.BulkImportLinkedIn(limit=25, offset=10), {"username": "admin"})
        q, p = conn.executed[0]
        self.assertIn("LIMIT %s OFFSET %s", str(q))
        self.assertEqual(p, (25, 10))
