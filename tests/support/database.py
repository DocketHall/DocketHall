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

"""Puts the test database back to its just-installed state between tests."""

from __future__ import annotations

import os

import psycopg
from psycopg import sql

# Triggers note which tables were written to, so a reset touches only those. The notes live in their
# own schema (backups and schema checks look at "public") and have no unique key, so noting a write
# never makes one transaction wait for another.
_TRACKING = """
DROP SCHEMA IF EXISTS testkit CASCADE;
CREATE SCHEMA testkit;
CREATE TABLE testkit.touched (name text NOT NULL);
CREATE FUNCTION testkit.note() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    INSERT INTO testkit.touched VALUES (TG_TABLE_NAME);
    RETURN NULL;
END $$;
"""


def create_worker_database(worker: str) -> str:
    """Make an empty database for one test worker, replacing any left by an earlier run."""
    from app.db import conninfo

    # The same variable and default the app reads, taken before the worker's own name replaces it.
    name = f"{os.environ.get('POSTGRES_DB', 'dockethall')}_{worker}"
    with psycopg.connect(conninfo(), dbname="postgres", autocommit=True) as conn:
        # Two workers copying the template database at once can fail, so they take turns.
        conn.execute("SELECT pg_advisory_lock(hashtext('dockethall_test_databases'))")
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return name


class Baseline:
    """Remembers every table once, then undoes only what a test changed."""

    def __init__(self) -> None:
        from app.db import conninfo

        # Its own login: the app gives up the superuser rights that skipping foreign keys needs.
        self._conn = psycopg.connect(conninfo(), autocommit=True)
        # By column name, because a test may rebuild a column and so change the order.
        self._rows: dict[str, list[str]] = {}
        with self._conn.transaction():
            conn = self._conn
            conn.execute(_TRACKING)
            for name in self._tables(conn):
                table = sql.Identifier(name)
                self._rows[name] = [r[0] for r in conn.execute(sql.SQL("SELECT to_json(t)::text FROM {} t").format(table))]
                conn.execute(
                    sql.SQL(
                        "CREATE TRIGGER testkit_note AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {} "
                        "FOR EACH STATEMENT EXECUTE FUNCTION testkit.note()"
                    ).format(table)
                )
            self._schemas = self._list_schemas(conn)

    @staticmethod
    def _tables(conn) -> list[str]:
        return [r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")]

    @staticmethod
    def _list_schemas(conn) -> set[str]:
        return {r[0] for r in conn.execute("SELECT nspname FROM pg_namespace WHERE nspname !~ '^pg_'")}

    def restore(self) -> None:
        with self._conn.transaction():
            conn = self._conn
            for schema in self._list_schemas(conn) - self._schemas:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
            touched = {r[0] for r in conn.execute("SELECT DISTINCT name FROM testkit.touched")}
            if not touched:
                return
            # Skips triggers and foreign keys for this transaction only, so order does not matter.
            conn.execute("SET LOCAL session_replication_role = replica")
            for name in touched & set(self._rows):
                table = sql.Identifier(name)
                conn.execute(sql.SQL("DELETE FROM {}").format(table))
                for row in self._rows[name]:
                    conn.execute(sql.SQL("INSERT INTO {t} SELECT * FROM json_populate_record(NULL::{t}, %s::json)").format(t=table), (row,))
            conn.execute("DELETE FROM testkit.touched")
