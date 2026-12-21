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

"""Validate that all PostgreSQL advisory lock IDs are centralized and unique."""
import glob
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "api"))

from app.locks import AdvisoryLock  # noqa: E402

_LITERAL_LOCK_RE = re.compile(r"pg_advisory_xact_lock\(\s*\d+\s*\)")


class AdvisoryLocksTest(unittest.TestCase):
    def test_advisory_lock_values_are_unique(self):
        values = [int(member) for member in AdvisoryLock]
        self.assertEqual(
            len(values),
            len(set(values)),
            "Duplicate integer values found in AdvisoryLock",
        )

    def test_no_hardcoded_numeric_advisory_locks_in_api_app(self):
        offenders: list[str] = []
        for py_path in sorted(glob.glob(os.path.join(ROOT, "api", "app", "**", "*.py"), recursive=True)):
            with open(py_path, "r", encoding="utf-8") as f:
                txt = f.read()
            if _LITERAL_LOCK_RE.search(txt):
                offenders.append(os.path.relpath(py_path, ROOT))
        self.assertEqual(
            offenders,
            [],
            f"Hardcoded pg_advisory_xact_lock(<digits>) found; use AdvisoryLock enum instead: {offenders}",
        )


if __name__ == "__main__":
    unittest.main()
