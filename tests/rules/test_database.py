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
import ast
import glob
import os
import re
from pathlib import Path
import unittest

from app.locks import AdvisoryLock

from tests.support.paths import REPO

ROOT = str(REPO)

_LITERAL_LOCK_RE = re.compile(r"pg_advisory_xact_lock\(\s*\d+\s*\)")

API_APP = os.path.join(ROOT, "api", "app")

EPHEMERAL_TABLES = {"core_help_feedback",
    "sessions",
    "personal_access_tokens",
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
    # Packets waiting to be made: a missing one is made when somebody opens it.
    "agenda_packet_queue",
    # Sizes of agenda PDFs: a missing one is noted again when somebody opens the PDF.
    "agenda_pdf_sizes",
}

_CREATE_TABLE_RE = re.compile(
    r"CREATE\s+(?:UNLOGGED\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[a-z_][a-z0-9_]*\.)?([a-z_][a-z0-9_]*)\s*\((.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)

_ALTER_ADD_COL_RE = re.compile(
    r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:[a-z_][a-z0-9_]*\.)?([a-z_][a-z0-9_]*)\s+ADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-z_][a-z0-9_]*)\b",
    re.IGNORECASE,
)

_GENERATED_RE = re.compile(r"\s+\w+\s+GENERATED\s+ALWAYS\s+AS\s*\(", re.IGNORECASE)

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

def _create_table_columns(body: str) -> set[str]:
    cols: set[str] = set()
    generated_depth = 0
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if generated_depth > 0:
            generated_depth += line.count("(") - line.count(")")
            continue
        if not line[:1].isalpha():  # a comment, or the rest of a list of allowed values
            continue
        first = line.split()[0].upper().rstrip(",")
        if first in _SQL_KEYWORDS:
            continue
        if re.search(r"\bGENERATED\s+ALWAYS\s+AS\s*\(", line, re.IGNORECASE):
            after = re.split(r"\bGENERATED\s+ALWAYS\s+AS\s*\(", line, maxsplit=1, flags=re.IGNORECASE)[1]
            generated_depth = 1 + after.count("(") - after.count(")")
            continue
        cols.add(line.split()[0].lower())
    return cols


_SERIAL_ID_RE = re.compile(r"^\s*id\s+(?:BIG)?SERIAL\b", re.IGNORECASE | re.MULTILINE)


def _extract_serial_id_tables() -> set[str]:
    serial_tables: set[str] = set()
    for py_path in sorted(glob.glob(os.path.join(API_APP, "**", "*.py"), recursive=True)):
        with open(py_path, encoding="utf-8") as f:
            txt = f.read()
        for m in _CREATE_TABLE_RE.finditer(txt):
            if _SERIAL_ID_RE.search(m.group(2)):
                serial_tables.add(m.group(1).lower())
    return serial_tables


def _extract_schema_columns() -> dict[str, set[str]]:
    tables: dict[str, set[str]] = {}
    for py_path in sorted(glob.glob(os.path.join(API_APP, "**", "*.py"), recursive=True)):
        with open(py_path, encoding="utf-8") as f:
            txt = f.read()
        for m in _CREATE_TABLE_RE.finditer(txt):
            tables.setdefault(m.group(1).lower(), set()).update(_create_table_columns(m.group(2)))
        for m in _ALTER_ADD_COL_RE.finditer(txt):
            if _GENERATED_RE.match(txt, m.end()):
                continue  # The database works it out from the row, and refuses a value for it.
            tname = m.group(1).lower()
            col = m.group(2).lower()
            tables.setdefault(tname, set()).add(col)
    for path in (Path(API_APP) / "migrations.py", *sorted((Path(API_APP) / "modules").glob("*/*.py"))):
        for m in _ALTER_DROP_COL_RE.finditer(path.read_text(encoding="utf-8")):
            tables[m.group(1).lower()].discard(m.group(2).lower())
    for old in _old_amounts():
        tables[old.table].discard(old.column)
        tables[old.table] |= {name for name, _ in old.into}
    return tables


def _old_amounts() -> list:
    """The columns for amounts as text that a migration takes away, with those that take their place."""
    from app import registry
    from app.modules import register_builtin_modules
    from app.text_to_cents import TextToCents

    register_builtin_modules()
    return [
        old for module in registry.get_all_registered_modules() for change in module.migrations if isinstance(change, TextToCents)
        for old in change.amounts
    ]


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

    def test_backups_cover_every_table_of_the_modules_and_core(self):
        core_tables = _extract_backup_var(os.path.join(API_APP, "backup", "tables.py"), "_CORE_TABLES")
        backup_cols: dict[str, list[str]] = {t: cols for t, cols, _, _ in core_tables}

        folder = Path(API_APP) / "modules"
        # A module in a folder of its own calls its list BACKUP_TABLES, and may leave it out if it has no tables.
        lists = [(p, f"{p.stem.removesuffix('_module').upper()}_BACKUP_TABLES") for p in sorted(folder.glob("*_module.py"))]
        lists += [(p, "BACKUP_TABLES") for p in sorted(folder.glob("*/__init__.py")) if "BACKUP_TABLES" in p.read_text(encoding="utf-8")]
        self.assertGreater(len(lists), 10, "The check no longer finds the modules")
        for path, var_name in lists:
            for tname, cols, _, _ in _extract_backup_var(str(path), var_name):
                self.assertNotIn(tname, backup_cols, f"Duplicate backup table {tname}")
                backup_cols[tname] = cols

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

    def test_backup_serial_id_flags_match_schema(self):
        core_tables = _extract_backup_var(os.path.join(API_APP, "backup", "tables.py"), "_CORE_TABLES")
        entries: list[tuple[str, list[str], set[str], bool]] = list(core_tables)

        folder = Path(API_APP) / "modules"
        lists = [(p, f"{p.stem.removesuffix('_module').upper()}_BACKUP_TABLES") for p in sorted(folder.glob("*_module.py"))]
        lists += [(p, "BACKUP_TABLES") for p in sorted(folder.glob("*/__init__.py")) if "BACKUP_TABLES" in p.read_text(encoding="utf-8")]
        for path, var_name in lists:
            entries.extend(_extract_backup_var(str(path), var_name))

        serial_tables = _extract_serial_id_tables()
        self.assertGreater(len(serial_tables), 20, "The check no longer finds SERIAL/BIGSERIAL id columns")
        mismatches = [
            f"{tname}: schema_serial={tname in serial_tables}, backup_has_serial={bool(has_serial)}"
            for tname, _, _, has_serial in entries
            if bool(has_serial) != (tname in serial_tables)
        ]
        self.assertEqual(mismatches, [], f"BACKUP_TABLES has_serial_id mismatches: {mismatches}")

    def test_migration_versions_are_unique_and_ordered(self):
        from app.migrations import FOLDED, MIGRATIONS
        from app.modules import find_modules

        for folded, migrations in ((FOLDED, MIGRATIONS), *((m.folded, m.migrations) for m in find_modules())):
            # The numbers go on after those that were folded: a used one must never come back.
            versions = [*(v for f in folded for v in f.versions), *(m.version for m in migrations)]
            self.assertEqual(versions, [f"{n:04}" for n in range(1, len(versions) + 1)])

    def test_the_oldest_release_that_is_needed_comes_first(self):
        from app.migrations import Folded, release_to_install_first

        folded = [Folded(("plots:0003",), "v10.0.0"), Folded(("plots:0001", "plots:0002"), "v9.10.0")]
        self.assertIsNone(release_to_install_first({"0000"}, folded), "Tables that are not there yet lack nothing")
        everything = {"plots:0000", "plots:0001", "plots:0002", "plots:0003"}
        self.assertIsNone(release_to_install_first(everything, folded))
        self.assertEqual(release_to_install_first(everything - {"plots:0003"}, folded), "v10.0.0")
        self.assertEqual(release_to_install_first({"plots:0000", "plots:0001"}, folded), "v9.10.0")

    def test_each_migration_is_applied_once(self):
        from app.migrations import MIGRATIONS, Migration, apply_migrations, of_module

        added = of_module("garden_plots", [Migration("0001", "plot_sizes", "SELECT 1")])
        conn = _FakeConn()
        self.assertEqual(apply_migrations(conn, added), [*(m.version for m in MIGRATIONS), "garden_plots:0001"])
        self.assertEqual(apply_migrations(conn, added), [])
