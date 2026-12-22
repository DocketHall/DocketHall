"""Security regression tests for Round 114 hardening fixes."""
from __future__ import annotations

import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def _parse(rel_path: str) -> ast.Module:
    return ast.parse((ROOT / rel_path).read_text(encoding="utf-8"), filename=rel_path)


def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")


def _depends_names(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
    for default in defaults:
        if isinstance(default, ast.Call):
            callee = default.func
            if isinstance(callee, ast.Name) and callee.id == "Depends" and default.args:
                arg0 = default.args[0]
                if isinstance(arg0, ast.Name):
                    names.add(arg0.id)
                elif isinstance(arg0, ast.Attribute):
                    names.add(arg0.attr)
    return names


class TestSecurityRound114(unittest.TestCase):
    def test_ai_config_mutations_require_infra_admin_and_recent_reauth(self):
        tree = _parse("api/app/ai_assistant/routes.py")
        for fn_name in ("save_ai_config", "delete_ai_config"):
            deps = _depends_names(_find_func(tree, fn_name))
            self.assertIn("require_infra_admin", deps, f"{fn_name} must retain require_infra_admin")
            self.assertIn("require_recent_reauth", deps, f"{fn_name} must enforce require_recent_reauth")

    def test_stripe_config_update_requires_admin_and_recent_reauth(self):
        tree = _parse("api/app/payments/stripe_routes.py")
        deps = _depends_names(_find_func(tree, "update_stripe_config"))
        self.assertIn("require_admin_recent_reauth", deps)

    def test_backup_policy_update_requires_infra_admin_and_recent_reauth(self):
        tree = _parse("api/app/backup/offsite_and_demo.py")
        deps = _depends_names(_find_func(tree, "update_backup_policy"))
        self.assertIn("require_infra_admin", deps)
        self.assertIn("require_recent_reauth", deps)

    def test_delete_agenda_blocks_non_admin_for_finalized_or_approved_minutes(self):
        src = (ROOT / "api/app/agendas/routes.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = _find_func(tree, "delete_agenda")
        seg = ast.get_source_segment(src, fn) or ""
        self.assertIn("finalized_at", seg)
        self.assertIn("minutes_status", seg)
        self.assertIn('user.get("role") != "admin"', seg)
        self.assertIn("status_code=403", seg)

    def test_ai_city_code_tools_filter_unpublished_ancestors(self):
        src = (ROOT / "api/app/ai_assistant/exec_search_records.py").read_text(encoding="utf-8")
        self.assertIn("WITH RECURSIVE anc", src)
        self.assertIn("WHERE anc.is_published = FALSE", src)
        self.assertGreaterEqual(src.count("_PUBLISHED_ANCESTORS_SQL"), 3)

    def test_image_uploads_enforce_strict_metadata_stripping(self):
        for rel_path, fn_names in (
            ("api/app/codification/routes.py", ("upload_section_image",)),
            ("api/app/agendas/preferences.py", ("upload_preferences_logo", "upload_preferences_hero")),
        ):
            src = (ROOT / rel_path).read_text(encoding="utf-8")
            tree = ast.parse(src)
            for fn_name in fn_names:
                fn = _find_func(tree, fn_name)
                calls = [
                    node
                    for node in ast.walk(fn)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "strip_image_metadata"
                ]
                self.assertTrue(calls, f"{rel_path}:{fn_name} should call strip_image_metadata")
                for call in calls:
                    strict_kw = [
                        kw for kw in call.keywords
                        if kw.arg == "strict" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                    ]
                    self.assertTrue(strict_kw, f"{rel_path}:{fn_name} must pass strict=True to strip_image_metadata")

    def test_html_packet_csv_rows_are_bounded(self):
        for path, func, bound in (
            ("packet_and_minutes.py", "_render_full_html_packet", "_render_csv_body_html("),
            ("doc_renderers.py", "_render_csv_body_html", "_collect_table_rows(csv.reader("),
            ("doc_renderers.py", "_collect_table_rows", "if len(kept) >= _MAX_TABLE_ROWS:"),
        ):
            src = (ROOT / "api/app/agenda_pdf" / path).read_text(encoding="utf-8")
            seg = ast.get_source_segment(src, _find_func(ast.parse(src), func)) or ""
            self.assertIn(bound, seg)
            self.assertNotIn("list(csv.reader(", seg)


if __name__ == "__main__":
    unittest.main()
