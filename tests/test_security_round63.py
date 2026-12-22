"""Regression tests for Round 63 security hardening fixes."""
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound63Tests(unittest.TestCase):
    def test_pdf_remediate_rejects_over_500_pages_before_ocr(self):
        from app import pdf_remediate

        writer = PdfWriter()
        for _ in range(501):
            writer.add_blank_page(width=72, height=72)
        buf = io.BytesIO()
        writer.write(buf)

        with patch.object(pdf_remediate, "_apply_ocr_text_layer") as mock_ocr:
            with self.assertRaises(HTTPException) as ctx:
                pdf_remediate.remediate_pdf_bytes(buf.getvalue())
            self.assertEqual(ctx.exception.status_code, 413)
            mock_ocr.assert_not_called()

    def test_rate_limit_rules_cover_pdf_audit_and_tighter_form_submit(self):
        from app import rate_limit

        audit_rule = rate_limit.match_rate_limit_rule("GET", "/api/pdf/audit")
        self.assertEqual(audit_rule, ("/api/pdf/audit", 5, 60))

        form_rule = rate_limit.match_rate_limit_rule("POST", "/api/forms/public/1/submit")
        self.assertEqual(form_rule, ("/api/forms/public/submit", 10, 60))

    def test_directory_email_validation_and_sql_composition(self):
        from app import directory

        with self.assertRaises(ValueError):
            directory.ContactIn(name="Test", email="not-an-email")
        with self.assertRaises(ValueError):
            directory.ResourcePatch(email="bad\x00@example.com")
        with self.assertRaises(ValueError):
            directory.BoardMemberIn(board_name="Planning", email="bad@@example.com")
        with self.assertRaises(ValueError):
            directory.LocationIn(name="Park", email="invalid")

        src = (ROOT / "api" / "app" / "directory.py").read_text(encoding="utf-8")
        self.assertNotIn("RETURNING {_LOC_COLS}", src)

    def test_static_guards_for_round63_fixes(self):
        remediate_src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        records_src = (ROOT / "api" / "app" / "records.py").read_text(encoding="utf-8")
        forms_src = (ROOT / "api" / "app" / "forms.py").read_text(encoding="utf-8")
        pages_src = (ROOT / "api" / "app" / "pages.py").read_text(encoding="utf-8")
        search_src = (ROOT / "api" / "app" / "search.py").read_text(encoding="utf-8")
        link_pages_src = (ROOT / "api" / "app" / "confirm_pages.py").read_text(encoding="utf-8")

        self.assertIn("_PDF_CHECK_SEMAPHORE.acquire(blocking=False)", remediate_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.acquire(blocking=False)", records_src)
        self.assertIn('_validate_optional_iso_date(body.due_date, "due_date")', records_src)
        self.assertIn("check_form_forward_email_rate_limit(form_id)", forms_src)
        self.assertIn("except UniqueViolation:", forms_src)
        self.assertIn("except UniqueViolation:", pages_src)
        self.assertIn("default-src 'none'; frame-ancestors 'none'", search_src)
        self.assertIn("default-src 'none'; style-src 'unsafe-inline'; form-action 'self'", link_pages_src)
        self.assertIn("frame-ancestors 'none'", link_pages_src)
