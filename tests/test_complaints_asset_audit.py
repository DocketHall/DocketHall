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

"""Regression tests for complaints asset deletion audit transaction scope."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS_PATH = ROOT / "api" / "app" / "complaints" / "assets.py"


class ComplaintsAssetAuditTests(unittest.TestCase):
    def test_delete_asset_audits_inside_connection_context(self) -> None:
        src = ASSETS_PATH.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(ASSETS_PATH))
        fn = next(
            (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "delete_asset"),
            None,
        )
        self.assertIsNotNone(fn, "delete_asset not found in complaints/assets.py")
        with_blocks = [n for n in ast.walk(fn) if isinstance(n, ast.With)]
        self.assertTrue(
            any("record_audit" in (ast.get_source_segment(src, w) or "") for w in with_blocks),
            "record_audit(..., conn=conn) must be called inside the connection/transaction context",
        )


if __name__ == "__main__":
    unittest.main()
