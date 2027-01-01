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

"""The tables of a city: what every city needs, then what each module adds.

Each feature keeps its own in ``TABLES``, as they were first released. Later changes to them are migrations.
"""
from collections.abc import Iterable

from psycopg import sql

from .. import audit, docs, integrations, migrations, registry, sla, subscriptions
from ..accounts import notifications
from ..messages import outbox, webhooks
from ..monitoring import job_runs
from ..subscriptions import newsletter_digests
from ..auth import schema as auth
from ..db.locks import AdvisoryLock
from ..migrations import TABLES_VERSION, version_of
from ..registry.module_parts import TableLink
from ..payments import schema as payments
from ..pdf_accessibility import schema as pdf_accessibility
from ..registry import CivicModule
from ..db.rows import Conn, returned_row
from ..site_settings import schema as site_settings

# In an order in which each finds the tables it refers to.
SHARED_TABLES = "".join(
    part.TABLES
    for part in (
        migrations, site_settings, auth, audit, job_runs, integrations, webhooks, outbox, sla, payments, subscriptions,
        newsletter_digests, docs, notifications, registry, pdf_accessibility,
    )
)
_SHARED_DEFAULTS = (site_settings.add_defaults, auth.add_defaults, payments.add_defaults, pdf_accessibility.add_defaults)


def bring_up_to_date(conn: Conn, modules: Iterable[CivicModule]) -> None:
    """Give the current city every table, migration and first row it does not have yet. Call inside a transaction.

    A new city has none. An existing one lacks those of a module added since it last started.
    """
    modules = list(modules)
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.CITY_TABLES,))
    conn.execute("SET LOCAL statement_timeout = 0")  # an index or a rewrite may take a while on a large city
    recorded = migrations.recorded_versions(conn)
    is_new = TABLES_VERSION not in recorded
    added = [module for module in modules if version_of(module.id, TABLES_VERSION) not in recorded]
    if release := migrations.release_to_install_first(recorded, registry.folded_migrations(modules)):
        raise RuntimeError(migrations.TOO_OLD.format(what="database", first="Install", release=release))
    if is_new:
        conn.execute(SHARED_TABLES)
        migrations.record(conn, TABLES_VERSION, "tables")
        migrations.record_folded(conn, migrations.FOLDED)
    for module in added:
        if module.tables:
            conn.execute(module.tables)
        migrations.record(conn, version_of(module.id, TABLES_VERSION), "tables")
        migrations.record_folded(conn, registry.folded_migrations([module]))
    migrations.apply_migrations(conn, registry.module_migrations(modules))
    link_tables(conn, modules)
    # Last, because this code writes to the tables as the migrations leave them.
    if is_new:
        for add_defaults in _SHARED_DEFAULTS:
            add_defaults(conn)
    for module in added:
        if module.add_defaults:
            module.add_defaults(conn)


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
