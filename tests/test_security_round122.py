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

"""Regression tests for Round 122 security audit hardening."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENFORCEMENT_PATH = ROOT / "api" / "app" / "complaints" / "enforcement.py"


class Round122SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.src = ENFORCEMENT_PATH.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.src, filename=str(ENFORCEMENT_PATH))

    def _get_func(self, name: str) -> ast.FunctionDef:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return node
        self.fail(f"Function {name!r} not found in {ENFORCEMENT_PATH}")

    def test_complaint_message_constants_defined(self) -> None:
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES = 50", self.src)
        self.assertIn('_TERMINAL_COMPLAINT_STATUSES = frozenset({"resolved", "dismissed"})', self.src)

    def test_post_complaint_message_locks_inside_transaction_and_guards_terminal_and_cap(self) -> None:
        fn = self._get_func("post_complaint_message")
        fn_src = ast.get_source_segment(self.src, fn) or ""

        self.assertIn("FROM complaints WHERE id = %s FOR UPDATE", fn_src)
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", fn_src)
        self.assertIn("status_code=409", fn_src)
        self.assertIn("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s", fn_src)
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES", fn_src)
        self.assertIn("status_code=429", fn_src)

        # Verify FOR UPDATE query and guards occur inside `with conn.transaction():`
        tx_nodes: list[ast.With] = []
        for node in ast.walk(fn):
            if isinstance(node, ast.With):
                for item in node.items:
                    ctx = ast.get_source_segment(self.src, item.context_expr) or ""
                    if "conn.transaction()" in ctx:
                        tx_nodes.append(node)
        self.assertEqual(len(tx_nodes), 1, "Expected exactly one conn.transaction() block in post_complaint_message")
        tx_src = ast.get_source_segment(self.src, tx_nodes[0]) or ""
        self.assertIn("FROM complaints WHERE id = %s FOR UPDATE", tx_src)
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", tx_src)
        self.assertIn("status_code=409", tx_src)
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES", tx_src)
        self.assertIn("status_code=429", tx_src)

        # Verify outbound emails are sent outside the DB transaction / connection block
        self.assertNotIn("send_direct_email", tx_src)
        self.assertNotIn("send_notification_email", tx_src)


if __name__ == "__main__":
    unittest.main()
