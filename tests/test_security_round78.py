"""Regression tests for Round 78 security hardening fixes."""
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


class SecurityRound78Tests(unittest.TestCase):
    def test_permit_self_service_rate_limits_and_message_body_cap(self):
        from app import rate_limit
        from app.permits.models import PermitMessageIn

        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/inspections"), ("/api/permits/inspections", 15, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/messages"), ("/api/permits/messages", 20, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/renew"), ("/api/permits/renew", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/contractors/mine"), ("/api/permits/contractors/mine", 10, 300))
        self.assertEqual(rate_limit.match_rate_limit_rule("PATCH", "/api/permits/contractors/mine"), ("/api/permits/contractors/mine", 10, 300))

        with self.assertRaises(ValidationError):
            PermitMessageIn(body="x" * 20001)

    def test_workflow_caps_renewal_dedup_and_watchers_audit(self):
        wf_src = (ROOT / "api" / "app" / "permits" / "workflow_and_inspections.py").read_text(encoding="utf-8")
        self.assertIn("_MAX_INSPECTIONS_PER_PERMIT", wf_src)
        self.assertIn("_MAX_MESSAGES_PER_PERMIT", wf_src)
        self.assertIn("WHERE renewed_from_id = %s AND status NOT IN ('closed', 'withdrawn', 'expired', 'denied')", wf_src)
        self.assertIn('"permits.watchers_updated"', wf_src)

    def test_contractor_self_patch_demo_mode_email_throttle_and_coi_delete_sync(self):
        from app.permits.imports_and_contractors import update_my_contractor_profile
        from app.permits.models import ContractorSelfPatchIn

        with patch("app.permits.imports_and_contractors.require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
            with self.assertRaises(HTTPException) as ctx:
                update_my_contractor_profile(ContractorSelfPatchIn(), MagicMock(), {"id": 1, "username": "c1", "role": "applicant"})
            self.assertEqual(ctx.exception.status_code, 403)

        imp_src = (ROOT / "api" / "app" / "permits" / "imports_and_contractors.py").read_text(encoding="utf-8")
        self.assertIn("DELETE FROM contractor_documents WHERE contractor_id = %s AND object_key = %s", imp_src)
        self.assertIn("except UniqueViolation as exc:", imp_src)

    def test_no_legacy_three_arg_record_audit_calls_in_permits(self):
        for rel in ("api/app/permits/imports_and_contractors.py", "api/app/permits/fees_and_renewals.py"):
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit":
                    self.assertGreaterEqual(len(node.args), 5, f"Legacy 3-arg record_audit in {rel}:{node.lineno}")
