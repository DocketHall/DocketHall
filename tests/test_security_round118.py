# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 118 security regression tests."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _function_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            assert seg is not None
            return seg
    raise AssertionError(f"Function {func_name} not found in {rel_path}")


class TestRound118SecurityFixes(unittest.TestCase):
    def test_utility_account_applications_enforce_pending_caps_and_advisory_lock(self):
        fn_src = _function_source("api/app/utilities.py", "apply_for_utility_account")
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("pg_advisory_xact_lock", fn_src)
        self.assertIn("_MAX_PENDING_UTILITY_APPS_PER_ADDRESS", fn_src)
        self.assertIn("_MAX_PENDING_UTILITY_APPS_PER_EMAIL", fn_src)
        self.assertIn("status_code=429", fn_src)

    def test_permit_link_add_enforces_terminal_status_prerequisite_and_cap(self):
        fn_src = _function_source("api/app/permits/routes.py", "add_permit_link")
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("FOR UPDATE", fn_src)
        self.assertIn('"denied", "withdrawn", "expired", "closed"', fn_src)
        self.assertIn('("enables", "enabled_by")', fn_src)
        self.assertIn("_MAX_LINKS_PER_PERMIT", fn_src)
        self.assertIn("status_code=429", fn_src)

    def test_permit_link_post_is_rate_limited(self):
        rl = _load_module("rate_limit_r118", "api/app/rate_limit.py")
        rule = rl.match_rate_limit_rule("POST", "/api/permits/42/links")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/permits/links")
        self.assertGreater(rule[1], 0)
        self.assertGreater(rule[2], 0)

    def test_permit_messages_blocked_for_non_managers_on_terminal_permits(self):
        fn_src = _function_source("api/app/permits/workflow_and_inspections.py", "post_permit_message")
        self.assertIn('"denied", "withdrawn", "expired", "closed"', fn_src)
        self.assertIn("Cannot post messages on a", fn_src)

    def test_permit_import_templates_have_hardening_headers_and_coi_delete_matches_category(self):
        for fn_name in (
            "download_parcel_import_template",
            "download_contractor_import_template",
            "download_permit_import_template",
        ):
            fn_src = _function_source("api/app/permits/imports_and_contractors.py", fn_name)
            self.assertIn('"X-Content-Type-Options": "nosniff"', fn_src, fn_name)
            self.assertIn('"Cache-Control": "private, no-store"', fn_src, fn_name)

        coi_src = _function_source("api/app/permits/imports_and_contractors.py", "delete_contractor_coi")
        self.assertIn("doc_category IN ('COI', 'Certificate of Insurance')", coi_src)

    def test_pdf_compliance_endpoints_enforce_tenant_and_global_concurrency_guards(self):
        records_src = _function_source("api/app/records.py", "check_record_file_compliance")
        self.assertIn("_TENANT_CHECK_LIMITER.acquire(tenant_slug)", records_src)
        self.assertIn("_TENANT_CHECK_LIMITER.release(tenant_slug)", records_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.acquire(blocking=False)", records_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.release()", records_src)

        guard_src = _function_source("api/app/agendas/packets_and_comments.py", "_run_guarded_pdf_compliance")
        self.assertIn("_TENANT_CHECK_LIMITER.acquire(tenant_slug)", guard_src)
        self.assertIn("_TENANT_CHECK_LIMITER.release(tenant_slug)", guard_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.acquire(blocking=False)", guard_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.release()", guard_src)

        for fn_name in (
            "check_agenda_packet_pdf_compliance",
            "check_agenda_minutes_pdf_compliance",
            "check_agenda_document_pdf_compliance",
        ):
            fn_src = _function_source("api/app/agendas/packets_and_comments.py", fn_name)
            self.assertIn("_run_guarded_pdf_compliance", fn_src, fn_name)


if __name__ == "__main__":
    unittest.main()
