# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 33 security regression tests (static/AST + pure-Python unit tests)."""

from __future__ import annotations

import ast
import importlib.util
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ROOT = REPO_ROOT / "api" / "app"


def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))


def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")


def _load_rate_limit_module():
    path = APP_ROOT / "rate_limit.py"
    spec = importlib.util.spec_from_file_location("dockethall_rate_limit_r33", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestRound33PasswordChangeSessionRotation(unittest.TestCase):
    """Finding 1: POST /api/change-password must rotate the active session token and record an audit log entry."""

    def test_change_password_rotates_session_and_audits(self):
        src, tree = _parse_file("auth.py")
        fn = _find_func(tree, "change_password")
        arg_names = [a.arg for a in fn.args.args]
        self.assertIn("response", arg_names, "change_password must accept Response to set rotated cookie")

        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("DELETE FROM sessions WHERE user_id = %s", fn_src)
        self.assertNotIn("token_hash <> %s", fn_src, "Old session token must not be kept alive on password change")
        self.assertIn("INSERT INTO sessions (token_hash, user_id, expires_at)", fn_src)
        self.assertIn("response.set_cookie(", fn_src)
        self.assertIn("auth.password_changed", fn_src)


class TestRound33AuditNormalizationAndCallSites(unittest.TestCase):
    """Finding 2: record_audit normalizes legacy 3-arg calls, list_audit_log searches target_type, and security call sites pass 5 args."""

    def test_audit_normalization_behavior(self):
        src, tree = _parse_file("audit.py")
        # Extract _AUDIT_TARGET_TYPE_RE and record_audit into an isolated namespace with a fake DB connection
        ns: dict = {"re": re}
        executed: list[tuple[str, tuple]] = []

        class _FakeConn:
            def execute(self, query, params):
                executed.append((query, params))

        class _FakePool:
            def connection(self):
                class _Ctx:
                    def __enter__(self_inner):
                        return _FakeConn()

                    def __exit__(self_inner, *exc):
                        return False

                return _Ctx()

        ns["pool"] = _FakePool()
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id == "_TARGET_TYPE_RE":
                        exec(compile(ast.Module(body=[node], type_ignores=[]), "audit.py", "exec"), ns)
            elif isinstance(node, ast.FunctionDef) and node.name == "record_audit":
                exec(compile(ast.Module(body=[node], type_ignores=[]), "audit.py", "exec"), ns)

        record_audit = ns["record_audit"]

        # Legacy 3-arg call with free-form summary text in target_type
        record_audit("admin", "integrations.webhook_create", "Created webhook My Hook")
        self.assertEqual(len(executed), 1)
        _, params = executed[-1]
        actor, action, target_type, target_id, summary = params
        self.assertEqual(actor, "admin")
        self.assertEqual(action, "integrations.webhook_create")
        self.assertEqual(target_type, "integrations")
        self.assertEqual(target_id, "")
        self.assertEqual(summary, "Created webhook My Hook")

        # Proper 5-arg call stays intact
        record_audit("admin", "backup.imported", "backup", "archive", "Restored backup")
        _, params2 = executed[-1]
        self.assertEqual(params2, ("admin", "backup.imported", "backup", "archive", "Restored backup"))

        # 3-arg call with a short identifier-like target_type (no spaces) is preserved as target_type
        record_audit("admin", "system.ping", "health_check")
        _, params3 = executed[-1]
        self.assertEqual(params3, ("admin", "system.ping", "health_check", "", ""))

    def test_list_audit_log_searches_target_type(self):
        src, tree = _parse_file("audit.py")
        fn = _find_func(tree, "list_audit_log")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("target_type ILIKE %s", fn_src)

    def test_security_critical_record_audit_call_sites_use_5_args(self):
        critical_files = [
            "backup/storage_admin.py",
            "pdf_remediate.py",
            "webhooks.py",
            "sso.py",
            "updates.py",
            "payments/stripe_routes.py",
            "payments/bills.py",
        ]
        for rel in critical_files:
            _, tree = _parse_file(rel)
            calls = [
                n for n in ast.walk(tree)
                if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name)
                and n.func.id == "record_audit"
            ]
            self.assertGreater(len(calls), 0, f"Expected record_audit calls in {rel}")
            for call in calls:
                has_summary_kw = any(kw.arg == "summary" for kw in call.keywords)
                self.assertTrue(
                    len(call.args) >= 5 or has_summary_kw,
                    f"{rel}:{call.lineno} record_audit call has only {len(call.args)} positional args and no summary kwarg",
                )


class TestRound33BackupTableChecksumsAndAudit(unittest.TestCase):
    """Finding 3: Backup export emits table_checksums, import strictly enforces them and records backup.imported."""

    def test_export_emits_table_checksums(self):
        src, tree = _parse_file("backup/archive.py")
        fn = _find_func(tree, "_build_backup_zip")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("table_checksums", fn_src)
        self.assertIn('"table_checksums": table_checksums', fn_src)
        self.assertIn("hashlib.sha256(payload_bytes).hexdigest()", fn_src)

    def test_import_enforces_table_checksums_and_audits(self):
        src, tree = _parse_file("backup/archive.py")
        fn = _find_func(tree, "import_archive")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('manifest.get("table_checksums")', fn_src)
        self.assertIn("Archive manifest is missing table_checksums", fn_src)
        self.assertIn("Archive manifest missing checksum for", fn_src)
        self.assertIn("hashlib.sha256(tbl_bytes).hexdigest() != expected_tbl_sha", fn_src)
        self.assertIn('"backup.imported"', fn_src)


class TestRound33OutboundWebhooksHardening(unittest.TestCase):
    """Finding 4: Webhooks skip dispatch in DEMO_MODE, require_infra_admin on mutations, and are rate-limited."""

    def test_dispatch_webhook_event_checks_demo_mode(self):
        src, tree = _parse_file("webhooks.py")
        fn = _find_func(tree, "dispatch_webhook_event")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("if is_demo_mode():", fn_src)
        # Ensure the demo check appears before pool.connection()
        self.assertLess(fn_src.index("is_demo_mode()"), fn_src.index("pool.connection()"))

    def test_webhook_mutations_require_infra_admin(self):
        src, tree = _parse_file("webhooks.py")
        for fn_name in ("create_webhook", "update_webhook", "delete_webhook", "test_webhook"):
            fn = _find_func(tree, fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn("Depends(require_infra_admin)", fn_src, f"{fn_name} must require infra admin")
            self.assertNotIn("Depends(require_admin)", fn_src, f"{fn_name} must not use require_admin")

    def test_webhook_rate_limit_rule_matches(self):
        rl = _load_rate_limit_module()
        match_create = rl.match_rate_limit_rule("POST", "/api/integrations/webhooks")
        self.assertIsNotNone(match_create)
        self.assertEqual(match_create[0], "/api/integrations/webhooks")
        self.assertEqual(match_create[1], 20)
        self.assertEqual(match_create[2], 60)

        match_test = rl.match_rate_limit_rule("POST", "/api/integrations/webhooks/42/test")
        self.assertIsNotNone(match_test)
        self.assertEqual(match_test[0], "/api/integrations/webhooks")


class TestRound33StripeBillTransactions(unittest.TestCase):
    """Finding 5: Stripe bill settlement must record a payment row in bill_transactions."""

    def test_mark_item_paid_inserts_bill_transaction(self):
        src, tree = _parse_file("payments/stripe_routes.py")
        fn = _find_func(tree, "_mark_item_paid")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("SELECT amount_due, amount_paid FROM municipal_bills", fn_src)
        self.assertIn("FOR UPDATE", fn_src)
        self.assertIn("INSERT INTO bill_transactions", fn_src)
        self.assertIn("'payment'", fn_src)
        self.assertIn("'stripe'", fn_src)


class TestRound33TenantCustomDomainValidation(unittest.TestCase):
    """Finding 6: Tenant custom_domain must be strictly validated as an RFC hostname."""

    def _extract_validator(self):
        src, tree = _parse_file("tenancy.py")

        class _FakeHTTPException(Exception):
            def __init__(self, status_code: int, detail: str = ""):
                super().__init__(detail)
                self.status_code = status_code
                self.detail = detail

        ns: dict = {"re": re, "HTTPException": _FakeHTTPException}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id == "_CUSTOM_DOMAIN_RE":
                        exec(compile(ast.Module(body=[node], type_ignores=[]), "tenancy.py", "exec"), ns)
            elif isinstance(node, ast.FunctionDef) and node.name == "_validate_custom_domain":
                exec(compile(ast.Module(body=[node], type_ignores=[]), "tenancy.py", "exec"), ns)
        return ns["_validate_custom_domain"], _FakeHTTPException

    def test_validate_custom_domain_accepts_valid_and_rejects_malformed(self):
        validate, http_exc = self._extract_validator()
        self.assertEqual(validate(""), "")
        self.assertEqual(validate("   "), "")
        self.assertEqual(validate("city.example.gov"), "city.example.gov")
        self.assertEqual(validate("  Portal.Birchwood-MN.gov  "), "portal.birchwood-mn.gov")

        invalid_inputs = [
            "https://city.example.gov",
            "city.example.gov/admin",
            "city.example.gov:8443",
            "a.example.gov,b.example.gov",
            "city.example.gov\r\nX-Injected: 1",
            "city example.gov",
            "localhost",
            "-bad.example.gov",
            "bad-.example.gov",
            "a..b.gov",
            ("a" * 60 + ".") * 5 + "gov",
        ]
        for bad in invalid_inputs:
            with self.subTest(bad=bad):
                with self.assertRaises(http_exc) as ctx:
                    validate(bad)
                self.assertEqual(ctx.exception.status_code, 400)

    def test_create_and_update_tenant_use_validate_custom_domain(self):
        src, tree = _parse_file("tenancy.py")
        for fn_name in ("create_tenant", "update_tenant"):
            fn = _find_func(tree, fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn("_validate_custom_domain(", fn_src, f"{fn_name} must validate custom_domain")
            self.assertNotIn("_normalize_host(", fn_src, f"{fn_name} must not use _normalize_host for custom_domain")


class TestRound33UtilityApplicationDemoGuard(unittest.TestCase):
    """Finding 7: POST /api/utilities/accounts/apply must call require_not_demo_mode."""

    def test_apply_for_utility_account_checks_demo_mode(self):
        src, tree = _parse_file("utilities.py")
        fn = _find_func(tree, "apply_for_utility_account")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("require_not_demo_mode(", fn_src)


if __name__ == "__main__":
    unittest.main()
