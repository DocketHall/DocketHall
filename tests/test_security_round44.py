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

"""Regression tests for Round 44 security hardening findings."""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))

_HAS_API_DEPS = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("psycopg") is not None
)


def _read(rel_path: str) -> str:
    return (ROOT / rel_path).read_text(encoding="utf-8")


def _get_func_source(rel_path: str, func_name: str) -> str:
    src = _read(rel_path)
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"Function {func_name} not found in {rel_path}")


class TestRound44StaticHardening(unittest.TestCase):
    """Static/AST regression checks that run in any Python environment."""

    def test_ai_permits_tools_enforce_gates_audit_and_feature_flags(self) -> None:
        fn_src = _get_func_source("api/app/ai_assistant/exec_ops_permits.py", "execute_ops_permits_tool")
        # 1) create_permit validates applicant_email and filters active types/uses
        self.assertIn("validate_optional_email", fn_src)
        self.assertIn("FROM permit_types WHERE is_active = TRUE", fn_src)
        self.assertIn("FROM permit_uses WHERE permit_type_id = %s AND is_active = TRUE", fn_src)
        # 2) update_permit_status locks row, checks issuance/closure gates, logs activity & audit
        self.assertIn("FROM permits WHERE UPPER(permit_number) = UPPER(%s) FOR UPDATE", fn_src)
        self.assertIn("as_built_status", fn_src)
        self.assertIn("balance_due_cents", fn_src)
        self.assertIn("unmet_prerequisites", fn_src)
        self.assertIn("_check_contractor_compliance", fn_src)
        self.assertIn("_maybe_trigger_as_built_pending", fn_src)
        self.assertIn("permit_activity_log", fn_src)
        self.assertIn('record_audit(', fn_src)
        # 3) schedule_inspection checks inspections feature flag
        self.assertIn('is_feature_enabled("permits", "inspections")', fn_src)

    def test_permits_cross_module_complaints_queries_gated(self) -> None:
        profile_src = _get_func_source("api/app/permits/compliance.py", "get_property_profile")
        self.assertIn('is_module_enabled("complaints")', profile_src)
        self.assertIn('has_permission(user, "complaints.manage")', profile_src)

        map_src = _get_func_source("api/app/permits/compliance.py", "get_parcels_map")
        self.assertIn('is_module_enabled("complaints")', map_src)
        self.assertIn('has_permission(user, "complaints.manage")', map_src)

        digest_src = _get_func_source("api/app/permits/compliance.py", "run_daily_compliance_digest")
        self.assertIn('include_code_enforcement=is_module_enabled("complaints")', digest_src)

        rep_src = _get_func_source("api/app/permits/reports.py", "_build_operational_report")
        self.assertIn("include_code_enforcement: bool = False", rep_src)
        self.assertIn("if include_code_enforcement:", rep_src)

        for fn_name in ("get_operational_report", "export_operational_report_csv"):
            ep_src = _get_func_source("api/app/permits/reports.py", fn_name)
            self.assertIn('is_module_enabled("complaints")', ep_src)
            self.assertIn('has_permission(user, "complaints.manage")', ep_src)
            self.assertIn("include_code_enforcement=", ep_src)

    def test_agenda_update_item_blocks_non_minutes_edits_on_finalized_agendas(self) -> None:
        fn_src = _get_func_source("api/app/agendas/items.py", "update_item")
        self.assertIn("if not only_minutes:", fn_src)
        self.assertIn("_require_agenda_not_finalized(conn, agenda_id)", fn_src)
        # Must check finalized status before any UPDATE statement
        req_pos = fn_src.index("_require_agenda_not_finalized(conn, agenda_id)")
        upd_pos = fn_src.index("UPDATE agenda_items SET")
        self.assertLess(req_pos, upd_pos)

    def test_bulk_reminder_endpoints_require_not_demo_mode_and_validate_agent_email(self) -> None:
        ctr_src = _get_func_source("api/app/permits/compliance.py", "send_contractor_renewal_reminders")
        self.assertIn("require_not_demo_mode(", ctr_src)

        comp_src = _get_func_source("api/app/permits/compliance.py", "send_compliance_program_reminders")
        self.assertIn("require_not_demo_mode(", comp_src)

        models_src = _read("api/app/permits/models.py")
        self.assertIn("from ..blog_utils import validate_optional_email", models_src)
        tree = ast.parse(models_src)
        validated_classes = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name in ("ComplianceProgramIn", "ComplianceProgramPatch"):
                cls_src = ast.get_source_segment(models_src, node) or ""
                if '@field_validator("local_agent_email")' in cls_src and "validate_optional_email" in cls_src:
                    validated_classes.add(node.name)
        self.assertEqual(validated_classes, {"ComplianceProgramIn", "ComplianceProgramPatch"})

    def test_work_order_completion_locked_and_transition_guarded(self) -> None:
        fn_src = _get_func_source("api/app/complaints/public.py", "update_work_order")
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("SELECT status FROM public_works_orders WHERE id = %s FOR UPDATE", fn_src)
        self.assertIn("newly_completed", fn_src)
        self.assertIn("if newly_completed and row[19]:", fn_src)
        self.assertIn("if newly_completed:", fn_src)
        self.assertIn("if status_changed and", fn_src)

    def test_notice_update_locks_row_for_update_in_transaction(self) -> None:
        fn_src = _get_func_source("api/app/notices.py", "update_notice")
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn(
            "SELECT is_published, scheduled_publish_at FROM city_notices WHERE id = %s FOR UPDATE",
            fn_src,
        )


@unittest.skipUnless(_HAS_API_DEPS, "FastAPI/psycopg not installed in host Python")
class TestRound44Behavioral(unittest.TestCase):
    """Behavioral regression tests executed when API dependencies are available."""

    def test_compliance_program_models_reject_invalid_email(self) -> None:
        from pydantic import ValidationError
        from app.permits.models import ComplianceProgramIn, ComplianceProgramPatch

        with self.assertRaises(ValidationError):
            ComplianceProgramIn(property_address="123 Main St", local_agent_email="bad\r\nBcc:evil@example.com")
        with self.assertRaises(ValidationError):
            ComplianceProgramPatch(local_agent_email="not-an-email")
        ok = ComplianceProgramIn(property_address="123 Main St", local_agent_email="agent@example.com")
        self.assertEqual(ok.local_agent_email, "agent@example.com")

    def test_ai_schedule_inspection_blocked_when_feature_disabled(self) -> None:
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool

        conn = MagicMock()
        with patch("app.ai_assistant.exec_ops_permits.is_feature_enabled", return_value=False):
            res, action = execute_ops_permits_tool(
                conn,
                "schedule_inspection",
                {"permit_number": "PRM-2026-0001", "inspection_type": "Final"},
                {"id": 1, "role": "admin"},
                "admin",
            )
        self.assertFalse(res["ok"])
        self.assertIn("disabled", res["error"].lower())
        self.assertIsNone(action)
        conn.execute.assert_not_called()

    def test_ai_update_permit_status_blocks_unpaid_closure(self) -> None:
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool

        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = (42,)
        fake_permit = {
            "id": 42,
            "permit_number": "PRM-2026-0042",
            "status": "issued",
            "requires_as_built": False,
            "as_built_status": "not_required",
            "fee_summary": {"balance_due_cents": 15000},
        }
        with patch("app.permits.helpers._get_permit_or_404", return_value=fake_permit):
            res, action = execute_ops_permits_tool(
                conn,
                "update_permit_status",
                {"permit_number": "PRM-2026-0042", "status": "closed"},
                {"id": 1, "role": "admin"},
                "admin",
            )
        self.assertFalse(res["ok"])
        self.assertIn("unpaid", res["error"].lower())
        self.assertIsNone(action)

    def test_operational_report_skips_complaints_when_not_included(self) -> None:
        from app.permits.reports import _build_operational_report

        conn = MagicMock()
        conn.execute.return_value.fetchall.return_value = []
        rep = _build_operational_report(conn, include_code_enforcement=False)
        self.assertEqual(rep["code_enforcement"], {"total": 0, "open": 0, "overdue": 0})
        executed_sql = " ".join(str(call.args[0]) for call in conn.execute.call_args_list)
        self.assertNotIn("FROM complaints", executed_sql)


if __name__ == "__main__":
    unittest.main()
