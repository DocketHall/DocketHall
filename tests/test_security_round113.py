# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.

"""Regression tests for Round 113 security hardening fixes."""

import ast
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPLIANCE_PY = REPO_ROOT / "api" / "app" / "permits" / "compliance.py"
SLA_PY = REPO_ROOT / "api" / "app" / "sla.py"
WORKFLOW_PY = REPO_ROOT / "api" / "app" / "permits" / "workflow_and_inspections.py"
REPORTS_PY = REPO_ROOT / "api" / "app" / "permits" / "reports.py"
ROUTES_PY = REPO_ROOT / "api" / "app" / "permits" / "routes.py"


def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")


class TestSecurityRound113(unittest.TestCase):
    def test_trigger_daily_digest_gates_code_enforcement_and_rate_limits(self):
        fn = _func_source(COMPLIANCE_PY, "trigger_daily_digest")
        self.assertIn("require_not_demo_mode", fn)
        self.assertIn('rate_limiter.check("permits_daily_digest"', fn)
        self.assertIn('has_permission(user, "complaints.manage")', fn)
        self.assertIn("include_code_enforcement=can_ce", fn)

        runner = _func_source(COMPLIANCE_PY, "run_daily_compliance_digest")
        self.assertIn("include_code_enforcement: bool | None = None", runner)
        self.assertIn("_build_operational_report(conn, include_code_enforcement=include_code_enforcement)", runner)

    def test_trigger_sla_digest_rate_limits(self):
        fn = _func_source(SLA_PY, "trigger_sla_digest")
        self.assertIn("require_not_demo_mode", fn)
        self.assertIn('rate_limiter.check("sla_escalation_digest"', fn)
        self.assertIn("status_code=429", fn)

    def test_add_inspection_checks_inspection_cap_and_locks_permit(self):
        fn = _func_source(WORKFLOW_PY, "add_inspection")
        self.assertIn("SELECT id FROM permits WHERE id = %s FOR UPDATE", fn)
        self.assertIn("_MAX_INSPECTIONS_PER_PERMIT", fn)
        self.assertNotIn("permit_messages", fn)
        self.assertNotIn("_MAX_MESSAGES_PER_PERMIT", fn)

    def test_post_permit_message_locks_permit_before_count(self):
        fn = _func_source(WORKFLOW_PY, "post_permit_message")
        self.assertIn("SELECT id FROM permits WHERE id = %s FOR UPDATE", fn)
        self.assertLess(
            fn.index("SELECT id FROM permits WHERE id = %s FOR UPDATE"),
            fn.index("SELECT COUNT(*) FROM permit_messages WHERE permit_id = %s"),
        )

    def test_doli_csv_filename_uses_resolved_target_year(self):
        fn = _func_source(REPORTS_PY, "export_doli_report_csv")
        self.assertIn("inspector-fee-report-{target_year}-{q_suffix}.csv", fn)
        self.assertNotIn("inspector-fee-report-{year}-{q_suffix}.csv", fn)

    def test_export_permits_csv_sets_defense_in_depth_headers(self):
        fn = _func_source(ROUTES_PY, "export_permits_csv")
        self.assertIn('"X-Content-Type-Options": "nosniff"', fn)
        self.assertIn('"Cache-Control": "private, no-store"', fn)


if __name__ == "__main__":
    unittest.main()
