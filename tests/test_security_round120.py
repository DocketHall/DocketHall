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

"""Regression tests for Round 120 security hardening fixes."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
ENFORCEMENT_PY = REPO_ROOT / "api" / "app" / "complaints" / "enforcement.py"


def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")


class TestSecurityRound120(unittest.TestCase):
    def test_post_complaint_message_locks_row_inside_transaction(self):
        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        self.assertIn("with conn.transaction():", fn)
        self.assertIn("FROM complaints WHERE id = %s FOR UPDATE", fn)
        self.assertLess(
            fn.index("with conn.transaction():"),
            fn.index("FROM complaints WHERE id = %s FOR UPDATE"),
        )
        self.assertLess(
            fn.index("FROM complaints WHERE id = %s FOR UPDATE"),
            fn.index("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s"),
        )

    def test_post_complaint_message_blocks_non_manager_on_terminal_status(self):
        src = ENFORCEMENT_PY.read_text(encoding="utf-8")
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", src)
        self.assertIn('"resolved"', src)
        self.assertIn('"dismissed"', src)
        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", fn)
        self.assertIn("status_code=409", fn)

    def test_post_complaint_message_enforces_public_message_cap(self):
        src = ENFORCEMENT_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES = 50", src)
        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES", fn)
        self.assertIn("status_code=429", fn)

    def test_post_complaint_message_sends_emails_outside_transaction(self):
        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        tx_pos = fn.index("with conn.transaction():")
        email_pos = fn.index("send_direct_email(")
        notify_pos = fn.index("send_notification_email(")
        self.assertLess(tx_pos, email_pos)
        self.assertLess(tx_pos, notify_pos)
        # Ensure email calls are at function body indentation (outside transaction block)
        for line in fn.splitlines():
            if "send_direct_email(" in line or "send_notification_email(" in line:
                self.assertEqual(len(line) - len(line.lstrip()), 8)


if __name__ == "__main__":
    unittest.main()
