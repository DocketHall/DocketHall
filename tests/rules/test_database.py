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

"""Database."""

from __future__ import annotations

from contextlib import nullcontext
import glob
import os
import re
import unittest

from app.db.locks import AdvisoryLock

from tests.support.paths import REPO

ROOT = str(REPO)

_LITERAL_LOCK_RE = re.compile(r"pg_advisory_xact_lock\(\s*\d+\s*\)")

API_APP = os.path.join(ROOT, "api", "app")

class _FakeResult:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None

class _FakeConn:
    def __init__(self):
        self.applied = {}
        self.executed = []

    def execute(self, sql_str, params=None):
        self.executed.append((sql_str, params))
        if sql_str.strip().startswith("SELECT version FROM schema_migrations"):
            return _FakeResult([{"version": v} for v in sorted(self.applied)])
        if "to_regclass('schema_migrations')" in sql_str:
            return _FakeResult([{"found": True}])
        if sql_str.strip().startswith("INSERT INTO schema_migrations"):
            self.applied[params[0]] = params[1]
        if sql_str.startswith("SELECT to_regclass"):
            return _FakeResult([params])  # every table is there
        return _FakeResult()

    def transaction(self):
        return nullcontext()


class DatabaseTests(unittest.TestCase):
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
            with open(py_path, encoding="utf-8") as f:
                txt = f.read()
            if _LITERAL_LOCK_RE.search(txt):
                offenders.append(os.path.relpath(py_path, ROOT))
        self.assertEqual(
            offenders,
            [],
            f"Hardcoded pg_advisory_xact_lock(<digits>) found; use AdvisoryLock enum instead: {offenders}",
        )

    def test_migration_versions_are_unique_and_ordered(self):
        from app.migrations import FOLDED, MIGRATIONS
        from app.modules import find_modules

        for folded, migrations in ((FOLDED, MIGRATIONS), *((m.folded, m.migrations) for m in find_modules())):
            # The numbers go on after those that were folded: a used one must never come back.
            versions = [*(v for f in folded for v in f.versions), *(m.version for m in migrations)]
            self.assertEqual(versions, [f"{n:04}" for n in range(1, len(versions) + 1)])

    def test_the_oldest_release_that_is_needed_comes_first(self):
        from app.migrations import Folded, why_too_old

        folded = [Folded(("plots:0003",), "v10.0.0"), Folded(("plots:0001", "plots:0002"), "v9.10.0")]
        self.assertIsNone(why_too_old("database", set(), folded), "Tables that are not there yet lack nothing")
        everything = {"plots:0000", "plots:0001", "plots:0002", "plots:0003"}
        self.assertIsNone(why_too_old("database", everything, folded))
        self.assertIn("Install release v10.0.0 first", why_too_old("database", everything - {"plots:0003"}, folded))
        self.assertIn("Restore it into release v9.10.0 first", why_too_old("archive", {"plots:0000", "plots:0001"}, folded))
        # No release helps with what was folded before the first one.
        folded.append(Folded(("plots:0004",), None))
        self.assertIn("made by an earlier version", why_too_old("archive", {"plots:0000"}, folded))

    def test_each_migration_is_applied_once(self):
        from app.migrations import MIGRATIONS, Migration, apply_migrations, of_module

        added = of_module("garden_plots", [Migration("0001", "plot_sizes", "SELECT 1")])
        conn = _FakeConn()
        self.assertEqual(apply_migrations(conn, added), [*(m.version for m in MIGRATIONS), "garden_plots:0001"])
        self.assertEqual(apply_migrations(conn, added), [])
