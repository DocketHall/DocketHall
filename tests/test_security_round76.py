"""Regression tests for Round 76 security hardening fixes."""
import base64
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from PIL import Image as PILImage
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound76Tests(unittest.TestCase):
    def test_esc_escapes_quotes_preventing_html_attribute_breakout(self):
        from app.agenda_pdf.doc_renderers import _esc

        payload = 'photo" style="position:fixed" data-x=\'1\''
        escaped = _esc(payload)
        self.assertNotIn('"', escaped)
        self.assertNotIn("'", escaped)
        self.assertIn("&quot;", escaped)
        self.assertIn("&#x27;", escaped)

    def test_pdf_endpoints_require_staff_permission_not_denylist(self):
        from app import auth

        dep = auth.require_permission("agendas.manage", "settings.manage")
        for role in ("council_member", "non_admin_staff", "applicant", "read_only", "future_role"):
            user = {"username": "u1", "role": role, "permissions": auth.effective_permissions(role)}
            with patch("app.auth.current_user", return_value=user):
                with self.assertRaises(HTTPException) as ctx:
                    dep(MagicMock())
                self.assertEqual(ctx.exception.status_code, 403, f"Role {role} should be rejected")

        for role in ("admin", "admin_staff"):
            user = {"username": "staff1", "role": role, "permissions": auth.effective_permissions(role)}
            with patch("app.auth.current_user", return_value=user):
                res = dep(MagicMock())
                self.assertEqual(res["role"], role)

        for rel in ("api/app/pdf_check.py", "api/app/pdf_remediate.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn('user.get("role") in ("applicant", "read_only")', src)
            self.assertIn('require_permission("agendas.manage", "settings.manage")', src)

    def test_per_tenant_concurrency_limiter_isolates_tenants(self):
        from app.pdf_check import _TenantConcurrencyLimiter

        limiter = _TenantConcurrencyLimiter(1)
        self.assertTrue(limiter.acquire("tenant_a"))
        self.assertFalse(limiter.acquire("tenant_a"))
        # Second tenant is unaffected by tenant_a's saturated slot
        self.assertTrue(limiter.acquire("tenant_b"))
        limiter.release("tenant_a")
        limiter.release("tenant_b")
        self.assertTrue(limiter.acquire("tenant_a"))
        limiter.release("tenant_a")

    def test_image_pixel_cap_and_downsampling(self):
        from app.agenda_pdf import doc_renderers

        self.assertLessEqual(PILImage.MAX_IMAGE_PIXELS, 40_000_000)

        img = PILImage.new("RGB", (3200, 2400), color=(10, 20, 30))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = doc_renderers._image_bytes_to_png_b64(buf.getvalue())
        out_bytes = base64.b64decode(b64)
        with PILImage.open(io.BytesIO(out_bytes)) as out_im:
            self.assertLessEqual(out_im.width, 2000)
            self.assertLessEqual(out_im.height, 2000)

    def test_malformed_and_encrypted_pdfs_return_400(self):
        from app import pdf_remediate

        corrupt_pdf = b"%PDF-1.7\n%corrupt-body-not-valid"
        with self.assertRaises(HTTPException) as ctx1:
            pdf_remediate.remediate_pdf_bytes(corrupt_pdf)
        self.assertEqual(ctx1.exception.status_code, 400)
        self.assertIn("Unable to parse PDF", ctx1.exception.detail)

        with self.assertRaises(HTTPException) as ctx2:
            pdf_remediate.pdf_to_accessible_html(corrupt_pdf)
        self.assertEqual(ctx2.exception.status_code, 400)
        self.assertIn("Unable to parse PDF", ctx2.exception.detail)

        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        writer.encrypt("secret")
        enc_buf = io.BytesIO()
        writer.write(enc_buf)
        with self.assertRaises(HTTPException) as ctx3:
            pdf_remediate.pdf_to_accessible_html(enc_buf.getvalue())
        self.assertEqual(ctx3.exception.status_code, 400)
        self.assertIn("Encrypted", ctx3.exception.detail)

    def test_minutes_qr_url_resolves_tenant_domain_in_multitenant_mode(self):
        from app.agenda_pdf.packet_and_minutes import _resolve_minutes_base_url
        from app.tenancy import tenant_context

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
                    self.assertEqual(_resolve_minutes_base_url(), "https://oakridge.gov")

                mock_conn.execute.return_value.fetchone.return_value = ("",)
                with patch("app.tenancy.raw_connection", return_value=mock_conn):
                    self.assertEqual(_resolve_minutes_base_url(), "https://oak-ridge.example.com")

    def test_remediate_stored_pdf_checks_remaining_references_before_deleting_old_key(self):
        src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("SELECT 1 FROM {} WHERE ltrim({}, '/') = %s LIMIT 1", src)
        self.assertIn("should_delete_old = remaining_ref is None", src)
        self.assertIn("if should_delete_old:", src)
