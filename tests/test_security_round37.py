# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 37 security regression tests (static/AST + behavioral unit tests)."""

from __future__ import annotations

import ast
import inspect
import pathlib
import sys
import unittest
from unittest.mock import MagicMock, patch

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ROOT = REPO_ROOT / "api" / "app"
API_ROOT = REPO_ROOT / "api"


def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))


def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")


try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401

    _HAS_API_DEPS = True
except ImportError:
    _HAS_API_DEPS = False


class TestRound37RoleDemotionResetsExplicitPermissions(unittest.TestCase):
    """Finding 1: PATCH /api/users/{user_id} must clear stale explicit permissions on role change."""

    def test_update_user_resets_permissions_when_role_changes(self):
        src, tree = _parse_file("users.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "update_user")) or ""
        self.assertIn("body.role is not None and body.role != existing[1]", fn_src)
        self.assertIn("perms_param = Jsonb([])", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_update_user_behavioral_role_demotion_clears_explicit_permissions(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from psycopg.types.json import Jsonb
        from app import users as users_mod

        executed: list[tuple[str, tuple]] = []

        class _FakeResult:
            def __init__(self, row=None):
                self._row = row

            def fetchone(self):
                return self._row

        class _FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def transaction(self):
                return self

            def execute(self, q, params=()):
                s = str(q)
                executed.append((s, params))
                if s.startswith("SELECT id, role, email FROM users"):
                    return _FakeResult(row=(2, "admin_staff", "staff@example.com"))
                if s.startswith("UPDATE users SET"):
                    return _FakeResult(row=(2, "staff1", "read_only", True, None, None, [], "staff@example.com", ""))
                return _FakeResult()

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _FakeConn()

        with (
            patch.object(users_mod, "pool", fake_pool),
            patch.object(users_mod, "record_audit"),
            patch("app.auth.is_demo_mode", return_value=False),
        ):
            res = users_mod.update_user(
                2,
                users_mod.UpdateUserIn(role="read_only"),
                {"id": 1, "username": "admin", "role": "admin"},
            )

        self.assertEqual(res["role"], "read_only")
        self.assertEqual(res["permissions"], [])
        update_calls = [(q, p) for q, p in executed if q.startswith("UPDATE users SET")]
        self.assertEqual(len(update_calls), 1)
        perms_arg = update_calls[0][1][5]
        self.assertIsInstance(perms_arg, Jsonb)
        self.assertEqual(perms_arg.obj, [])


class TestRound37BackgroundJobsModuleAndDemoGates(unittest.TestCase):
    """Finding 2: Background scheduler jobs must enforce module-enablement and demo-mode gates."""

    def test_background_jobs_check_module_enablement_and_demo_mode(self):
        n_src, n_tree = _parse_file("notices.py")
        n_fn = ast.get_source_segment(n_src, _find_func(n_tree, "run_scheduled_publishing")) or ""
        self.assertIn('is_module_enabled("communications")', n_fn)

        a_src, a_tree = _parse_file("agendas/routes.py")
        a_fn = ast.get_source_segment(a_src, _find_func(a_tree, "run_scheduled_publishing")) or ""
        self.assertIn('is_module_enabled("agendas")', a_fn)

        c_src, c_tree = _parse_file("permits/compliance.py")
        c_fn = ast.get_source_segment(c_src, _find_func(c_tree, "run_daily_compliance_digest")) or ""
        self.assertIn('is_module_enabled("permits")', c_fn)

        r_src, r_tree = _parse_file("permits/fees_and_renewals.py")
        r_fn = ast.get_source_segment(r_src, _find_func(r_tree, "run_recurring_renewals")) or ""
        self.assertIn('is_module_enabled("permits")', r_fn)
        self.assertIn("is_demo_mode()", r_fn)

        b_src, b_tree = _parse_file("payments/bills.py")
        b_fn = ast.get_source_segment(b_src, _find_func(b_tree, "run_daily_late_fees_and_delinquency")) or ""
        self.assertIn("is_demo_mode()", b_fn)
        self.assertIn('is_module_enabled("utilities")', b_fn)
        self.assertIn('is_module_enabled("citations")', b_fn)
        self.assertIn("allowed_bill_types=enabled_bill_types", b_fn)
        self.assertIn("bill_type = ANY(%s)", b_fn)

        o_src, o_tree = _parse_file("backup/offsite_and_demo.py")
        off_fn = ast.get_source_segment(o_src, _find_func(o_tree, "run_scheduled_offsite_backup")) or ""
        ret_fn = ast.get_source_segment(o_src, _find_func(o_tree, "run_retention_policies")) or ""
        self.assertIn("is_demo_mode()", off_fn)
        self.assertIn("is_demo_mode()", ret_fn)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_background_jobs_short_circuit_when_disabled_or_demo(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app import notices as notices_mod
        from app.agendas import routes as agendas_routes
        from app.backup import offsite_and_demo as backup_mod
        from app.payments import bills as bills_mod
        from app.permits import compliance as comp_mod
        from app.permits import fees_and_renewals as ren_mod

        def _boom(*args, **kwargs):
            raise AssertionError("DB pool must not be touched when job is gated off")

        with patch.object(notices_mod, "is_module_enabled", return_value=False), patch.object(notices_mod.pool, "connection", side_effect=_boom):
            self.assertEqual(notices_mod.run_scheduled_publishing(), 0)

        with patch.object(agendas_routes, "is_module_enabled", return_value=False), patch.object(agendas_routes.pool, "connection", side_effect=_boom):
            self.assertEqual(agendas_routes.run_scheduled_publishing(), 0)

        with patch.object(comp_mod, "is_module_enabled", return_value=False), patch.object(comp_mod.pool, "connection", side_effect=_boom):
            self.assertEqual(comp_mod.run_daily_compliance_digest(), {"sent": False, "items": 0})

        with patch.object(ren_mod, "is_module_enabled", return_value=False), patch.object(ren_mod.pool, "connection", side_effect=_boom):
            res = ren_mod.run_recurring_renewals()
            self.assertEqual(res["created_bills"], 0)

        with patch.object(bills_mod, "is_demo_mode", return_value=True), patch.object(bills_mod.pool, "connection", side_effect=_boom):
            self.assertFalse(bills_mod.run_daily_late_fees_and_delinquency()["enabled"])

        with patch.object(bills_mod, "is_demo_mode", return_value=False), patch.object(bills_mod, "is_module_enabled", return_value=False), patch.object(bills_mod.pool, "connection", side_effect=_boom):
            self.assertFalse(bills_mod.run_daily_late_fees_and_delinquency()["enabled"])

        with patch.object(backup_mod, "is_demo_mode", return_value=True), patch.object(backup_mod.pool, "connection", side_effect=_boom):
            self.assertEqual(backup_mod.run_scheduled_offsite_backup()["reason"], "demo_mode")
            self.assertEqual(backup_mod.run_retention_policies()["reason"], "demo_mode")


class TestRound37DemoModeGuardsOnAdminAndAI(unittest.TestCase):
    """Finding 3: Demo-mode guards on module toggles, billing/renewal routes, and AI merge/toggle."""

    def test_admin_routes_and_ai_tools_enforce_demo_mode(self):
        reg_src, reg_tree = _parse_file("registry.py")
        self.assertIn("require_not_demo_mode(", ast.get_source_segment(reg_src, _find_func(reg_tree, "apply_module_preset")) or "")
        self.assertIn("require_not_demo_mode(", ast.get_source_segment(reg_src, _find_func(reg_tree, "toggle_module_admin")) or "")

        b_src, b_tree = _parse_file("payments/bills.py")
        self.assertIn("require_not_demo_mode(", ast.get_source_segment(b_src, _find_func(b_tree, "update_billing_automation_settings")) or "")

        r_src, r_tree = _parse_file("permits/fees_and_renewals.py")
        self.assertIn("require_not_demo_mode(", ast.get_source_segment(r_src, _find_func(r_tree, "generate_recurring_renewals")) or "")

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_ai_merge_agenda_items_and_toggle_module_blocked_in_demo_mode(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        class _NoopConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB should not be touched in demo mode")

        with patch("app.auth.is_demo_mode", return_value=True):
            res1, act1 = execute_civic_ext_tool(
                _NoopConn(),
                "merge_agenda_items",
                {"agenda_id": 1, "keep_item_id": 2, "remove_item_id": 3, "title": "Merged"},
                {"id": 1, "role": "admin"},
                "demo_admin",
            )
            res2, act2 = execute_ops_permits_tool(
                _NoopConn(),
                "toggle_module",
                {"module_id": "agendas", "enabled": False},
                {"id": 1, "role": "admin"},
                "demo_admin",
            )

        self.assertFalse(res1["ok"])
        self.assertIsNone(act1)
        self.assertIn("demo mode", res1["error"].lower())
        self.assertFalse(res2["ok"])
        self.assertIsNone(act2)
        self.assertIn("demo mode", res2["error"].lower())


class TestRound37StorageAdminDemoDependency(unittest.TestCase):
    """Finding 4: storage_admin endpoints must not expose `action` query param via Depends(require_not_demo_mode)."""

    def test_storage_admin_does_not_use_depends_require_not_demo_mode(self):
        src, tree = _parse_file("backup/storage_admin.py")
        self.assertNotIn("Depends(require_not_demo_mode)", src)
        for fn_name in ("delete_storage_object", "purge_orphaned_storage"):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_storage_admin_signatures_have_no_action_dependency(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.backup import storage_admin

        for fn in (storage_admin.delete_storage_object, storage_admin.purge_orphaned_storage):
            params = inspect.signature(fn).parameters
            self.assertNotIn("_demo", params)
            self.assertNotIn("action", params)


class TestRound37AIAuditAndCodeSectionRevisions(unittest.TestCase):
    """Finding 5: AI toggle_module records audit log; AI update_code_section enforces single match and records revision."""

    def test_ai_toggle_module_and_update_code_section_source(self):
        op_src, op_tree = _parse_file("ai_assistant/exec_ops_permits.py")
        op_fn = ast.get_source_segment(op_src, _find_func(op_tree, "execute_ops_permits_tool")) or ""
        self.assertIn("record_audit(", op_fn)

        cv_src, cv_tree = _parse_file("ai_tools_ext/exec_civic.py")
        cv_fn = ast.get_source_segment(cv_src, _find_func(cv_tree, "execute_civic_ext_tool")) or ""
        self.assertIn("INSERT INTO code_revisions", cv_fn)
        self.assertIn("Multiple code sections match", cv_fn)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_ai_toggle_module_records_audit_and_update_code_section_enforces_revision_and_uniqueness(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        # 1. toggle_module records audit entry
        class _ModConn:
            def __init__(self):
                self.queries = []

            def execute(self, q, params=()):
                self.queries.append((str(q), params))
                return MagicMock()

        m_conn = _ModConn()
        fake_mod = MagicMock()
        fake_mod.id = "agendas"
        with (
            patch("app.auth.is_demo_mode", return_value=False),
            patch("app.registry.get_all_registered_modules", return_value=[fake_mod]),
            patch("app.audit.record_audit") as mock_audit,
        ):
            res, _ = execute_ops_permits_tool(
                m_conn,
                "toggle_module",
                {"module_id": "agendas", "enabled": False},
                {"id": 1, "role": "admin"},
                "admin",
            )
        self.assertTrue(res["ok"])
        mock_audit.assert_called_once()
        self.assertEqual(mock_audit.call_args.args[1], "module.disabled")

        # 2. update_code_section rejects empty identifier
        res_empty, _ = execute_civic_ext_tool(
            _ModConn(),
            "update_code_section",
            {"title": "New Title"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertFalse(res_empty["ok"])

        # 3. update_code_section rejects ambiguous section_number across chapters
        class _AmbigConn:
            def execute(self, q, params=()):
                r = MagicMock()
                r.fetchall.return_value = [
                    (10, "100.01", "A", "old1", "", ""),
                    (20, "100.01", "B", "old2", "", ""),
                ]
                return r

        res_ambig, _ = execute_civic_ext_tool(
            _AmbigConn(),
            "update_code_section",
            {"section_number": "100.01", "body": "updated"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertFalse(res_ambig["ok"])
        self.assertIn("Multiple code sections", res_ambig["error"])

        # 4. update_code_section inserts code_revisions on body update
        class _SingleConn:
            def __init__(self):
                self.queries = []

            def execute(self, q, params=()):
                s = q.as_string(None) if hasattr(q, "as_string") else str(q)
                self.queries.append((s, params))
                r = MagicMock()
                if s.startswith("SELECT id, section_number"):
                    r.fetchall.return_value = [(10, "100.01", "Old Title", "Old body", "Ord-1", "2026-01-01")]
                elif s.startswith("UPDATE code_sections"):
                    r.fetchone.return_value = (10, "100.01", "Old Title", "New body", "Ord-1", "2026-01-01")
                return r

        s_conn = _SingleConn()
        res_ok, _ = execute_civic_ext_tool(
            s_conn,
            "update_code_section",
            {"section_number": "100.01", "body": "New body"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertTrue(res_ok["ok"])
        rev_inserts = [q for q, _ in s_conn.queries if "INSERT INTO code_revisions" in q]
        self.assertEqual(len(rev_inserts), 1)


if __name__ == "__main__":
    unittest.main()
