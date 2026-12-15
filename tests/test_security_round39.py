# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 39 security regression tests (static/AST + behavioral unit tests)."""

from __future__ import annotations

import ast
import asyncio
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


class TestRound39BrandingAndAiDemoMode(unittest.TestCase):
    """Finding 1: Site-wide branding/preferences routes and AI tools enforce demo mode."""

    def test_preferences_mutations_call_require_not_demo_mode(self):
        src, tree = _parse_file("agendas/preferences.py")
        for fn_name in (
            "update_general_preferences",
            "update_home_text",
            "upload_preferences_logo",
            "upload_preferences_hero",
            "delete_preferences_hero",
            "update_preferences",
        ):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src, f"{fn_name} missing require_not_demo_mode")

    def test_ai_branding_alert_and_attachment_tools_check_is_demo_mode(self):
        cms_src = (APP_ROOT / "ai_assistant" / "exec_agendas_cms.py").read_text(encoding="utf-8")
        ops_src = (APP_ROOT / "ai_assistant" / "exec_ops_permits.py").read_text(encoding="utf-8")

        for tool_name, marker, src in (
            ("add_agenda_item_attachment", "def add_agenda_item_attachment_tool(", cms_src),
            ("update_urgent_alert", 'if name == "update_urgent_alert":', cms_src),
            ("update_branding", 'if name == "update_branding":', ops_src),
        ):
            idx = src.find(marker)
            self.assertNotEqual(idx, -1, f"Missing AI handler {tool_name}")
            block = src[idx : idx + 350]
            self.assertIn("is_demo_mode()", block, f"AI handler {tool_name} missing is_demo_mode() guard")

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_demo_mode_blocks_branding_preferences_and_ai_tools(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app.agendas import preferences
        from app.ai_assistant.exec_agendas_cms import add_agenda_item_attachment_tool, execute_agendas_cms_tool
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool

        fake_file = MagicMock()
        fake_file.read = AsyncMock(side_effect=AssertionError("Upload bytes must not be read in demo mode"))

        class _BoomConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB must not be queried in demo mode")

        with patch("app.auth.is_demo_mode", return_value=True):
            with self.assertRaises(HTTPException) as c1:
                preferences.update_general_preferences(preferences.GeneralPreferencesIn(), {"username": "demo"})
            self.assertEqual(c1.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c2:
                preferences.update_home_text(home_heading="Defaced")
            self.assertEqual(c2.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c3:
                asyncio.run(preferences.upload_preferences_logo(fake_file, {"username": "demo"}))
            self.assertEqual(c3.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c4:
                asyncio.run(preferences.upload_preferences_hero(fake_file, {"username": "demo"}))
            self.assertEqual(c4.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c5:
                preferences.delete_preferences_hero({"username": "demo"})
            self.assertEqual(c5.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c6:
                preferences.update_preferences(
                    preferences.AgendaPreferencesIn(bodies=["City Council"], sections=["New Business"], categories=[]),
                    {"username": "demo"},
                )
            self.assertEqual(c6.exception.status_code, 403)

            res_alert, card_alert = execute_agendas_cms_tool(
                _BoomConn(),
                "update_urgent_alert",
                {"enabled": True, "message": "Phishing alert"},
                {"id": 1, "username": "demo", "role": "admin"},
                "demo",
            )
            self.assertFalse(res_alert["ok"])
            self.assertIn("demo mode", res_alert["error"].lower())
            self.assertIsNone(card_alert)

            res_attach, card_attach = add_agenda_item_attachment_tool(
                {"agenda_id": 1, "title": "Note", "content": "Body"},
                {"id": 1, "username": "demo", "role": "admin"},
            )
            self.assertFalse(res_attach["ok"])
            self.assertIn("demo mode", res_attach["error"].lower())
            self.assertIsNone(card_attach)

            res_brand, card_brand = execute_ops_permits_tool(
                _BoomConn(),
                "update_branding",
                {"city_title": "Defaced City"},
                {"id": 1, "username": "demo", "role": "admin"},
                "demo",
            )
            self.assertFalse(res_brand["ok"])
            self.assertIn("demo mode", res_brand["error"].lower())
            self.assertIsNone(card_brand)


class TestRound39UploadDemoModeGuards(unittest.TestCase):
    """Finding 2: Authenticated object-storage upload endpoints enforce require_not_demo_mode."""

    def test_upload_handlers_call_require_not_demo_mode(self):
        targets = [
            ("agendas/backlog.py", "upload_backlog_document"),
            ("agendas/council_submissions.py", "upload_council_submission_document"),
            ("agendas/item_documents.py", "upload_document"),
            ("agendas/item_documents.py", "create_text_document"),
            ("agendas/packets_and_comments.py", "_upload_standalone_agenda_pdf"),
            ("permits/documents.py", "upload_permit_document"),
            ("permits/documents.py", "upload_historical_survey"),
            ("permits/imports_and_contractors.py", "_store_contractor_coi_doc"),
            ("notices.py", "upload_notice_attachment"),
            ("complaints/enforcement.py", "upload_complaint_document"),
            ("codification/routes.py", "upload_section_image"),
        ]
        for rel_path, fn_name in targets:
            src, tree = _parse_file(rel_path)
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src, f"{rel_path}:{fn_name} missing require_not_demo_mode")

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_demo_mode_blocks_all_patched_upload_endpoints(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi import HTTPException
        from app import notices
        from app.agendas import (
            backlog,
            council_submissions,
            item_documents,
            packets_and_comments,
        )
        from app.agendas.models import TextDocIn
        from app.codification import routes as codification_routes
        from app.complaints import enforcement as complaints_enforcement
        from app.permits import documents as permit_documents
        from app.permits import imports_and_contractors

        fake_file = MagicMock()
        fake_file.filename = "sample.pdf"
        fake_file.read = AsyncMock(side_effect=AssertionError("Upload bytes must not be read in demo mode"))
        fake_file.file = MagicMock()
        fake_file.file.read.side_effect = AssertionError("Upload bytes must not be read in demo mode")
        fake_req = MagicMock()
        demo_user = {"id": 1, "username": "demo", "role": "admin"}

        with patch("app.auth.is_demo_mode", return_value=True):
            async_calls = [
                backlog.upload_backlog_document(1, fake_file, "Doc", demo_user),
                council_submissions.upload_council_submission_document(1, fake_file, "Doc", demo_user),
                item_documents.upload_document(1, 1, fake_file, "Doc", demo_user),
                permit_documents.upload_permit_document(1, fake_req, fake_file, "Other", "Doc", None, 1, demo_user),
                permit_documents.upload_historical_survey(1, fake_file, "boundary", "", "", "", demo_user),
                imports_and_contractors.upload_contractor_coi(1, fake_file, True, demo_user),
                imports_and_contractors.upload_contractor_document(1, fake_file, "COI", True, demo_user),
                notices.upload_notice_attachment(1, fake_file, demo_user),
                complaints_enforcement.upload_complaint_document(1, fake_req, fake_file, "evidence", "", False, ""),
                codification_routes.upload_section_image(1, fake_file, demo_user),
            ]
            for coro in async_calls:
                with self.assertRaises(HTTPException) as ctx:
                    asyncio.run(coro)
                self.assertEqual(ctx.exception.status_code, 403)

            sync_calls = [
                lambda: item_documents.create_text_document(1, 1, TextDocIn(title="Memo", content="Body"), demo_user),
                lambda: packets_and_comments.upload_existing_agenda_packet_pdf(1, fake_file, demo_user),
                lambda: packets_and_comments.upload_existing_minutes_pdf(1, fake_file, demo_user),
            ]
            for fn in sync_calls:
                with self.assertRaises(HTTPException) as ctx:
                    fn()
                self.assertEqual(ctx.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
