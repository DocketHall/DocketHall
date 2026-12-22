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

"""Council submissions."""

from __future__ import annotations

import sys
import unittest

from tests.support.paths import REPO

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"


class CouncilSubmissionsTests(unittest.TestCase):
    def test_list_council_submissions_scopes_council_member_to_own_rows(self):
        if str(API_ROOT) not in sys.path:
            pass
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
