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

"""Unit tests for versioned schema migration registry and runner."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api"))


class _FakeResult:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchall(self):
        return list(self._rows)


class _FakeConn:
    def __init__(self):
        self.applied = {}
        self.executed = []

    def execute(self, sql_str, params=None):
        self.executed.append((sql_str, params))
        if sql_str.strip().startswith("SELECT version FROM schema_migrations"):
            return _FakeResult([(v,) for v in sorted(self.applied)])
        if sql_str.strip().startswith("INSERT INTO schema_migrations"):
            self.applied[params[0]] = params[1]
        return _FakeResult()


class MigrationsUnitTest(unittest.TestCase):
    def test_migration_versions_are_unique_and_ordered(self):
        from app.migrations import MIGRATIONS

        versions = [m.version for m in MIGRATIONS]
        self.assertEqual(len(versions), len(set(versions)))
        self.assertEqual(versions, sorted(versions))

    def test_apply_migrations_is_idempotent(self):
        from app.migrations import MIGRATIONS, apply_migrations

        conn = _FakeConn()
        first = apply_migrations(conn)
        self.assertEqual(first, [m.version for m in MIGRATIONS])
        second = apply_migrations(conn)
        self.assertEqual(second, [])


if __name__ == "__main__":
    unittest.main()
