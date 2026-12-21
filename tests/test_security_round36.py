# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 36 security regression tests (static/AST + pure-Python behavioral unit tests)."""

from __future__ import annotations

import ast
import pathlib
import sys
import unittest
from unittest.mock import patch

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
    import psycopg  # noqa: F401
    import fastapi  # noqa: F401
    _HAS_API_DEPS = True
except ImportError:
    _HAS_API_DEPS = False


class TestRound36CouncilSubmissionScoping(unittest.TestCase):
    """Finding 1: AI list_council_submissions must scope non-managers to their own submissions."""

    def test_list_council_submissions_source_enforces_owner_filter(self):
        src, tree = _parse_file("ai_tools_ext/exec_civic.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "execute_civic_ext_tool")) or ""
        self.assertIn('has_permission(user, "agendas.manage")', fn_src)
        self.assertIn('submitted_by = %s', fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_list_council_submissions_scopes_council_member_to_own_rows(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        class _FakeResult:
            def fetchall(self):
                return []

        class _FakeConn:
            def __init__(self):
                self.calls = []

            def execute(self, q, params=()):
                self.calls.append((q.as_string(None) if hasattr(q, "as_string") else str(q), params))
                return _FakeResult()

        conn = _FakeConn()
        council_user = {"id": 42, "role": "council_member", "permissions": ["agendas.submit"]}
        res, _ = execute_civic_ext_tool(conn, "list_council_submissions", {"status": "pending"}, council_user, "council1")
        self.assertTrue(res["ok"])
        self.assertEqual(len(conn.calls), 1)
        q_str, params = conn.calls[0]
        self.assertIn("submitted_by = %s", q_str)
        self.assertIn(42, params)

        conn_mgr = _FakeConn()
        mgr_user = {"id": 1, "role": "admin", "permissions": ["agendas.manage"]}
        res2, _ = execute_civic_ext_tool(conn_mgr, "list_council_submissions", {}, mgr_user, "admin")
        self.assertTrue(res2["ok"])
        q_str2, params2 = conn_mgr.calls[0]
        self.assertNotIn("submitted_by = %s", q_str2)
        self.assertNotIn(1, params2)


class TestRound36NotificationsAuthzWildcardAndModules(unittest.TestCase):
    """Findings 2 & 4: Permit workflow step authz, LIKE escaping, and module enablement in notifications.py."""

    def test_notifications_enforces_permit_permission_like_escape_and_module_gates(self):
        src, tree = _parse_file("notifications.py")
        self.assertIn("def _escape_like(", src)
        fn_src = ast.get_source_segment(src, _find_func(tree, "list_pending_notifications")) or ""

        # Permit workflow step section must require can_manage_permits and escape LIKE wildcards
        self.assertIn("if permits_enabled and not is_resident and can_manage_permits and has_steps and has_permits:", fn_src)
        self.assertIn("_escape_like(clean_title)", fn_src)
        self.assertIn("ESCAPE '\\\\'", fn_src)

        # Every module must be checked via get_enabled_module_ids()
        self.assertIn("get_enabled_module_ids()", fn_src)
        for mod in ("permits", "agendas", "complaints", "calendar", "records", "communications", "citations"):
            self.assertIn(f'"{mod}" in enabled_modules', fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_escape_like_escapes_wildcards_and_backslash(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.notifications import _escape_like

        self.assertEqual(_escape_like("100%_test\\dir"), "100\\%\\_test\\\\dir")


class TestRound36AIRandomReferenceNumbersAndConflictCheck(unittest.TestCase):
    """Findings 3 & 6: AI creation tools use random reference tokens and enforce reservation conflict checks."""

    def test_ai_tools_use_random_tokens_and_no_literal_temp(self):
        sr_src, sr_tree = _parse_file("ai_assistant/exec_search_records.py")
        sr_fn = ast.get_source_segment(sr_tree and sr_src, _find_func(sr_tree, "execute_search_records_tool")) or ""
        self.assertIn("secrets.token_hex(4).upper()", sr_fn)
        self.assertIn("_find_reservation_conflict(", sr_fn)
        self.assertNotIn("VALUES ('TEMP'", sr_fn)

        op_src, op_tree = _parse_file("ai_assistant/exec_ops_permits.py")
        op_fn = ast.get_source_segment(op_src, _find_func(op_tree, "execute_ops_permits_tool")) or ""
        for prefix in ("CMP", "WO", "UTL", "CIT"):
            self.assertIn(
                f'f"{prefix}-{{year}}-{{',
                op_fn,
                f"Expected {prefix} reference format in exec_ops_permits.py",
            )
        self.assertGreaterEqual(op_fn.count("secrets.token_hex(4).upper()"), 4)
        self.assertGreaterEqual(op_fn.count("secrets.token_hex(6).upper()"), 4)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_create_facility_reservation_rejects_conflict_and_uses_random_suffix(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_assistant.exec_search_records import execute_search_records_tool

        class _FakeResult:
            def __init__(self, row=None, rows=None):
                self._row = row
                self._rows = rows or []

            def fetchone(self):
                return self._row

            def fetchall(self):
                return self._rows

        # 1. Conflict case: existing approved full-day reservation blocks creation
        class _ConflictConn:
            def __init__(self):
                self.inserts = 0

            def execute(self, q, params=()):
                s = str(q)
                if "FROM reservable_facilities" in s:
                    return _FakeResult(row=(7, "Pavilion A", "$50.00", "$20.00"))
                if "FROM facility_reservations" in s and "SELECT" in s:
                    return _FakeResult(rows=[(1, "RES-2026-0001-ABCD1234", "full_day", "", "")])
                if "INSERT INTO facility_reservations" in s:
                    self.inserts += 1
                    return _FakeResult(row=(99,))
                return _FakeResult()

        c_conn = _ConflictConn()
        res, act = execute_search_records_tool(
            c_conn,
            "create_facility_reservation",
            {"facility_name": "Pavilion A", "event_date": "2027-06-15", "event_title": "Picnic"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertFalse(res["ok"])
        self.assertIsNone(act)
        self.assertIn("RES-2026-0001-ABCD1234", res["error"])
        self.assertEqual(c_conn.inserts, 0)

        # 2. Clean case: reservation number includes random 8-hex suffix
        class _CleanConn:
            def execute(self, q, params=()):
                s = str(q)
                if "FROM reservable_facilities" in s:
                    return _FakeResult(row=(7, "Pavilion A", "$50.00", "$20.00"))
                if "FROM facility_reservations" in s and "SELECT" in s:
                    return _FakeResult(rows=[])
                if "INSERT INTO facility_reservations" in s:
                    return _FakeResult(row=(12,))
                return _FakeResult()

        res_ok, _ = execute_search_records_tool(
            _CleanConn(),
            "create_facility_reservation",
            {"facility_name": "Pavilion A", "event_date": "2027-06-16", "event_title": "Picnic"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertTrue(res_ok["ok"])
        self.assertRegex(res_ok["reservation_number"], r"^RES-\d{4}-0012-[0-9A-F]{8}$")


class TestRound36SlaScopingModuleGatesAndDemoGuards(unittest.TestCase):
    """Findings 4, 5 & 7: SLA disabled-module gate, rule scoping, and demo-mode guards."""

    def test_sla_enforces_module_gates_rule_scoping_and_demo_guards(self):
        src, tree = _parse_file("sla.py")

        eval_src = ast.get_source_segment(src, _find_func(tree, "evaluate_sla_alerts")) or ""
        self.assertIn('is_module_enabled("records")', eval_src)
        self.assertIn('is_module_enabled("complaints")', eval_src)
        self.assertIn('is_module_enabled("permits")', eval_src)
        self.assertIn('if not is_module_enabled(rule["module_id"]):', eval_src)

        list_src = ast.get_source_segment(src, _find_func(tree, "list_sla_rules")) or ""
        self.assertIn("_permitted_sla_modules(user)", list_src)
        self.assertIn('is_module_enabled(r["module_id"])', list_src)

        upd_src = ast.get_source_segment(src, _find_func(tree, "update_sla_rule")) or ""
        self.assertIn('require_not_demo_mode("Updating SLA rules")', upd_src)

        dig_src = ast.get_source_segment(src, _find_func(tree, "run_sla_escalation_digest")) or ""
        self.assertIn('is_module_enabled(rule["module_id"])', dig_src)

        trig_src = ast.get_source_segment(src, _find_func(tree, "trigger_sla_digest")) or ""
        self.assertIn('require_not_demo_mode("Running SLA escalation digest")', trig_src)


class TestRound36DemoGuardsAndStorage404(unittest.TestCase):
    """Findings 7 & 8: Demo-mode guards on tax cert & delete_agenda_item; storage 404 in codification."""

    def test_tax_certification_and_delete_agenda_item_enforce_demo_mode(self):
        util_src, util_tree = _parse_file("utilities.py")
        cert_src = ast.get_source_segment(util_src, _find_func(util_tree, "mark_tax_certification_applied")) or ""
        self.assertIn("require_not_demo_mode(", cert_src)

        civic_src, civic_tree = _parse_file("ai_tools_ext/exec_civic.py")
        fn_src = ast.get_source_segment(civic_src, _find_func(civic_tree, "execute_civic_ext_tool")) or ""
        self.assertIn("is_demo_mode()", fn_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_delete_agenda_item_blocked_in_demo_mode(self):
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        class _NoopConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB should not be touched when demo mode is enabled")

        with patch("app.auth.is_demo_mode", return_value=True):
            res, act = execute_civic_ext_tool(
                _NoopConn(),
                "delete_agenda_item",
                {"agenda_id": 1, "item_id": 2},
                {"id": 1, "role": "admin"},
                "admin",
            )
        self.assertFalse(res["ok"])
        self.assertIsNone(act)
        self.assertIn("demo mode", res["error"].lower())

    def test_codification_section_pdf_uses_get_object_or_404(self):
        src, tree = _parse_file("codification/routes.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "get_section_pdf")) or ""
        self.assertIn("get_object_or_404(", fn_src)
        self.assertIn("read_object_limited(", fn_src)
        self.assertNotIn(".get_object(", fn_src)


if __name__ == "__main__":
    unittest.main()
