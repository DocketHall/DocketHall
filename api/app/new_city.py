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

"""The tables of a new city: what every city needs, then what each module adds.

Each feature keeps its own in ``TABLES``, as they are now.
"""
from collections.abc import Iterable

from psycopg import sql

from . import audit, docs, integrations, job_runs, notifications, outbox, registry, sla, subscriptions, webhooks
from .auth import schema as auth
from .module_parts import TableLink
from .payments import schema as payments
from .pdf_accessibility import schema as pdf_accessibility
from .registry import CivicModule
from .rows import Conn, returned_row
from .site_settings import schema as site_settings

# In an order in which each finds the tables it refers to.
SHARED_TABLES = "".join(
    part.TABLES
    for part in (
        site_settings, auth, audit, job_runs, integrations, webhooks, outbox, sla, payments, subscriptions, docs,
        notifications, registry, pdf_accessibility,
    )
)


def create_tables(conn: Conn, modules: Iterable[CivicModule]) -> None:
    """Make the shared tables and those of these modules in the current city, which must have none of them."""
    modules = list(modules)
    conn.execute(SHARED_TABLES)
    for module in modules:
        if module.tables:
            conn.execute(module.tables)
    link_tables(conn, modules)


def link_tables(conn: Conn, modules: Iterable[CivicModule]) -> None:
    """Add the references between modules that are still missing and now have both tables."""
    for link in (link for module in modules for link in module.table_links):
        if _is_there(conn, link.parent) and not _is_linked(conn, link):
            _link(conn, link)


def _is_there(conn: Conn, table: str) -> bool:
    return returned_row(conn.execute("SELECT to_regclass(%s) IS NOT NULL AS found", (table,)))["found"]


def _is_linked(conn: Conn, link: TableLink) -> bool:
    return conn.execute(
        "SELECT 1 FROM pg_constraint WHERE conrelid = to_regclass(%s) AND conname = %s", (link.table, link.name)
    ).fetchone() is not None


def _link(conn: Conn, link: TableLink) -> None:
    names = {
        "table": sql.Identifier(link.table), "column": sql.Identifier(link.column),
        "parent": sql.Identifier(link.parent), "name": sql.Identifier(link.name),
    }
    # A restored backup can name rows of a module that was not in the app at the time.
    conn.execute(sql.SQL(
        "UPDATE {table} SET {column} = NULL WHERE {column} IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM {parent} p WHERE p.id = {table}.{column})"
    ).format(**names))
    conn.execute(sql.SQL(
        "ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY ({column}) REFERENCES {parent}(id) ON DELETE SET NULL"
    ).format(**names))
