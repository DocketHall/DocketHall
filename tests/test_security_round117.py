from __future__ import annotations

import ast
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent


class TestSecurityRound117(unittest.TestCase):
    def test_offsite_backup_inserts_always_encrypt_secret(self) -> None:
        src = (REPO / "api" / "app" / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        insert_calls = 0
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "execute"
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and "INSERT INTO core_integrations" in node.args[0].value
            ):
                insert_calls += 1
                params_node = node.args[1]
                self.assertIsInstance(params_node, ast.Tuple)
                # api_key is the 2nd parameter in (enabled, api_key, config, updated_by)
                api_key_expr = params_node.elts[1]
                self.assertIsInstance(
                    api_key_expr,
                    ast.Call,
                    f"offsite_backup_policy INSERT at line {node.lineno} must wrap api_key in encrypt_secret()",
                )
                self.assertIsInstance(api_key_expr.func, ast.Name)
                self.assertEqual(api_key_expr.func.id, "encrypt_secret")
        self.assertGreaterEqual(insert_calls, 4)

    def test_demo_mode_middleware_blocks_ai_and_payment_admin(self) -> None:
        src = (REPO / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"/api/ai/config"', src)
        self.assertIn('"/api/payments/admin"', src)

    def test_rate_limit_covers_subscription_confirm(self) -> None:
        import sys

        api_dir = str(REPO / "api")
        if api_dir not in sys.path:
            sys.path.insert(0, api_dir)
        from app.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/subscriptions/confirm")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/subscriptions/confirm")

    def test_search_downloads_and_share_card_set_nosniff(self) -> None:
        src = (REPO / "api" / "app" / "search.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        by_name = {
            node.name: ast.get_source_segment(src, node) or ""
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        for fn in ("public_performance_dashboard", "public_performance_csv", "public_share_card"):
            self.assertIn("X-Content-Type-Options", by_name[fn], f"{fn} missing X-Content-Type-Options")
            self.assertIn("nosniff", by_name[fn], f"{fn} missing nosniff")

    def test_subscriptions_nosniff_bounded_queue_and_audit_args(self) -> None:
        src = (REPO / "api" / "app" / "subscriptions.py").read_text(encoding="utf-8")
        pages_src = (REPO / "api" / "app" / "confirm_pages.py").read_text(encoding="utf-8")
        self.assertIn('"X-Content-Type-Options": "nosniff"', pages_src)
        self.assertIn("_SUBSCRIPTION_PENDING_SEM", src)
        self.assertIn("def _submit_subscription_job(", src)
        # Ensure all background submissions go through _submit_subscription_job
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name != "_submit_subscription_job":
                seg = ast.get_source_segment(src, node) or ""
                self.assertNotIn(
                    "_SUBSCRIPTION_EXECUTOR.submit(",
                    seg,
                    f"{node.name} must use _submit_subscription_job instead of raw executor.submit",
                )
            if isinstance(node, ast.FunctionDef) and node.name == "send_email_bulletin":
                for sub in ast.walk(node):
                    if (
                        isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Name)
                        and sub.func.id == "record_audit"
                    ):
                        self.assertEqual(len(sub.args), 5)

    def test_sso_callback_wraps_for_update_in_transaction(self) -> None:
        src = (REPO / "api" / "app" / "sso.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        cb = next(
            node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "o365_login_callback"
        )
        seg = ast.get_source_segment(src, cb) or ""
        self.assertIn("with pool.connection() as conn, conn.transaction():", seg)


if __name__ == "__main__":
    unittest.main()
