# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 38 security regression tests (static/AST + behavioral unit tests)."""

from __future__ import annotations

import ast
import asyncio
import inspect
import os
import pathlib
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ROOT = REPO_ROOT / "api" / "app"
API_ROOT = REPO_ROOT / "api"


def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))


def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")


try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401

    _HAS_API_DEPS = True
except ImportError:
    _HAS_API_DEPS = False


class TestRound38NoDependsRequireNotDemoMode(unittest.TestCase):
    """Finding 1: Never pass require_not_demo_mode directly to Depends(...)."""

    def test_no_depends_require_not_demo_mode_anywhere_in_app(self):
        offenders: list[str] = []
        for py_file in sorted(APP_ROOT.rglob("*.py")):
            src = py_file.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = node.func
                    is_depends = (isinstance(fn, ast.Name) and fn.id == "Depends") or (
                        isinstance(fn, ast.Attribute) and fn.attr == "Depends"
                    )
                    if is_depends and node.args:
                        arg0 = node.args[0]
                        if (isinstance(arg0, ast.Name) and arg0.id == "require_not_demo_mode") or (
                            isinstance(arg0, ast.Attribute) and arg0.attr == "require_not_demo_mode"
                        ):
                            offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}")
        self.assertEqual(offenders, [], f"Found Depends(require_not_demo_mode) at: {offenders}")

    def test_webhooks_and_pdf_remediate_call_require_not_demo_mode_directly(self):
        wh_src, wh_tree = _parse_file("webhooks.py")
        for fn_name in ("create_webhook", "update_webhook", "delete_webhook", "test_webhook"):
            fn_src = ast.get_source_segment(wh_src, _find_func(wh_tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src)

        pr_src, pr_tree = _parse_file("pdf_remediate.py")
        fn_src = ast.get_source_segment(pr_src, _find_func(pr_tree, "remediate_stored_pdf")) or ""
        self.assertIn("require_not_demo_mode(", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_signatures_do_not_expose_action_or_demo_param(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app import pdf_remediate, webhooks

        for fn in (
            webhooks.create_webhook,
            webhooks.update_webhook,
            webhooks.delete_webhook,
            webhooks.test_webhook,
            pdf_remediate.remediate_stored_pdf,
        ):
            params = inspect.signature(fn).parameters
            self.assertNotIn("_demo", params)
            self.assertNotIn("action", params)


class TestRound38PdfAuditModuleEnablement(unittest.TestCase):
    """Finding 2: PDF audit, HTML conversion, and stored-PDF remediation enforce module enablement."""

    def test_pdf_remediate_checks_is_module_enabled(self):
        src, tree = _parse_file("pdf_remediate.py")
        collect_src = ast.get_source_segment(src, _find_func(tree, "_collect_audit_targets")) or ""
        resolve_src = ast.get_source_segment(src, _find_func(tree, "_resolve_single_target")) or ""
        self.assertIn("is_module_enabled(", collect_src)
        self.assertIn("is_module_enabled(", resolve_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_pdf_audit_skips_disabled_modules_and_resolve_returns_404(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app import pdf_remediate

        executed_sql: list[str] = []

        class _FakeConn:
            def transaction(self):
                from contextlib import nullcontext
                return nullcontext()

            def execute(self, q, params=()):
                s = str(q)
                executed_sql.append(s)
                res = MagicMock()
                if "FROM repository_files" in s:
                    res.fetchall.return_value = [(7, "records/file.pdf", "Record PDF", "file.pdf")]
                else:
                    res.fetchall.return_value = [(1, "agendas/doc.pdf", "Agenda Doc", "doc.pdf")]
                return res

        def _only_records(mod_id: str) -> bool:
            return mod_id == "records"

        with (
            patch.object(pdf_remediate, "is_module_enabled", side_effect=_only_records),
            patch.object(pdf_remediate, "get_current_tenant_slug", return_value="default"),
        ):
            targets = pdf_remediate._collect_audit_targets(_FakeConn())
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["source_type"], "record")
        self.assertTrue(all("FROM agenda_documents" not in q and "FROM city_notices" not in q for q in executed_sql))

        class _BoomConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB must not be queried for disabled module")

        with patch.object(pdf_remediate, "is_module_enabled", return_value=False):
            with self.assertRaises(HTTPException) as ctx:
                pdf_remediate._resolve_single_target(_BoomConn(), "agenda_document", 1)
            self.assertEqual(ctx.exception.status_code, 404)
            self.assertIn("disabled", ctx.exception.detail.lower())


class TestRound38PublicCalendarAgendasGate(unittest.TestCase):
    """Finding 3: Public calendar & ICS export hide agendas when Agendas module/card is disabled."""

    def test_calendar_mod_gates_agendas_on_public_card(self):
        src, tree = _parse_file("calendar_mod.py")
        pub_src = ast.get_source_segment(src, _find_func(tree, "get_public_calendar")) or ""
        ics_src = ast.get_source_segment(src, _find_func(tree, "download_event_ics")) or ""
        self.assertIn('is_public_card_enabled("agendas")', pub_src)
        self.assertIn('is_public_card_enabled("agendas")', ics_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_public_calendar_and_ics_omit_agendas_when_disabled(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app import calendar_mod

        executed_sql: list[str] = []

        class _FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, q, params=()):
                s = q.as_string(None) if hasattr(q, "as_string") else str(q)
                executed_sql.append(s)
                res = MagicMock()
                res.fetchall.return_value = []
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _FakeConn()

        with (
            patch.object(calendar_mod, "pool", fake_pool),
            patch.object(calendar_mod, "is_public_card_enabled", return_value=False),
        ):
            data = calendar_mod.get_public_calendar(month="2026-12")
        self.assertEqual(data["items"], [])
        self.assertFalse(any("FROM agendas" in q for q in executed_sql))

        def _boom(*args, **kwargs):
            raise AssertionError("DB must not be queried for disabled agendas in ICS export")

        with (
            patch.object(calendar_mod.pool, "connection", side_effect=_boom),
            patch.object(calendar_mod, "is_public_card_enabled", return_value=False),
        ):
            with self.assertRaises(HTTPException) as ctx:
                calendar_mod.download_event_ics(kind="meeting", item_id=1)
            self.assertEqual(ctx.exception.status_code, 404)


class TestRound38DemoModeUploadsAndAsyncPdfCheck(unittest.TestCase):
    """Finding 4: Demo-mode guards on blog image uploads & PDF OCR routes + threadpool PDF check."""

    def test_blog_uploads_and_pdf_ocr_routes_call_require_not_demo_mode(self):
        blog_src, blog_tree = _parse_file("blog/routes.py")
        for fn_name in ("upload_category_image", "upload_post_image"):
            fn_src = ast.get_source_segment(blog_src, _find_func(blog_tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src)

        pr_src, pr_tree = _parse_file("pdf_remediate.py")
        for fn_name in ("remediate_uploaded_pdf", "convert_uploaded_pdf_to_html"):
            fn_src = ast.get_source_segment(pr_src, _find_func(pr_tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src)

        pc_src, pc_tree = _parse_file("pdf_check.py")
        check_src = ast.get_source_segment(pc_src, _find_func(pc_tree, "check_uploaded_pdf")) or ""
        self.assertIn("run_in_threadpool(", check_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE", check_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_demo_mode_blocks_blog_uploads_and_pdf_ocr_and_pdf_check_offloads(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app import pdf_check, pdf_remediate
        from app.blog import routes as blog_routes

        fake_file = MagicMock()
        fake_file.filename = "sample.pdf"
        fake_file.read = AsyncMock(return_value=b"%PDF-1.4\n%%EOF")

        with patch("app.auth.is_demo_mode", return_value=True):
            with self.assertRaises(HTTPException) as c1:
                asyncio.run(blog_routes.upload_category_image(1, fake_file, {"username": "demo"}))
            self.assertEqual(c1.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c2:
                asyncio.run(blog_routes.upload_post_image(1, fake_file, {"username": "demo"}))
            self.assertEqual(c2.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c3:
                asyncio.run(pdf_remediate.remediate_uploaded_pdf(fake_file, "", "en-US", True, {"username": "demo"}))
            self.assertEqual(c3.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c4:
                asyncio.run(pdf_remediate.convert_uploaded_pdf_to_html(fake_file, "", {"username": "demo"}))
            self.assertEqual(c4.exception.status_code, 403)

        # Verify check_uploaded_pdf offloads via run_in_threadpool
        mock_threadpool = AsyncMock(return_value={"score": 100, "compliant": True})
        with patch.object(pdf_check, "run_in_threadpool", mock_threadpool):
            res = asyncio.run(pdf_check.check_uploaded_pdf(fake_file, {"username": "staff"}))
        self.assertEqual(res["score"], 100)
        mock_threadpool.assert_awaited_once()
        self.assertIs(mock_threadpool.call_args.args[0], pdf_check.check_pdf_compliance)

        # Verify concurrency cap returns 429 when semaphore is exhausted
        exhausted = MagicMock()
        exhausted.acquire.return_value = False
        with patch.object(pdf_check, "_PDF_CHECK_SEMAPHORE", exhausted):
            with self.assertRaises(HTTPException) as c5:
                asyncio.run(pdf_check.check_uploaded_pdf(fake_file, {"username": "staff"}))
            self.assertEqual(c5.exception.status_code, 429)


class TestRound38ObservabilityAlertCacheBound(unittest.TestCase):
    """Finding 5: _LAST_ALERT_AT in observability.py must stay bounded."""

    def test_last_alert_at_respects_max_keys_cap(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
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


if __name__ == "__main__":
    unittest.main()
