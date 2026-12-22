"""Regression tests for Round 77 security hardening fixes."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound77Tests(unittest.TestCase):
    def test_applicant_survey_not_promoted_to_property_surveys_before_approval(self):
        src = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertIn('permit.get("status") in ("approved", "issued", "closed") and permit.get("parcel_verified")', src)
        self.assertIn("if is_survey_doc and can_promote_survey:", src)

    def test_permit_rate_limit_rules_and_caps(self):
        from app import rate_limit

        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits"), ("/api/permits", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/42/submit"), ("/api/permits/submit", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/42/documents"), ("/api/permits/documents", 20, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("GET", "/api/permits/public/catalog"), ("/api/permits/public/catalog", 60, 60))

        routes_src = (ROOT / "api" / "app" / "permits" / "routes.py").read_text(encoding="utf-8")
        docs_src = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertIn("_MAX_DRAFTS_PER_USER", routes_src)
        self.assertIn("_MAX_ACTIVE_PERMITS_PER_USER", routes_src)
        self.assertIn("MAX_DOCS_PER_PERMIT", docs_src)

    def test_update_portal_settings_blocked_in_demo_mode_and_catalog_cached(self):
        from app.permits.routes import PortalSettingsIn, update_portal_settings

        with patch("app.permits.routes.require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
            with self.assertRaises(HTTPException) as ctx:
                update_portal_settings(PortalSettingsIn(), {"username": "admin", "role": "admin"})
            self.assertEqual(ctx.exception.status_code, 403)

        main_src = (ROOT / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"/api/permits/public/catalog"', main_src)

    def test_permit_pdf_qr_resolves_tenant_base_url_and_as_built_status_matches(self):
        from app.tenancy import resolve_tenant_base_url, tenant_context

        env = {
            "APP_BASE_URL": "https://portal.example.com",
            "MULTI_TENANT": "true",
            "TENANT_BASE_DOMAIN": "example.com",
        }
        with patch.dict(os.environ, env, clear=False):
            with tenant_context("oak_ridge", "tenant_oak_ridge"):
                mock_conn = MagicMock()
                mock_conn.__enter__.return_value = mock_conn
                mock_conn.execute.return_value.fetchone.return_value = ("oakridge.gov",)
                with patch("app.tenancy.raw_connection", return_value=mock_conn):
                    self.assertEqual(resolve_tenant_base_url(), "https://oakridge.gov")

                mock_conn.execute.return_value.fetchone.return_value = ("",)
                with patch("app.tenancy.raw_connection", return_value=mock_conn):
                    self.assertEqual(resolve_tenant_base_url(), "https://oak-ridge.example.com")

        docs_src = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertIn("resolve_tenant_base_url()", docs_src)
        self.assertIn('("pending_submission", "revision_requested")', docs_src)
        self.assertNotIn("revisions_required", docs_src)
