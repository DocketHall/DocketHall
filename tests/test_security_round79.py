"""Regression tests for Round 79 security hardening fixes."""
import ast
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound79Tests(unittest.TestCase):
    def test_complaints_gated_by_module_and_permission_in_compliance_and_reports(self):
        comp_src = (ROOT / "api" / "app" / "permits" / "compliance.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(comp_src.count('is_module_enabled("complaints") and has_permission(user, "complaints.manage")'), 2)

        rep_src = (ROOT / "api" / "app" / "permits" / "reports.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(rep_src.count('is_module_enabled("complaints") and has_permission(user, "complaints.manage")'), 2)

    def test_compliance_program_bounds(self):
        from app.permits.models import ComplianceProgramIn, ComplianceProgramPatch

        for kwargs in (
            {"property_address": "1 Main St", "cycle_months": 0},
            {"property_address": "1 Main St", "cycle_months": 601},
            {"property_address": "1 Main St", "unit_count": 0},
            {"property_address": "1 Main St", "unit_count": 100_001},
        ):
            with self.assertRaises(ValidationError):
                ComplianceProgramIn(**kwargs)

        for kwargs in ({"cycle_months": 601}, {"unit_count": 100_001}):
            with self.assertRaises(ValidationError):
                ComplianceProgramPatch(**kwargs)

    def test_bulk_reminders_require_not_demo_mode_and_cooldown(self):
        from app.permits.compliance import send_compliance_program_reminders, send_contractor_renewal_reminders

        for fn in (send_contractor_renewal_reminders, send_compliance_program_reminders):
            with patch("app.permits.compliance.require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
                with self.assertRaises(HTTPException) as ctx:
                    fn(MagicMock(), {"username": "admin", "role": "admin"})
                self.assertEqual(ctx.exception.status_code, 403)

        comp_src = (ROOT / "api" / "app" / "permits" / "compliance.py").read_text(encoding="utf-8")
        self.assertIn("permits_contractor_reminders", comp_src)
        self.assertIn("permits_compliance_reminders", comp_src)

    def test_compliance_record_audit_structured_and_reports_csv_headers(self):
        tree = ast.parse((ROOT / "api" / "app" / "permits" / "compliance.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit":
                self.assertGreaterEqual(len(node.args), 5, f"Legacy 3-arg record_audit at line {node.lineno}")

        rep_src = (ROOT / "api" / "app" / "permits" / "reports.py").read_text(encoding="utf-8")
        self.assertEqual(rep_src.count('"X-Content-Type-Options": "nosniff"'), 4)
        self.assertEqual(rep_src.count('"Cache-Control": "private, no-store"'), 4)
