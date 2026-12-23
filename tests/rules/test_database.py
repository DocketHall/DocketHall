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

import ast
import glob
import os
import re
import unittest

from app.locks import AdvisoryLock

from tests.support.paths import REPO

ROOT = str(REPO)

_LITERAL_LOCK_RE = re.compile(r"pg_advisory_xact_lock\(\s*\d+\s*\)")

API_APP = os.path.join(ROOT, "api", "app")

EXPECTED_MODULES = {
    "agendas", "permits", "licensing", "codification", "records", "complaints",
    "calendar", "reservations", "communications", "utilities", "citations", "ai_assistant", "gallery",
}

EPHEMERAL_TABLES = {"core_help_feedback",
    "sessions",
    "password_reset_tokens",
    "email_verification_tokens",
    "subscription_confirm_tokens",
    "revoked_platform_tokens",
    "ai_consumed_confirm_tokens",
    "oidc_states",
    "platform_tenants",
    "rate_limit_hits",
    "ai_quota_usage",
    "login_lockout_state",
    # Waiting mail and webhooks: restoring them would send old messages again.
    "core_outbox",
}

_CREATE_TABLE_RE = re.compile(
    r"CREATE\s+(?:UNLOGGED\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[a-z_][a-z0-9_]*\.)?([a-z_][a-z0-9_]*)\s*\((.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)

_ALTER_ADD_COL_RE = re.compile(
    r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:[a-z_][a-z0-9_]*\.)?([a-z_][a-z0-9_]*)\s+ADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-z_][a-z0-9_]*)\b",
    re.IGNORECASE,
)

_ALTER_DROP_COL_RE = re.compile(r"ALTER\s+TABLE\s+([a-z_][a-z0-9_]*)\s+DROP\s+COLUMN\s+([a-z_][a-z0-9_]*)", re.IGNORECASE)

_SQL_KEYWORDS = {"PRIMARY", "UNIQUE", "CHECK", "FOREIGN", "CONSTRAINT"}

def _extract_backup_var(path: str, var_name: str) -> list[tuple[str, list[str], set[str], bool]]:
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    for node in tree.body:
        target_id = None
        value = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target_id = node.targets[0].id
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_id = node.target.id
            value = node.value
        if target_id == var_name and value is not None:
            return ast.literal_eval(value)
    raise AssertionError(f"{var_name} not found in {path}")

def _extract_schema_columns() -> dict[str, set[str]]:
    tables: dict[str, set[str]] = {}
    for py_path in sorted(glob.glob(os.path.join(API_APP, "**", "*.py"), recursive=True)):
        with open(py_path, encoding="utf-8") as f:
            txt = f.read()
        for m in _CREATE_TABLE_RE.finditer(txt):
            tname = m.group(1).lower()
            cols = tables.setdefault(tname, set())
            for raw_line in m.group(2).splitlines():
                line = raw_line.strip()
                if not line or line.startswith("--"):
                    continue
                first = line.split()[0].upper().rstrip(",")
                if first in _SQL_KEYWORDS:
                    continue
                cols.add(line.split()[0].lower())
        for m in _ALTER_ADD_COL_RE.finditer(txt):
            tname = m.group(1).lower()
            col = m.group(2).lower()
            tables.setdefault(tname, set()).add(col)
    with open(os.path.join(API_APP, "migrations.py"), encoding="utf-8") as f:
        for m in _ALTER_DROP_COL_RE.finditer(f.read()):
            tables[m.group(1).lower()].discard(m.group(2).lower())
    return tables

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

    def test_all_six_modules_and_core_match_sql_schemas(self):
        core_tables = _extract_backup_var(os.path.join(API_APP, "backup", "archive.py"), "_CORE_TABLES")
        backup_cols: dict[str, list[str]] = {t: cols for t, cols, _, _ in core_tables}

        found_modules: set[str] = set()
        for mod_path in sorted(glob.glob(os.path.join(API_APP, "modules", "*_module.py"))):
            mod_name = os.path.basename(mod_path).removesuffix("_module.py")
            var_name = f"{mod_name.upper()}_BACKUP_TABLES"
            entries = _extract_backup_var(mod_path, var_name)
            if mod_name not in {"utilities", "citations"}:
                self.assertGreater(len(entries), 0, f"{mod_name} has empty {var_name}")
            found_modules.add(mod_name)
            for tname, cols, _, _ in entries:
                self.assertNotIn(tname, backup_cols, f"Duplicate backup table {tname}")
                backup_cols[tname] = cols

        self.assertEqual(found_modules, EXPECTED_MODULES)

        schema_cols = _extract_schema_columns()
        expected_tables = set(schema_cols.keys()) - EPHEMERAL_TABLES
        self.assertEqual(
            sorted(expected_tables - set(backup_cols.keys())),
            [],
            "SQL tables missing from backup_tables",
        )
        self.assertEqual(
            sorted(set(backup_cols.keys()) - expected_tables),
            [],
            "Backup tables not found in SQL schemas",
        )

        for tname in sorted(expected_tables):
            with self.subTest(table=tname):
                bcols = set(backup_cols[tname])
                scols = schema_cols[tname]
                self.assertEqual(sorted(scols - bcols), [], f"{tname} missing columns in backup")
                self.assertEqual(sorted(bcols - scols), [], f"{tname} has extra columns in backup")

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
