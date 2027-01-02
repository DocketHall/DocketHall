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

"""A city as one release left it: made with sample rows and saved, and later loaded again to be upgraded."""

from __future__ import annotations

from collections.abc import Iterator
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

import supported_releases as releases
from tests.support.backup import store

SLUG, SCHEMA = "saved", "tenant_saved"
# Saved files hold made-up records only, so everybody may know it.
ARCHIVE_PASSWORD = "made-up-records-only"
# What it needs set up on the connection that loads it, which is not the one that pg_dump expects.
_SESSION_LINES = re.compile(r"^(SET \w+ = .*;|SELECT pg_catalog\.set_config\(.*;|\\(un)?restrict .*)\n", re.M)

_COLUMNS = """
    SELECT a.attname AS name, format_type(a.atttypid, NULL) AS type,
           a.attnotnull AND NOT a.atthasdef AND a.attidentity = '' AS required,
           (SELECT c.confrelid::regclass::text FROM pg_constraint c
             WHERE c.contype = 'f' AND c.conrelid = a.attrelid AND c.conkey = ARRAY[a.attnum] LIMIT 1) AS parent,
           (SELECT f.attname::text FROM pg_constraint c JOIN pg_attribute f ON f.attrelid = c.confrelid AND f.attnum = c.confkey[1]
             WHERE c.contype = 'f' AND c.conrelid = a.attrelid AND c.conkey = ARRAY[a.attnum] LIMIT 1) AS parent_column,
           (SELECT string_agg(pg_get_constraintdef(c.oid), ' ') FROM pg_constraint c
             WHERE c.contype = 'c' AND c.conrelid = a.attrelid AND c.conkey = ARRAY[a.attnum]) AS rule
      FROM pg_attribute a
     WHERE a.attrelid = to_regclass(%s) AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = ''
     ORDER BY a.attnum
"""


def tables() -> list[str]:
    """Every table that belongs in a backup, except the record of the migrations."""
    from app.backup import get_export_tables

    return [name for name, _, _, _ in get_export_tables() if name != "schema_migrations"]


def count_rows(conn, names=None) -> dict[str, int]:
    """Of the current city, by table. Tables that it does not have are left out."""
    found = {}
    for name in names or tables():
        if conn.execute("SELECT to_regclass(%s) IS NOT NULL AS found", (name,)).fetchone()["found"]:
            found[name] = conn.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(name))).fetchone()["n"]
    return found


def _values(kind: str, rule: str | None, place: int) -> list[object]:
    """What to try in a column of this type. ``place`` makes a later date in a later column, for ends after starts."""
    if allowed := re.findall(r"'([^']+)'::text", rule or ""):
        return [allowed[0]]
    if kind.startswith("timestamp"):
        return [f"2027-01-{1 + place % 28:02} 12:00:00+00"]
    return {
        "date": [f"2027-01-{1 + place % 28:02}"], "boolean": [True], "jsonb": ["[]", "{}"],
        "bigint": [1], "integer": [1], "numeric": [1], "double precision": [1],
    }.get(kind, ["Sample"])


def _rows_to_try(conn, columns) -> Iterator[dict[str, object]]:
    """First a row that points to other tables wherever it can, then one with only what is required, then one optional parent at a time."""
    optional = [column["name"] for column in columns if column["parent"] and not column["required"]]
    for chosen in (optional, [], *([name] for name in optional)):
        for choice in (0, 1):
            row: dict[str, object] = {}
            for place, column in enumerate(columns):
                if column["parent"] and (column["required"] or column["name"] in chosen):
                    parent = sql.SQL("SELECT {} AS value FROM {} LIMIT 1").format(
                        sql.Identifier(column["parent_column"]), sql.Identifier(column["parent"])
                    )
                    if found := conn.execute(parent).fetchone():
                        row[column["name"]] = found["value"]
                elif column["required"]:
                    values = _values(column["type"], column["rule"], place)
                    row[column["name"]] = values[min(choice, len(values) - 1)]
            yield row


def _add_row(conn, table: str) -> bool:
    columns = conn.execute(_COLUMNS, (table,)).fetchall()
    for row in _rows_to_try(conn, columns):
        if not row:
            statement = sql.SQL("INSERT INTO {} DEFAULT VALUES").format(sql.Identifier(table))
        else:
            statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, row)), sql.SQL(", ").join([sql.Placeholder()] * len(row))
            )
        try:
            with conn.transaction():
                conn.execute(statement, list(row.values()))
        except psycopg.Error:
            continue
        return True
    return False


def add_sample_rows(conn) -> list[str]:
    """A made-up row in every table that is empty. Returns the tables where none was accepted."""
    empty = [name for name, count in count_rows(conn).items() if not count]
    while empty:
        # A table that points to another can be filled once that one is.
        left = [name for name in empty if not _add_row(conn, name)]
        if len(left) == len(empty):
            break
        empty = left
    return empty


def make_city() -> None:
    """A city of this version with a row in every table. No password or key is in it."""
    from app import registry, tenancy
    from app.setup import startup
    from app.db import pool

    with pool.connection() as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(SCHEMA)))
    startup.bootstrap_tenant_schema(SLUG, SCHEMA)
    with tenancy.tenant_context(SLUG, SCHEMA):
        logo = store(tenancy.tenant_object_key("branding/logo.txt"), b"A made-up logo")
        with pool.connection() as conn, conn.transaction():
            empty = add_sample_rows(conn)
            conn.execute("UPDATE users SET password_hash = 'none'")
            conn.execute("UPDATE site_settings SET city_logo_key = %s", (logo,))
            filled = {name for name, count in count_rows(conn).items() if count}
    without = [m.id for m in registry.get_all_registered_modules() if m.backup_tables and not filled & {t[0] for t in m.backup_tables}]
    assert not without, f"No sample row fits any table of: {', '.join(without)}"
    # These need a rule in _values, or their upgrade is tested without rows.
    assert not empty, f"No sample row fits: {', '.join(empty)}"


def _dump() -> str:
    from app.db import conninfo

    program = shutil.which("pg_dump")
    if not program:
        assert not os.environ.get("CI"), "CI must have pg_dump: without it no release can be saved"
        pytest.skip("Needs pg_dump, from PostgreSQL's client programs")
    login = conninfo_to_dict(conninfo())
    done = subprocess.run(
        [program, "--host", login["host"], "--port", str(login["port"]), "--username", login["user"], "--dbname", login["dbname"],
         "--schema", SCHEMA, "--inserts", "--no-owner", "--no-privileges", "--no-comments"],
        env={**os.environ, "PGPASSWORD": login["password"]}, capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0, done.stderr
    return _SESSION_LINES.sub("", done.stdout)


def save(folder: Path) -> None:
    """Write what is kept of a release: the database, an encrypted backup and its migrations."""
    from app import tenancy
    from app.backup import build_backup_zip, encrypted

    folder.mkdir(parents=True, exist_ok=True)
    (folder / releases.DATABASE).write_bytes(gzip.compress(_dump().encode("utf-8"), mtime=0))
    with tenancy.tenant_context(SLUG, SCHEMA):
        readable = build_backup_zip(include_users=True, exported_by="admin")
    sealed = encrypted.encrypt_file(readable, ARCHIVE_PASSWORD)
    shutil.copyfile(sealed, folder / releases.BACKUP)
    os.unlink(readable)
    os.unlink(sealed)
    (folder / releases.MIGRATIONS).write_text(json.dumps(releases.in_the_app(), indent=2) + "\n", encoding="utf-8")


def load_database(folder: Path) -> None:
    """Put the saved city back, under the name it had."""
    from app.db import pool

    with pool.connection() as conn, conn.transaction():
        conn.execute("SET LOCAL statement_timeout = 0")
        conn.execute(gzip.decompress((folder / releases.DATABASE).read_bytes()).decode("utf-8"))


def restore_backup(folder: Path, tmp_path: Path) -> dict:
    """Restore the saved backup into the current city, as an administrator would."""
    from app.backup import encrypted, restore

    sealed = Path(shutil.copy(folder / releases.BACKUP, tmp_path))
    assert encrypted.is_encrypted(str(sealed)), "The backup is no longer recognized as encrypted"
    readable = encrypted.decrypt_file(str(sealed), ARCHIVE_PASSWORD)
    return restore.restore_archive(readable, {"username": "admin", "role": "admin"}, lambda: None)
