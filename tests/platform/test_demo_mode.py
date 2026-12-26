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

"""Demo mode."""

from __future__ import annotations

import asyncio
import inspect
import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from tests.support.paths import REPO

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"


def test_demo_mode_blocks_password_reset_confirm_and_backup_import(admin_client, anon_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")

    reset_res = anon_client.post(
        "/api/password-reset/confirm",
        json={"token": "dummy-token", "new_password": "NewPassword123!"},
    )
    assert reset_res.status_code == 403

    assert anon_client.post("/api/password-reset/check", json={"token": "dummy-token"}).status_code == 403

    imp_res = admin_client.post(
        "/api/backup/import",
        files={"file": ("backup.zip", b"not-a-zip", "application/zip")},
    )
    assert imp_res.status_code == 403


def test_global_nosniff_and_demo_mode_guards(admin_client, anon_client, monkeypatch):
    health = anon_client.get("/api/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"

    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.post("/api/backup/run-retention").status_code == 403
    assert admin_client.post("/api/backup/seed-demo").status_code == 403


class DemoModeTests(unittest.TestCase):
    def test_background_jobs_short_circuit_when_disabled_or_demo(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.communications.notices import publishing as notices_mod
        from app.modules.agendas import publishing
        from app.backup import offsite as backup_mod
        from app.payments import late_fees
        from app.modules.permits import operational_report as comp_mod
        from app.modules.permits import renewals as ren_mod

        def _boom(*args, **kwargs):
            raise AssertionError("DB pool must not be touched when job is gated off")

        with patch.object(notices_mod, "is_module_enabled", return_value=False), patch.object(notices_mod.pool, "connection", side_effect=_boom):
            self.assertEqual(notices_mod.run_scheduled_publishing(), 0)

        with patch.object(publishing, "is_module_enabled", return_value=False), patch.object(publishing.pool, "connection", side_effect=_boom):
            self.assertEqual(publishing.run_scheduled_publishing(), 0)

        with patch.object(comp_mod, "is_module_enabled", return_value=False), patch.object(comp_mod.pool, "connection", side_effect=_boom):
            self.assertEqual(comp_mod.run_daily_compliance_digest(), {"sent": False, "items": 0})

        with patch.object(ren_mod, "is_module_enabled", return_value=False), patch.object(ren_mod.pool, "connection", side_effect=_boom):
            res = ren_mod.run_recurring_renewals()
            self.assertEqual(res["created_bills"], 0)

        with patch.object(late_fees, "is_demo_mode", return_value=True), patch.object(late_fees.pool, "connection", side_effect=_boom):
            self.assertFalse(late_fees.run_daily_late_fees_and_delinquency()["enabled"])

        with patch.object(late_fees, "is_demo_mode", return_value=False), patch.object(late_fees, "is_module_enabled", return_value=False), patch.object(late_fees.pool, "connection", side_effect=_boom):
            self.assertFalse(late_fees.run_daily_late_fees_and_delinquency()["enabled"])

        with patch.object(backup_mod, "is_demo_mode", return_value=True), patch.object(backup_mod.pool, "connection", side_effect=_boom):
            self.assertEqual(backup_mod.run_scheduled_offsite_backup()["reason"], "demo_mode")
            self.assertEqual(backup_mod.run_retention_policies()["reason"], "demo_mode")

    def test_storage_admin_signatures_have_no_action_dependency(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.backup import storage_admin

        for fn in (storage_admin.delete_storage_object, storage_admin.purge_orphaned_storage):
            params = inspect.signature(fn).parameters
            self.assertNotIn("_demo", params)
            self.assertNotIn("action", params)

    def test_signatures_do_not_expose_action_or_demo_param(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app import webhooks
        from app.pdf_accessibility import remediate as pdf_remediate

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

    def test_demo_mode_blocks_blog_uploads_and_pdf_ocr_and_pdf_check_offloads(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.pdf import check as pdf_check
        from app.pdf_accessibility import remediate as pdf_remediate
        from app.modules.communications.blog import routes as blog_routes
        from fastapi import HTTPException

        fake_file = MagicMock()
        fake_file.filename = "sample.pdf"
        fake_file.read = AsyncMock(return_value=b"%PDF-1.4\n%%EOF")

        with patch("app.auth.config.is_demo_mode", return_value=True):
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

    def test_demo_mode_blocks_branding_preferences_and_ai_tools(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.agendas import preferences
        from app.modules.agendas.handlers import add_agenda_item_attachment_tool
        from app.ai_assistant.executor import run_table_tool
        from app.site_settings import general, images
        from fastapi import HTTPException

        fake_file = MagicMock()
        fake_file.read = AsyncMock(side_effect=AssertionError("Upload bytes must not be read in demo mode"))

        class _BoomConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB must not be queried in demo mode")

        with patch("app.auth.config.is_demo_mode", return_value=True):
            with self.assertRaises(HTTPException) as c1:
                general.update_general_preferences(general.GeneralPreferencesIn(), {"username": "demo"})
            self.assertEqual(c1.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c2:
                general.update_home_text(home_heading="Defaced")
            self.assertEqual(c2.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c3:
                asyncio.run(images.upload_preferences_logo(fake_file, {"username": "demo"}))
            self.assertEqual(c3.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c4:
                asyncio.run(images.upload_preferences_hero(fake_file, {"username": "demo"}))
            self.assertEqual(c4.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c5:
                images.delete_preferences_hero({"username": "demo"})
            self.assertEqual(c5.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c6:
                preferences.update_preferences(
                    preferences.AgendaPreferencesIn(bodies=["City Council"], sections=["New Business"], categories=[]),
                    {"username": "demo"},
                )
            self.assertEqual(c6.exception.status_code, 403)

            res_alert, card_alert = run_table_tool(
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

            res_brand, card_brand = run_table_tool(
                _BoomConn(),
                "update_branding",
                {"city_title": "Defaced City"},
                {"id": 1, "username": "demo", "role": "admin"},
                "demo",
            )
            self.assertFalse(res_brand["ok"])
            self.assertIn("demo mode", res_brand["error"].lower())
            self.assertIsNone(card_brand)

    def test_demo_mode_blocks_all_patched_upload_endpoints(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.communications.notices import routes as notice_routes
        from app.modules.agendas import (
            backlog,
            item_documents,
            submission_documents,
            uploaded_pdfs,
        )
        from app.modules.agendas.models import TextDocIn
        from app.modules.codification import routes as codification_routes
        from app.modules.complaints import enforcement as complaints_enforcement
        from app.modules.permits import documents as permit_documents
        from app.modules.permits import contractor_document_routes, surveys as permit_surveys
        from fastapi import HTTPException

        fake_file = MagicMock()
        fake_file.filename = "sample.pdf"
        fake_file.read = AsyncMock(side_effect=AssertionError("Upload bytes must not be read in demo mode"))
        fake_file.file = MagicMock()
        fake_file.file.read.side_effect = AssertionError("Upload bytes must not be read in demo mode")
        fake_req = MagicMock()
        demo_user = {"id": 1, "username": "demo", "role": "admin"}

        with patch("app.auth.config.is_demo_mode", return_value=True):
            async_calls = [
                backlog.upload_backlog_document(1, fake_file, "Doc", demo_user),
                submission_documents.upload_council_submission_document(1, fake_file, "Doc", demo_user),
                item_documents.upload_document(1, 1, fake_file, "Doc", demo_user),
                permit_documents.upload_permit_document(1, fake_req, fake_file, "Other", "Doc", None, 1, demo_user),
                permit_surveys.upload_historical_survey(1, fake_file, "boundary", "", "", "", demo_user),
                contractor_document_routes.upload_contractor_coi(1, fake_file, True, demo_user),
                contractor_document_routes.upload_contractor_document(1, fake_file, "COI", True, demo_user),
                notice_routes.upload_notice_attachment(1, fake_file, demo_user),
                complaints_enforcement.upload_complaint_document(1, fake_req, fake_file, "evidence", "", False, ""),
                codification_routes.upload_section_image(1, fake_file, demo_user),
            ]
            for coro in async_calls:
                with self.assertRaises(HTTPException) as ctx:
                    asyncio.run(coro)
                self.assertEqual(ctx.exception.status_code, 403)

            sync_calls = [
                lambda: item_documents.create_text_document(1, 1, TextDocIn(title="Memo", content="Body"), demo_user),
                lambda: uploaded_pdfs.upload_existing_agenda_packet_pdf(1, fake_file, demo_user),
                lambda: uploaded_pdfs.upload_existing_minutes_pdf(1, fake_file, demo_user),
            ]
            for fn in sync_calls:
                with self.assertRaises(HTTPException) as ctx:
                    fn()
                self.assertEqual(ctx.exception.status_code, 403)

    def test_demo_mode_blocks_uploads_registration_and_scheduled_jobs(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.communications.notices import publishing as notices, routes as notice_routes
        from app.modules.permits import operational_report
        from app.modules.permits import documents as pdocs, surveys
        from app.modules.permits import contractor_document_routes as contractor_docs, contractor_self_routes as ic
        from app.modules.agendas import publishing
        from fastapi import HTTPException

        user = {"id": 1, "username": "demo", "role": "admin", "permissions": ["*"]}
        fake_file = MagicMock()

        with patch("app.auth.config.is_demo_mode", return_value=True):
            # Upload & self-registration endpoints raise 403
            with self.assertRaises(HTTPException) as c1:
                asyncio.run(notice_routes.upload_notice_attachment(1, fake_file, user))
            self.assertEqual(c1.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c2:
                asyncio.run(pdocs.upload_permit_document(1, MagicMock(), fake_file, "Other", "", None, 1, user))
            self.assertEqual(c2.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c3:
                asyncio.run(surveys.upload_historical_survey(1, fake_file, "boundary", "", "", "", user))
            self.assertEqual(c3.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c4:
                ic.self_register_contractor(
                    ic.ContractorSelfRegisterIn(license_number="LIC-1", business_name="Acme"),
                    MagicMock(),
                    user,
                )
            self.assertEqual(c4.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c5:
                asyncio.run(contractor_docs.upload_contractor_coi(1, fake_file, True, user))
            self.assertEqual(c5.exception.status_code, 403)

            with self.assertRaises(HTTPException) as c6:
                asyncio.run(contractor_docs.upload_contractor_document(1, fake_file, "Bond", True, user))
            self.assertEqual(c6.exception.status_code, 403)

        # Scheduled background jobs no-op without touching DB when is_demo_mode() is True
        boom_pool = MagicMock()
        boom_pool.connection.side_effect = AssertionError("DB must not be queried in demo mode")
        with (
            patch.object(notices, "is_demo_mode", return_value=True),
            patch.object(notices, "pool", boom_pool),
            patch.object(publishing, "is_demo_mode", return_value=True),
            patch.object(publishing, "pool", boom_pool),
            patch.object(operational_report, "is_demo_mode", return_value=True),
            patch.object(operational_report, "pool", boom_pool),
        ):
            self.assertEqual(notices.run_scheduled_publishing(), 0)
            self.assertEqual(publishing.run_scheduled_publishing(), 0)
            self.assertEqual(operational_report.run_daily_compliance_digest(), {"sent": False, "items": 0})

    def test_daily_jobs_short_circuit_in_demo_mode(self):
        from app import background

        with patch.dict(os.environ, {"DEMO_MODE": "true"}), patch.object(background, "advisory_lock") as mock_lock:
            background.run_daily_jobs_for_all_tenants()
            mock_lock.assert_not_called()

    def test_ai_tool_access_blocks_demo_tools_centrally(self):
        from app.ai_assistant.catalog import all_tools, allowed_tools_for_user, check_tool_access

        admin = {"username": "admin", "role": "admin", "permissions": ["*"]}
        with patch.dict(os.environ, {"DEMO_MODE": "true"}), patch(
            "app.ai_assistant.catalog.is_module_enabled", return_value=True
        ):
            closed = {t.name for t in all_tools() if t.closed_in_demo}
            self.assertIn("update_branding", closed)
            for tool_name in closed:
                denied = check_tool_access(tool_name, admin)
                self.assertIsNotNone(denied, f"{tool_name} should be blocked in Demo Mode")
            allowed_names = {t["name"] for t in allowed_tools_for_user(admin)}
            self.assertTrue(allowed_names.isdisjoint(closed))

    def test_demo_infra_middleware_blocks_admin_mutations(self):
        import asyncio

        from app import main
        from starlette.requests import Request

        async def _call(path: str, method: str = "POST"):
            scope = {
                "type": "http",
                "method": method,
                "path": path,
                "headers": [],
                "query_string": b"",
            }
            req = Request(scope)

            async def _next(_req):
                from starlette.responses import JSONResponse
                return JSONResponse({"ok": True})

            return await main.demo_mode_infra_guard_middleware(req, _next)

        with patch.dict(os.environ, {"DEMO_MODE": "true"}):
            for prefix in ("/api/users", "/api/branding/logo", "/api/integrations/email", "/api/backup/import"):
                resp = asyncio.run(_call(prefix, "POST"))
                self.assertEqual(resp.status_code, 403, f"Expected 403 for {prefix}")
            get_resp = asyncio.run(_call("/api/users", "GET"))
            self.assertEqual(get_resp.status_code, 200)
