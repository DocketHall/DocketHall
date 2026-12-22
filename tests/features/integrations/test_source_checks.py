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

"""Source checks."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from tests.support.paths import REPO

REPO_ROOT = REPO

ROOT = REPO

REPO_ROOT_2 = REPO

MAIN_PY = REPO_ROOT_2 / "api" / "app" / "main.py"

COMPLIANCE_PY = REPO_ROOT / "api" / "app" / "permits" / "compliance.py"

def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")

def _parse(rel_path: str) -> tuple[str, ast.Module]:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    return src, ast.parse(src, filename=rel_path)

def _get_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

def _depends_targets(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    targets: set[str] = set()
    defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
    for default in defaults:
        if isinstance(default, ast.Call) and isinstance(default.func, ast.Name) and default.func.id == "Depends":
            if default.args and isinstance(default.args[0], ast.Name):
                targets.add(default.args[0].id)
    for dec in fn.decorator_list:
        if isinstance(dec, ast.Call):
            for kw in dec.keywords:
                if kw.arg == "dependencies" and isinstance(kw.value, (ast.List, ast.Tuple)):
                    for elt in kw.value.elts:
                        if isinstance(elt, ast.Call) and isinstance(elt.func, ast.Name) and elt.func.id == "Depends":
                            if elt.args and isinstance(elt.args[0], ast.Name):
                                targets.add(elt.args[0].id)
    return targets

WEBHOOKS_PY = REPO_ROOT / "api" / "app" / "webhooks.py"

ROOT_2 = REPO

REPO_ROOT_3 = REPO

APP_ROOT = REPO_ROOT_3 / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

def _func_node(rel_path: str, func_name: str) -> ast.AST:
    src = (REPO_ROOT_2 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return node
    raise AssertionError(f"{func_name} not found in {rel_path}")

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


class SourceChecksTests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_smtp_uses_pinned_ip_clients(self):
        """_send_smtp_mail must connect via _PinnedSMTP/_PinnedSMTP_SSL to prevent DNS rebinding."""
        src = self._read("api/app/integrations.py")
        self.assertIn("class _PinnedSMTP(", src)
        self.assertIn("class _PinnedSMTP_SSL(", src)
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "_send_smtp_mail"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("_resolve_smtp_target(", fn_src)
        self.assertIn("_PinnedSMTP_SSL(", fn_src)
        self.assertIn("_PinnedSMTP(", fn_src)

    def test_public_forms_cap_payload_and_throttle_confirm_email(self):
        """Public form submissions must cap JSONB payload size/keys and throttle confirmation emails."""
        src = self._read("api/app/forms.py")
        self.assertIn("_MAX_FORM_RESPONSES_BYTES", src)
        self.assertIn("_MAX_FORM_RESPONSE_KEYS", src)
        self.assertIn('submitter_name: str = Field("", max_length=160)', src)
        self.assertIn('submitter_email: str = Field("", max_length=200)', src)
        self.assertIn("check_public_confirm_email_rate_limit(", src)
        self.assertNotIn("Hello {sname or 'Resident'}", src)

    def test_managed_hosting_redacts_integration_get_endpoints(self):
        """GET /google-cloud, /email, and /print-mail must redact host details under MANAGED_HOSTING."""
        src = self._read("api/app/integrations.py")
        tree = ast.parse(src)
        for fn_name in ("get_google_cloud_config", "get_email_config", "get_print_mail_config"):
            fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn("is_managed_hosting()", fn_src, f"Missing managed hosting check in {fn_name}")
            self.assertIn("is_platform_support", fn_src, f"Missing platform support bypass in {fn_name}")
            self.assertIn('"managed": True', fn_src, f"Missing redacted payload in {fn_name}")

    def test_integrations_notifications_demo_guard_and_email_validation(self):
        """Notification routing updates must enforce demo guard and validate extra_emails / test recipients."""
        src = self._read("api/app/integrations.py")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "update_module_notifications")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('require_not_demo_mode("Modifying notification routing")', fn_src)
        self.assertIn("_parse_and_validate_email_list", fn_src)

        test_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "test_email_config")
        test_src = ast.get_source_segment(src, test_fn) or ""
        self.assertIn("_parse_and_validate_email_list", test_src)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_webhooks_use_bounded_executor_event_allowlist_and_delivery_pruning(self):
        """webhooks.py must use a bounded ThreadPoolExecutor, validate events, and prune old deliveries."""
        src = self._read("api/app/webhooks.py")
        self.assertIn("_WEBHOOK_EXECUTOR = ThreadPoolExecutor(", src)
        self.assertIn("_WEBHOOK_EXECUTOR.submit(_worker)", src)
        self.assertNotIn("threading.Thread(target=_worker", src)
        self.assertIn("def _validate_webhook_events(", src)
        self.assertIn("DELETE FROM outbound_webhook_deliveries", src)

    def test_public_confirm_email_uses_tenant_scoped_helper(self):
        """All public confirmation email call sites must use tenant-scoped check_public_confirm_email_rate_limit."""
        rl_src = self._read("api/app/rate_limit.py")
        self.assertIn("def check_public_confirm_email_rate_limit(", rl_src)
        self.assertIn('f"{tenant}:{(email or \'\').strip().lower()}"', rl_src)
        for rel in (
            "api/app/subscriptions.py",
            "api/app/forms.py",
            "api/app/calendar_mod.py",
            "api/app/calendar_programs.py",
        ):
            src = self._read(rel)
            self.assertIn("check_public_confirm_email_rate_limit(", src, f"Missing helper in {rel}")

    def test_demo_mode_guards_on_admin_integration_and_bulk_email_routes(self):
        """Integration mutations and bulk email senders must enforce require_not_demo_mode."""
        expected_guards = {
            "api/app/integrations.py": [
                "def update_google_cloud_config",
                "def delete_google_cloud_config",
                "def update_email_config",
                "def test_email_config",
                "def delete_email_config",
                "def update_print_mail_config",
                "def delete_print_mail_config",
            ],
            "api/app/payments/stripe_routes.py": ["def update_stripe_config"],
            "api/app/sso.py": ["def update_o365_config", "def delete_o365_config"],
            "api/app/payments/bills.py": ["def import_bills_csv"],
            "api/app/subscriptions.py": ["def send_email_bulletin"],
        }
        for rel_path, fn_names in expected_guards.items():
            src = self._read(rel_path)
            tree = ast.parse(src, filename=rel_path)
            funcs = {
                node.name: node
                for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
            for sig in fn_names:
                name = sig.split()[-1]
                self.assertIn(name, funcs, f"{name} missing in {rel_path}")
                fn_src = ast.get_source_segment(src, funcs[name]) or ""
                self.assertIn(
                    "require_not_demo_mode(",
                    fn_src,
                    f"{rel_path}:{name} must call require_not_demo_mode()",
                )


class SourceChecks3Tests(unittest.TestCase):
    def test_list_pending_notifications_uses_communications_module_gate(self):
        src = (ROOT / "api" / "app" / "notifications.py").read_text(encoding="utf-8")
        self.assertIn("get_enabled_module_ids()", src)
        self.assertIn('communications_enabled = "communications" in enabled_modules', src)
        self.assertNotIn('"forms" in enabled_modules', src)
        self.assertNotIn('"blog" in enabled_modules', src)
        self.assertNotIn('"notices" in enabled_modules', src)

    def test_managed_plaintext_secret_warnings_include_encryption_and_meta_keys(self) -> None:
        src = MAIN_PY.read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "_warn_plaintext_managed_secrets"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        for key in ("SECRETS_ENCRYPTION_KEY", "META_AI_API_KEY", "PLATFORM_ADMIN_TOKEN", "SESSION_SECRET"):
            self.assertIn(f'"{key}"', fn_src)

    def test_trigger_daily_digest_gates_code_enforcement_and_rate_limits(self):
        fn = _func_source(COMPLIANCE_PY, "trigger_daily_digest")
        self.assertIn("require_not_demo_mode", fn)
        self.assertIn('rate_limiter.check("permits_daily_digest"', fn)
        self.assertIn('has_permission(user, "complaints.manage")', fn)
        self.assertIn("include_code_enforcement=can_ce", fn)

        runner = _func_source(COMPLIANCE_PY, "run_daily_compliance_digest")
        self.assertIn("include_code_enforcement: bool | None = None", runner)
        self.assertIn("_build_operational_report(conn, include_code_enforcement=include_code_enforcement)", runner)

    def test_integrations_mutating_routes_require_infra_admin_and_recent_reauth(self):
        _, tree = _parse("api/app/integrations.py")
        mutating_routes = [
            "update_google_cloud_config",
            "delete_google_cloud_config",
            "update_email_config",
            "delete_email_config",
            "update_print_mail_config",
            "delete_print_mail_config",
        ]
        for fn_name in mutating_routes:
            fn = _get_func(tree, fn_name)
            deps = _depends_targets(fn)
            self.assertIn("require_infra_admin", deps, f"{fn_name} missing require_infra_admin")
            self.assertIn("require_recent_reauth", deps, f"{fn_name} missing require_recent_reauth")

    def test_webhooks_ssrf_and_reauth_invariants(self):
        src = WEBHOOKS_PY.read_text(encoding="utf-8")
        self.assertIn("validate_public_url", src)
        self.assertIn("max_redirects=0", src)
        self.assertIn("_MAX_WEBHOOKS_PER_TENANT = 25", src)
        self.assertIn("require_infra_admin", src)
        self.assertIn("require_recent_reauth", src)

    def test_webhooks_require_https_and_emit_timestamped_signature_v2(self) -> None:
        src = (ROOT_2 / "api" / "app" / "webhooks.py").read_text(encoding="utf-8")
        self.assertIn("ALLOW_INSECURE_HTTP_WEBHOOKS", src)
        self.assertIn("X-DocketHall-Timestamp", src)
        self.assertIn("X-DocketHall-Signature-V2", src)

    def test_webhook_mutations_require_infra_admin(self):
        src, tree = _parse_file("webhooks.py")
        for fn_name in ("create_webhook", "update_webhook", "delete_webhook", "test_webhook"):
            fn = _find_func(tree, fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn("Depends(require_infra_admin)", fn_src, f"{fn_name} must require infra admin")
            self.assertNotIn("Depends(require_admin)", fn_src, f"{fn_name} must not use require_admin")

    def test_billing_functions_do_not_call_send_direct_email_inside_pool_connection(self):
        for fn in ("import_bills_csv", "apply_late_fees", "run_daily_late_fees_and_delinquency"):
            node = _func_node("api/app/payments/bills.py", fn)
            self.assertFalse(
                _calls_inside_with_pool_connection(node, "send_direct_email"),
                f"{fn} must not call send_direct_email while holding a pool.connection()",
            )

    def test_main_removes_stale_admin_webhooks_demo_prefix(self):
        src = (REPO_ROOT_2 / "api/app/main.py").read_text(encoding="utf-8")
        self.assertNotIn('"/api/admin/webhooks"', src)
        self.assertIn('"/api/integrations"', src)

    def test_integrations_audit_and_bounded_email_queue(self):
        src = (ROOT_2 / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn('"integrations.google_cloud_validated"', src)
        self.assertIn('"integrations.email_tested"', src)
        self.assertIn('"integrations.email_test_failed"', src)
        self.assertIn("_EMAIL_QUEUE_SEM", src)
        self.assertIn("_submit_background_email", src)

    def test_webhooks_cap_and_bounded_queue_guards(self):
        src = (ROOT_2 / "api" / "app" / "webhooks.py").read_text(encoding="utf-8")
        self.assertIn("_MAX_WEBHOOKS_PER_TENANT", src)
        self.assertIn("_WEBHOOK_QUEUE_SEM", src)
        self.assertIn("_is_allowed_webhook_scheme(target_url)", src)
