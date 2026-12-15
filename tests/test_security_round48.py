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

"""Regression tests for Round 48 security hardening."""

import ast
import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))


def _func_node(rel_path: str, func_name: str) -> ast.AST:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return node
    raise AssertionError(f"{func_name} not found in {rel_path}")


def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    node = _func_node(rel_path, func_name)
    return ast.get_source_segment(src, node) or ""


def _calls_inside_with_pool_connection(func_node: ast.AST, target_call_name: str) -> bool:
    """Return True if target_call_name is called inside any `with pool.connection()` block."""
    for node in ast.walk(func_node):
        if isinstance(node, ast.With):
            for item in node.items:
                ctx_src = ast.unparse(item.context_expr)
                if "pool.connection" in ctx_src:
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Call):
                            fn = sub.func
                            name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
                            if name == target_call_name:
                                return True
    return False


class TestRound48BillingPoolDeadlockAndBoundedEmails(unittest.TestCase):
    def test_billing_functions_do_not_call_send_direct_email_inside_pool_connection(self):
        for fn in ("import_bills_csv", "apply_late_fees", "run_daily_late_fees_and_delinquency"):
            node = _func_node("api/app/payments/bills.py", fn)
            self.assertFalse(
                _calls_inside_with_pool_connection(node, "send_direct_email"),
                f"{fn} must not call send_direct_email while holding a pool.connection()",
            )

    def test_apply_late_fees_and_daily_job_defer_emails_outside_db_context(self):
        apply_src = _func_source("api/app/payments/bills.py", "apply_late_fees")
        self.assertIn("deferred_emails=", apply_src)
        self.assertIn("send_direct_email(", apply_src)

        daily_src = _func_source("api/app/payments/bills.py", "run_daily_late_fees_and_delinquency")
        self.assertIn("deferred_emails=", daily_src)
        self.assertIn("send_direct_email(", daily_src)

    def test_integrations_email_dispatch_uses_bounded_executor(self):
        src = (REPO_ROOT / "api/app/integrations.py").read_text(encoding="utf-8")
        self.assertIn("ThreadPoolExecutor(", src)
        self.assertIn("_EMAIL_EXECUTOR.submit(ctx.run, _worker)", src)
        self.assertNotIn("threading.Thread(", src)


class TestRound48DemoOffsiteDownloadGuard(unittest.TestCase):
    def test_download_offsite_snapshot_enforces_not_demo_mode(self):
        src = _func_source("api/app/backup/offsite_and_demo.py", "download_offsite_snapshot")
        self.assertIn("require_not_demo_mode(", src)
        self.assertLess(src.index("require_not_demo_mode("), src.index("_load_backup_policy("))

    def test_main_removes_stale_admin_webhooks_demo_prefix(self):
        src = (REPO_ROOT / "api/app/main.py").read_text(encoding="utf-8")
        self.assertNotIn('"/api/admin/webhooks"', src)
        self.assertIn('"/api/integrations"', src)


class TestRound48ReservationLockOrderAndAiAudits(unittest.TestCase):
    def test_decide_facility_reservation_locks_parent_facility_before_child_reservation(self):
        src = _func_source("api/app/ai_tools_ext/exec_admin.py", "execute_admin_ext_tool")
        block_start = src.index('if name == "decide_facility_reservation":')
        block_end = src.index('if name == "update_directory_entry":')
        block = src[block_start:block_end]
        fac_lock = block.index("FROM reservable_facilities WHERE id = %s FOR UPDATE")
        res_lock = block.index("FROM facility_reservations WHERE id = %s FOR UPDATE")
        self.assertLess(
            fac_lock,
            res_lock,
            "decide_facility_reservation must lock reservable_facilities before facility_reservations",
        )

    def test_exec_admin_mutating_tools_record_audit(self):
        src = _func_source("api/app/ai_tools_ext/exec_admin.py", "execute_admin_ext_tool")
        tools = (
            "delete_calendar_event",
            "decide_facility_reservation",
            "update_directory_entry",
            "update_faq",
            "update_form",
        )
        for t in tools:
            idx = src.index(f'if name == "{t}":')
            next_idx = src.find('\n    if name == "', idx + 1)
            block = src[idx:] if next_idx == -1 else src[idx:next_idx]
            self.assertIn("record_audit(", block, f"AI tool {t} missing record_audit")


class TestRound48UrlCredentialsAndS3Pinning(unittest.TestCase):
    def test_validate_public_url_rejects_embedded_credentials(self):
        from app.external_search import validate_public_url

        scheme = "https://"
        host = "93.184.216.34"
        for userinfo in ("user:pass@", "user@", ":secret@"):
            bad = f"{scheme}{userinfo}{host}/path"
            with self.assertRaises(ValueError, msg=f"Should reject embedded credentials in {bad}"):
                validate_public_url(bad, resolve_dns=False)

        ok = f"{scheme}{host}/ok"
        self.assertEqual(validate_public_url(ok, resolve_dns=False), ok)

    def test_offsite_s3_client_pins_validated_ip(self):
        offsite_src = (REPO_ROOT / "api/app/backup/offsite_and_demo.py").read_text(encoding="utf-8")
        self.assertIn("def _resolve_s3_endpoint_target(", offsite_src)
        self.assertIn("pinned_ip=pinned_ip", offsite_src)

        storage_src = (REPO_ROOT / "api/app/storage.py").read_text(encoding="utf-8")
        self.assertIn("def _pin_botocore_client_to_ip(", storage_src)
        self.assertIn("pinned_ip: str | None = None", storage_src)
        self.assertIn("_pin_botocore_client_to_ip(self._client, pinned_ip)", storage_src)


class TestRound48TenancyAndCodificationHardening(unittest.TestCase):
    def test_create_tenant_inserts_before_schema_creation_with_unique_violation_409(self):
        src = _func_source("api/app/tenancy.py", "create_tenant")
        self.assertIn("with conn.transaction():", src)
        self.assertIn("except UniqueViolation:", src)
        self.assertIn("status_code=409", src)
        self.assertLess(
            src.index("INSERT INTO public.platform_tenants"),
            src.index("CREATE SCHEMA IF NOT EXISTS"),
        )

    def test_codification_updates_catch_unique_violation_and_all_mutations_audit(self):
        for fn in ("update_chapter", "update_section"):
            src = _func_source("api/app/codification/routes.py", fn)
            self.assertIn("except UniqueViolation:", src, f"{fn} must catch UniqueViolation")
            self.assertIn("status_code=409", src, f"{fn} must return HTTP 409 on duplicate key")

        for fn in (
            "create_chapter",
            "update_chapter",
            "delete_chapter",
            "create_section",
            "update_section",
            "delete_section",
            "upload_section_image",
        ):
            src = _func_source("api/app/codification/routes.py", fn)
            self.assertIn("record_audit(", src, f"{fn} must record an audit entry")


class TestRound48BackupRestoreHardening(unittest.TestCase):
    def test_import_archive_validates_file_checksums_and_skips_orphan_notifications(self):
        src = _func_source("api/app/backup/archive.py", "import_archive")
        self.assertIn("isinstance(raw_file_checksums, dict)", src)
        self.assertIn('"user_notification_resolutions"', src)
        db_loop_idx = src.index("for row in rows:")
        db_loop_src = src[db_loop_idx:]
        self.assertIn("strip_tenant_prefix(v)", db_loop_src)
        self.assertIn("except ValueError as exc:", db_loop_src)


if __name__ == "__main__":
    unittest.main()
