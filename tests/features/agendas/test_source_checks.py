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

from tests.support.paths import REPO

REPO_ROOT = REPO

REPO_ROOT_2 = REPO

SPEAKERS_PY = REPO_ROOT_2 / "api" / "app" / "agendas" / "speakers_and_board.py"

ROOT = REPO

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

REPO_ROOT_3 = REPO

APP_ROOT = REPO_ROOT_3 / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_2 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


class SourceChecksTests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_agenda_immutability_guards_for_pdfs_minutes_and_send_for_approval(self):
        """Finalized agendas and approved minutes must block non-admin PDF swaps, draft overwrites, and finalized targets."""
        src = self._read("api/app/agendas/packets_and_comments.py")
        self.assertIn("Finalized agenda packet PDF can only be replaced by an administrator", src)
        self.assertIn("Approved minutes PDF can only be replaced by an administrator", src)
        self.assertIn("Finalized agenda packet PDF can only be reverted by an administrator", src)
        self.assertIn("Approved minutes PDF can only be reverted by an administrator", src)
        self.assertIn("Approved minutes cannot be overwritten with an auto-generated draft", src)
        self.assertIn('_require_agenda_not_finalized(conn, body.target_agenda_id, not_found_detail="Target agenda not found")', src)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def _func_src(self, rel_path: str, func_name: str) -> str:
        src = self._read(rel_path)
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func_name
        )
        return ast.get_source_segment(src, fn) or ""

    def test_finalized_agenda_immutability_in_item_documents_and_council_submissions(self):
        """Item document mutations and council submission attachments/acceptance must block finalized agendas."""
        for fn_name in (
            "upload_document",
            "create_text_document",
            "generate_document_from_template",
            "update_document",
            "delete_document",
        ):
            fn_src = self._func_src("api/app/agendas/item_documents.py", fn_name)
            self.assertIn("_require_agenda_not_finalized(", fn_src, f"{fn_name} missing finalized agenda guard")

        pdf_src = self._func_src("api/app/agendas/item_documents.py", "view_document_as_pdf")
        self.assertIn('"Cache-Control": "private, no-store"', pdf_src)

        # Attachments are checked against the agenda the accepted item is on now, by _lock_accepted_item.
        for fn_name, guard in (
            ("_lock_accepted_item", "_require_agenda_not_finalized("),
            ("upload_council_submission_document", "_lock_accepted_item(conn"),
            ("approve_council_submission_document", "_lock_accepted_item(conn"),
            ("accept_council_submission", "_require_agenda_not_finalized("),
        ):
            fn_src = self._func_src("api/app/agendas/council_submissions.py", fn_name)
            self.assertIn(guard, fn_src, f"{fn_name} missing finalized agenda guard")


class SourceChecks3Tests(unittest.TestCase):
    def test_public_speaker_signup_uses_notification_cooldown(self) -> None:
        src = SPEAKERS_PY.read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "public_speaker_signup"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("_should_send_speaker_notification(agenda_id)", fn_src)
        self.assertIn("_SPEAKER_NOTIFY_COOLDOWN_SECONDS", src)
        self.assertIn("_SPEAKER_NOTIFY_LOCK", src)

    def test_delete_agenda_blocks_non_admin_for_finalized_or_approved_minutes(self):
        src = (ROOT / "api/app/agendas/routes.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = _find_func(tree, "delete_agenda")
        seg = ast.get_source_segment(src, fn) or ""
        self.assertIn("finalized_at", seg)
        self.assertIn("minutes_status", seg)
        self.assertIn('user.get("role") != "admin"', seg)
        self.assertIn("status_code=403", seg)

    def test_decide_council_submission_requires_pending(self):
        src, tree = _parse_file("ai_assistant/rest_actions.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "_decide_council_submission")) or ""
        self.assertIn("accept_council_submission(", fn_src)
        self.assertIn("decline_council_submission(", fn_src)
        rest_src, rest_tree = _parse_file("agendas/council_submissions.py")
        for name in ("accept_council_submission", "decline_council_submission"):
            route_src = ast.get_source_segment(rest_src, _find_func(rest_tree, name)) or ""
            self.assertIn('!= "pending":', route_src)

    def test_list_council_submissions_source_enforces_owner_filter(self):
        src, tree = _parse_file("ai_tools_ext/exec_civic.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "execute_civic_ext_tool")) or ""
        self.assertIn('has_permission(user, "agendas.manage")', fn_src)
        self.assertIn('submitted_by = %s', fn_src)

    def test_add_staff_speaker_static_check(self):
        src, tree = _parse_file("agendas/speakers_and_board.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "add_staff_speaker")) or ""
        self.assertIn("FROM agenda_items WHERE id = %s AND agenda_id = %s", fn_src)

    def test_council_submission_mutations_use_for_update_transactions(self):
        for fn in (
            "approve_council_submission_document",
            "decline_council_submission_document",
            "accept_council_submission",
            "decline_council_submission",
            "update_council_submission",
            "delete_council_submission",
        ):
            src = _func_source("api/app/agendas/council_submissions.py", fn)
            self.assertIn("conn.transaction()", src, f"{fn} missing conn.transaction()")
            self.assertIn("FOR UPDATE", src, f"{fn} missing FOR UPDATE lock")
