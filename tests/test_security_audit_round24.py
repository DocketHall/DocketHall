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

"""Regression tests for Round 24 security hardening and CI static security guard additions."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import importlib.util
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
API_DIR = ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401
    import pydantic  # noqa: F401

    HAS_API_DEPS = True
except ImportError:
    HAS_API_DEPS = False


def _load_security_guard():
    spec = importlib.util.spec_from_file_location("security_guard", ROOT / "scripts" / "security_guard.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestRound24StaticHardening(unittest.TestCase):
    def test_sse_providers_and_routes_hardening(self):
        providers_src = (ROOT / "api" / "app" / "ai_assistant" / "providers.py").read_text(encoding="utf-8")
        self.assertIn("_MAX_SSE_LINE_BYTES", providers_src)
        self.assertIn("_MAX_SSE_TOTAL_BYTES", providers_src)
        self.assertIn("readline_fn(_MAX_SSE_LINE_BYTES + 1)", providers_src)
        self.assertNotIn("for raw_line in resp:", providers_src)

        routes_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("_PUBLIC_AI_STREAM_SEM = threading.Semaphore(", routes_src)
        self.assertIn("_STAFF_AI_STREAM_SEM = threading.Semaphore(", routes_src)
        self.assertIn("queue.Queue(maxsize=_MAX_SSE_QUEUE_ITEMS)", routes_src)
        self.assertIn("cancel_ev = threading.Event()", routes_src)
        self.assertIn("cancel_ev.set()", routes_src)

    def test_request_id_storage_key_pdf_ocr_and_webhook_hardening(self):
        main_src = (ROOT / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn("_SAFE_REQUEST_ID_RE = re.compile(", main_src)
        self.assertIn("req_id = _resolve_request_id(request.headers.get(\"x-request-id\"))", main_src)

        storage_src = (ROOT / "api" / "app" / "backup" / "storage_admin.py").read_text(encoding="utf-8")
        self.assertIn('or "\\\\" in clean', storage_src)
        self.assertIn('or "//" in clean', storage_src)
        self.assertIn("ord(c) < 32 or ord(c) == 127", storage_src)

        pdf_src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("_PDF_OCR_SEMAPHORE = threading.Semaphore(", pdf_src)
        self.assertGreaterEqual(pdf_src.count("_PDF_OCR_SEMAPHORE.acquire(blocking=False)"), 2)
        self.assertGreaterEqual(pdf_src.count("_PDF_OCR_SEMAPHORE.release()"), 2)

        util_src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn("X-Webhook-Signature", util_src)
        self.assertIn("X-Webhook-Timestamp", util_src)
        self.assertIn("allow_static_webhook_secret", util_src)

    def test_frontend_uses_safe_http_url(self):
        chrome = (ROOT / "web" / "src" / "core" / "PublicChrome.jsx").read_text(encoding="utf-8")
        help_docs = (ROOT / "web" / "src" / "core" / "HelpDocsPage.jsx").read_text(encoding="utf-8")
        self.assertIn("safeHttpUrl", chrome)
        self.assertNotIn("/^https?:\\/\\//i.test", chrome)
        self.assertIn("safeHttpUrl(lm[2])", help_docs)

    def test_security_guard_passes_on_repository(self):
        sg = _load_security_guard()
        self.assertEqual(sg.main(), 0)

    def test_security_guard_catches_round24_regression_patterns(self):
        sg = _load_security_guard()
        with tempfile.TemporaryDirectory(dir=ROOT / "api" / "app") as tmpdir:
            bad_py = Path(tmpdir) / "bad_sample.py"
            bad_py.write_text(
                "import urllib.request\n"
                "from fastapi import Form\n"
                "def upload(title: str = Form('')):\n"
                "    with urllib.request.urlopen('https://example.com') as resp:\n"
                "        for line in resp:\n"
                "            pass\n",
                encoding="utf-8",
            )
            findings = sg.check_file(bad_py)
            joined = "\n".join(findings)
            self.assertIn("unbounded Form(...) string", joined)
            self.assertIn("unbounded `for ... in resp:`", joined)

        with tempfile.TemporaryDirectory(dir=ROOT / "web" / "src") as tmpdir:
            bad_jsx = Path(tmpdir) / "BadComponent.jsx"
            bad_jsx.write_text(
                "export function C({ url }) { return /^https?:\\/\\//i.test(url) ? <a href={url}>x</a> : null; }\n",
                encoding="utf-8",
            )
            findings = sg.check_frontend_file(bad_jsx)
            self.assertTrue(any("safeHttpUrl" in f for f in findings))


@unittest.skipUnless(HAS_API_DEPS, "API dependencies (fastapi/psycopg/pydantic) not installed in host Python")
class TestRound24RuntimeHardening(unittest.TestCase):
    def test_iter_sse_json_parses_valid_events(self):
        from app.ai_assistant.providers import _iter_sse_json

        raw = b'data: {"text":"hello"}\n\ndata: [DONE]\n\n'
        events = list(_iter_sse_json(io.BytesIO(raw)))
        self.assertEqual(events, [{"text": "hello"}])

    def test_iter_sse_json_rejects_oversized_line(self):
        from app.ai_assistant import providers

        big_line = b"data: " + (b"x" * (providers._MAX_SSE_LINE_BYTES + 16)) + b"\n\n"
        with self.assertRaises(ValueError):
            list(providers._iter_sse_json(io.BytesIO(big_line)))

    def test_iter_sse_json_rejects_oversized_total_stream(self):
        from app.ai_assistant import providers

        chunk = b'data: {"a":"' + (b"b" * 100) + b'"}\n\n'
        stream = io.BytesIO(chunk * 10)
        with mock.patch.object(providers, "_MAX_SSE_TOTAL_BYTES", 256):
            with self.assertRaises(ValueError):
                list(providers._iter_sse_json(stream))

    def test_sse_ai_stream_enforces_concurrency_limit(self):
        from fastapi import HTTPException
        from app.ai_assistant import routes

        zero_sem = threading.Semaphore(0)
        with mock.patch.object(routes, "_PUBLIC_AI_STREAM_SEM", zero_sem):
            with self.assertRaises(HTTPException) as ctx:
                routes._sse_ai_stream("hello", [], {"username": "public"}, None, public_mode=True)
            self.assertEqual(ctx.exception.status_code, 429)

        with mock.patch.object(routes, "_STAFF_AI_STREAM_SEM", zero_sem):
            with self.assertRaises(HTTPException) as ctx:
                routes._sse_ai_stream("hello", [], {"username": "staff"}, None, public_mode=False)
            self.assertEqual(ctx.exception.status_code, 429)

    def test_ai_pydantic_models_enforce_bounds(self):
        from pydantic import ValidationError
        from app.ai_assistant.routes import AiConfigIn, AiPendingActionIn, PermitEvaluateIn

        with self.assertRaises(ValidationError):
            AiConfigIn(model="m" * 101)
        with self.assertRaises(ValidationError):
            AiConfigIn(external_search_urls=[f"https://example{i}.com" for i in range(21)])
        with self.assertRaises(ValidationError):
            AiPendingActionIn(tool="t" * 101)
        with self.assertRaises(ValidationError):
            PermitEvaluateIn(check_type="completeness" + ("x" * 30))

    def test_resolve_request_id_accepts_safe_values_and_rejects_unsafe(self):
        from app.main import _resolve_request_id

        self.assertEqual(_resolve_request_id("req-123_abc.456"), "req-123_abc.456")
        max_valid = "A" * 64
        self.assertEqual(_resolve_request_id(max_valid), max_valid)

        for bad in ("", "   ", "a" * 65, "bad\r\nheader", "bad value", "<script>", "id/with/slash"):
            resolved = _resolve_request_id(bad)
            self.assertEqual(len(resolved), 12)
            self.assertRegex(resolved, r"^[0-9a-f]{12}$")

    def test_validate_tenant_key_rejects_backslash_double_slash_and_control_chars(self):
        from fastapi import HTTPException
        from app.backup.storage_admin import _validate_tenant_key

        with mock.patch("app.backup.storage_admin.get_current_tenant_slug", return_value="default"):
            self.assertEqual(_validate_tenant_key("agendas/2026/packet.pdf"), "agendas/2026/packet.pdf")
            for bad in (
                "",
                "agendas\\secret.pdf",
                "agendas//packet.pdf",
                "agendas/foo\x00bar.pdf",
                "agendas/foo\nbar.pdf",
                "agendas/foo\x7fbar.pdf",
                "agendas/../secrets.pdf",
            ):
                with self.assertRaises(HTTPException) as ctx:
                    _validate_tenant_key(bad)
                self.assertEqual(ctx.exception.status_code, 400, f"Expected 400 for key {bad!r}")

    def test_pdf_ocr_endpoints_enforce_concurrency_cap(self):
        from fastapi import HTTPException
        from app import pdf_remediate

        class _FakeUpload:
            filename = "scan.pdf"

            async def read(self, n=-1):
                return b"%PDF-1.4\n%%EOF"

        zero_sem = threading.Semaphore(0)
        with mock.patch.object(pdf_remediate, "_PDF_OCR_SEMAPHORE", zero_sem):
            with self.assertRaises(HTTPException) as ctx1:
                asyncio.run(pdf_remediate.remediate_uploaded_pdf(file=_FakeUpload(), _={"username": "staff"}))
            self.assertEqual(ctx1.exception.status_code, 429)

            with self.assertRaises(HTTPException) as ctx2:
                asyncio.run(pdf_remediate.convert_uploaded_pdf_to_html(file=_FakeUpload(), _={"username": "staff"}))
            self.assertEqual(ctx2.exception.status_code, 429)

    def test_custom_webhook_requires_hmac_by_default_and_supports_opt_in_static(self):
        from fastapi import HTTPException
        from app import utilities

        secret = "test-mail-secret-123"
        body = json.dumps({"job_id": "", "status": "delivered"}).encode("utf-8")

        class _FakeRequest:
            def __init__(self, headers: dict[str, str], payload: bytes):
                self.headers = headers
                self._payload = payload

            async def stream(self):
                yield self._payload

        class _FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with (
            mock.patch.object(utilities.pool, "connection", return_value=_FakeConn()),
            mock.patch.object(utilities, "_load_print_mail_runtime", return_value=(True, "custom_webhook", "k", {"webhook_secret": secret})),
        ):
            req_static = _FakeRequest({"X-Webhook-Secret": secret}, body)
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(utilities.print_mail_webhook(req_static))
            self.assertEqual(ctx.exception.status_code, 401)

            ts = str(int(time.time()))
            sig = hmac.new(secret.encode("utf-8"), f"{ts}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
            req_hmac = _FakeRequest({"X-Webhook-Signature": sig, "X-Webhook-Timestamp": ts}, body)
            res = asyncio.run(utilities.print_mail_webhook(req_hmac))
            self.assertTrue(res["ok"])

            old_ts = str(int(time.time()) - 600)
            old_sig = hmac.new(secret.encode("utf-8"), f"{old_ts}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
            req_old = _FakeRequest({"X-Webhook-Signature": old_sig, "X-Webhook-Timestamp": old_ts}, body)
            with self.assertRaises(HTTPException) as ctx_old:
                asyncio.run(utilities.print_mail_webhook(req_old))
            self.assertEqual(ctx_old.exception.status_code, 401)

        with (
            mock.patch.object(utilities.pool, "connection", return_value=_FakeConn()),
            mock.patch.object(
                utilities,
                "_load_print_mail_runtime",
                return_value=(True, "custom_webhook", "k", {"webhook_secret": secret, "allow_static_webhook_secret": True}),
            ),
        ):
            req_static_ok = _FakeRequest({"X-Webhook-Secret": secret}, body)
            res_ok = asyncio.run(utilities.print_mail_webhook(req_static_ok))
            self.assertTrue(res_ok["ok"])

    def test_pdf_remediate_uses_threadpool_and_safe_url_blocks_ctrl_chars(self):
        src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("await run_in_threadpool(", src)

        safe_url_src = (ROOT / "web" / "src" / "core" / "safeUrl.js").read_text(encoding="utf-8")
        self.assertIn("hasControlChars", safe_url_src)

    def test_ai_config_external_search_urls_elements_bounded(self):
        ai_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("list[Annotated[str, Field(max_length=500)]]", ai_src)


if __name__ == "__main__":
    unittest.main()
