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

"""Regression tests and CI static guard checks for Round 23 security review fixes."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
API_APP = API_ROOT / "app"
SCRIPTS_DIR = ROOT / "scripts"
for p in (API_ROOT, SCRIPTS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    import fastapi  # noqa: F401
    from pydantic import ValidationError  # noqa: F401
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False

try:
    import psycopg  # noqa: F401
    import reportlab  # noqa: F401
    HAS_API_DEPS = HAS_FASTAPI
except ImportError:
    HAS_API_DEPS = False


class SecurityAuditRound23StaticTests(unittest.TestCase):
    def test_ci_security_guard_passes_and_is_wired_in_workflow(self):
        import security_guard

        self.assertEqual(security_guard.main(), 0, "security_guard.main() reported findings")

        ci_yml = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("python scripts/security_guard.py", ci_yml)

    def test_backup_archive_export_and_settings_guards(self):
        src = (API_APP / "backup" / "archive.py").read_text(encoding="utf-8")
        self.assertIn('require_not_demo_mode("Updating backup settings")', src)
        self.assertIn('require_not_demo_mode("Backup export")', src)
        self.assertIn("Depends(require_infra_admin)", src)
        self.assertIn('"X-Content-Type-Options": "nosniff"', src)

    def test_forms_and_sla_validate_forward_and_escalation_emails(self):
        forms_src = (API_APP / "forms.py").read_text(encoding="utf-8")
        self.assertIn("def parse_and_validate_forward_emails(", forms_src)
        self.assertIn("def normalize_forward_emails(", forms_src)
        self.assertIn("_MAX_FORWARD_EMAILS = 10", forms_src)
        self.assertNotIn('if "@" in e', forms_src)

        exec_admin_src = (API_APP / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        self.assertIn("normalize_forward_emails", exec_admin_src)

        sla_src = (API_APP / "sla.py").read_text(encoding="utf-8")
        self.assertIn("parse_and_validate_forward_emails", sla_src)
        self.assertIn("normalize_forward_emails", sla_src)
        self.assertNotIn('if "@" in e', sla_src)

    def test_permit_csv_import_and_pdf_filename_sanitization(self):
        imp_src = (API_APP / "permits" / "imports_and_contractors.py").read_text(encoding="utf-8")
        self.assertIn("_PERMIT_NUMBER_RE", imp_src)

        for rel in (
            "permits/documents.py",
            "permits/fees_and_renewals.py",
            "permits/compliance.py",
            "permits/reports.py",
            "complaints/routes.py",
            "codification/routes.py",
            "utilities.py",
        ):
            src = (API_APP / rel).read_text(encoding="utf-8")
            self.assertIn('"X-Content-Type-Options": "nosniff"', src, f"Missing nosniff in {rel}")

    def test_directory_url_validation_hardened(self):
        src = (API_APP / "directory.py").read_text(encoding="utf-8")
        self.assertIn("urlparse", src)
        self.assertIn("2048", src)
        self.assertIn("%5c", src)

    def test_ai_exec_ops_permits_validates_status_and_module_id(self):
        src = (API_APP / "ai_assistant" / "exec_ops_permits.py").read_text(encoding="utf-8")
        rest_src = (API_APP / "ai_assistant" / "rest_actions.py").read_text(encoding="utf-8")
        self.assertIn("apply_permit_status_change(", rest_src)
        helpers_src = (API_APP / "permits" / "helpers.py").read_text(encoding="utf-8")
        self.assertIn("new_status not in PERMIT_STATUSES", helpers_src)
        self.assertIn("get_all_registered_modules", src)


@unittest.skipUnless(HAS_API_DEPS, "API dependencies (fastapi/psycopg/reportlab) not installed in host Python")
class SecurityAuditRound23RuntimeTests(unittest.TestCase):
    def test_forward_emails_validation_and_cap(self):
        from pydantic import ValidationError
        from app.forms import FormIn, FormPatch, normalize_forward_emails, parse_and_validate_forward_emails
        from app.sla import SlaRulePatch

        self.assertEqual(
            parse_and_validate_forward_emails("one@example.com, two@example.com, one@example.com"),
            ["one@example.com", "two@example.com"],
        )
        self.assertEqual(
            normalize_forward_emails("one@example.com, two@example.com"),
            "one@example.com, two@example.com",
        )

        for bad in (
            "not-an-email",
            "one@example.com, bad-addr",
            ", ".join(f"u{i}@example.com" for i in range(11)),
        ):
            with self.assertRaises(ValueError):
                parse_and_validate_forward_emails(bad, strict=True)
            with self.assertRaises(ValidationError):
                FormIn(title="Contact", forward_emails=bad)
            with self.assertRaises(ValidationError):
                FormPatch(forward_emails=bad)
            with self.assertRaises(ValidationError):
                SlaRulePatch(escalation_email=bad)

        many = ", ".join([f"u{i}@example.com" for i in range(12)] + ["not-valid"])
        parsed = parse_and_validate_forward_emails(many, strict=False)
        self.assertEqual(len(parsed), 10)
        self.assertNotIn("not-valid", parsed)

    def test_directory_clean_optional_url(self):
        from fastapi import HTTPException
        from app.directory import _clean_optional_url

        self.assertEqual(_clean_optional_url(""), "")
        self.assertEqual(_clean_optional_url("https://example.com/info"), "https://example.com/info")
        self.assertEqual(_clean_optional_url("http://example.com"), "http://example.com")

        for bad in (
            "https://",
            "https://example.com/has space",
            "https://example.com/" + "a" * 2050,
        ):
            with self.assertRaises(HTTPException):
                _clean_optional_url(bad)

    def test_bounded_models_and_email_validation(self):
        from pydantic import ValidationError
        from app.auth import DemoLoginIn
        from app.backup.offsite_and_demo import BackupPolicyIn
        from app.calendar_mod import PublicReservationIn
        from app.codification.url_discovery import DiscoverUrlsIn
        from app.my_account import ProfileUpdateIn
        from app.pages import PageIn
        from app.payments.bills import BillingAutomationIn

        with self.assertRaises(ValidationError):
            DemoLoginIn(role="x" * 33)
        with self.assertRaises(ValidationError):
            BillingAutomationIn(flat_fee="1" * 33)
        with self.assertRaises(ValidationError):
            PageIn(title="t" * 251, body="ok")
        with self.assertRaises(ValidationError):
            DiscoverUrlsIn(page_url="https://example.com/" + "a" * 2049)
        with self.assertRaises(ValidationError):
            BackupPolicyIn(s3_bucket="b" * 256)
        with self.assertRaises(ValidationError):
            ProfileUpdateIn(email="e" * 255)

        with self.assertRaises(ValidationError):
            PublicReservationIn(
                facility_id=1,
                requester_name="Jane",
                requester_email="not-an-email",
                event_date="2026-12-20",
            )


if __name__ == "__main__":
    unittest.main()
