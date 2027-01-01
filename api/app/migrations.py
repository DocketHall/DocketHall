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

"""Changes to the tables of cities that already exist, recorded for each city in ``schema_migrations``.

A new city gets the ``TABLES`` of each feature (new_city.py), recorded as version ``0000``, and then every migration, as
an existing city does.

Old migrations are folded: their changes move into ``TABLES`` and their versions into ``FOLDED``, or ``folded`` of the
module. A new city records those with ``0000``. A database that lacks one is too old and is refused. The steps are in
docs/RELEASE_PROCESS.md.
"""
from __future__ import annotations

from collections.abc import Iterable
import logging

from psycopg.errors import UndefinedColumn, UndefinedTable

from .schema_changes.migration import TABLES_VERSION, Folded, Migration, folded_of_module as folded_of_module, of_module as of_module, version_of as version_of
from .payments.migrations import BillParts
from .db.rows import Conn, returned_row
from .schema_changes.text_to_dates import TextToDates

logger = logging.getLogger(__name__)

TABLES = """
CREATE TABLE schema_migrations (
    version    TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE storage_removals (
    object_key      TEXT PRIMARY KEY,
    queued_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts        INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_error      TEXT NOT NULL DEFAULT ''
);
"""

FROM_EARLIER_VERSION = (
    "This database was made by an earlier version of DocketHall that this version cannot update. Nothing was changed. "
    "Set the city up again with an empty database, or keep using the earlier version."
)

TOO_OLD = (
    "This {what} is too old for this version of DocketHall to use directly. Nothing was changed. "
    "{first} release {release} first, then upgrade to this version."
)


# Changes to the shared tables, numbered from "0001". Never change one that has been released: add another.
MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version="0001",
        name="personal_access_tokens",
        up="""
        CREATE TABLE IF NOT EXISTS personal_access_tokens (
            id           BIGSERIAL PRIMARY KEY,
            user_id      BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name         TEXT NOT NULL,
            token_prefix TEXT NOT NULL,
            token_hash   TEXT NOT NULL UNIQUE,
            scopes       JSONB NOT NULL DEFAULT '[]'::jsonb,
            access_mode  TEXT NOT NULL DEFAULT 'read'
                CONSTRAINT personal_access_tokens_access_mode_allowed CHECK (access_mode IN ('read', 'read_write')),
            expires_at   TIMESTAMPTZ NOT NULL,
            last_used_at TIMESTAMPTZ,
            last_used_ip TEXT NOT NULL DEFAULT '',
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            revoked_at   TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS personal_access_tokens_user_id_idx ON personal_access_tokens (user_id);
        """,
    ),
    TextToDates(
        version="0002",
        name="bill_due_dates",
        columns=(("municipal_bills", "due_date"),),
    ),
    BillParts(version="0003", name="bills_by_type"),
    Migration(
        version="0004",
        name="proofs_of_residency",
        up="""
        ALTER TABLE address_verifications
            ADD CONSTRAINT address_verifications_proof_kind_allowed CHECK (proof_kind IN ('utility_bill', 'lease', 'tax_statement', 'photo_id', 'other'));
        """,
    ),
    Migration(
        version="0005",
        name="daily_jobs_by_date",
        # A job that ran today, before the upgrade, does not run again today.
        up="""
        ALTER TABLE core_job_runs ADD COLUMN run_on DATE, ADD COLUMN tries INTEGER NOT NULL DEFAULT 0;
        UPDATE core_job_runs SET run_on = last_run_at::date, tries = 1;
        """,
    ),
)


# Folded migrations of the shared tables, oldest first. Never take one out.
FOLDED: tuple[Folded, ...] = ()


def _tables_version(version: str) -> str:
    """What is recorded when the tables that a migration belongs to are made: ``garden_plots:0000`` for its ``0003``."""
    module_id, colon, _ = version.rpartition(":")
    return f"{module_id}{colon}{TABLES_VERSION}"


def release_to_install_first(recorded: set[str], folded_of_modules: Iterable[Folded] = ()) -> str | None:
    """The release that must come before this one where only these versions are recorded, or None.

    Tables that are not there yet are made as they are now, so nothing is missing from those.
    """
    needed = [
        folded.last_release
        for folded in (*FOLDED, *folded_of_modules)
        if any(v not in recorded and _tables_version(v) in recorded for v in folded.versions)
    ]
    # A later one may itself refuse what lacks the oldest.
    return min(needed, key=lambda release: [int(part) for part in release.removeprefix("v").split(".")], default=None)


def recorded_versions(conn: Conn) -> set[str]:
    """What the current city has. Nothing in a new one."""
    if not returned_row(conn.execute("SELECT to_regclass('schema_migrations') IS NOT NULL AS found"))["found"]:
        return set()
    return {row["version"] for row in conn.execute("SELECT version FROM schema_migrations").fetchall()}


def record(conn: Conn, version: str, name: str) -> None:
    conn.execute("INSERT INTO schema_migrations (version, name) VALUES (%s, %s)", (version, name))


def record_folded(conn: Conn, folded: Iterable[Folded]) -> None:
    """Tables made now already have these changes."""
    for version in (v for f in folded for v in f.versions):
        record(conn, version, "part of the tables")


def is_from_earlier_version(conn: Conn) -> bool:
    """Whether the current city has tables from before ``0000`` was recorded."""
    has_tables = returned_row(conn.execute(
        "SELECT to_regclass('users') IS NOT NULL OR to_regclass('schema_migrations') IS NOT NULL AS found"
    ))["found"]
    return has_tables and TABLES_VERSION not in recorded_versions(conn)


def refusal(conn: Conn, folded_of_modules: Iterable[Folded] = ()) -> str | None:
    """Why this version cannot update the current city's database, or None if it can."""
    if is_from_earlier_version(conn):
        return FROM_EARLIER_VERSION
    if release := release_to_install_first(recorded_versions(conn), folded_of_modules):
        return TOO_OLD.format(what="database", first="Install", release=release)
    return None


def apply_migrations(conn: Conn, of_modules: Iterable[Migration] = ()) -> list[str]:
    """Apply what the current city does not have yet: ``MIGRATIONS``, then the modules' own."""
    applied = recorded_versions(conn)
    newly_applied: list[str] = []
    for mig in (*MIGRATIONS, *of_modules):
        if mig.version in applied:
            continue
        mig.apply(conn)
        record(conn, mig.version, mig.name)
        newly_applied.append(mig.version)
        logger.info("Applied schema migration %s (%s)", mig.version, mig.name)
    return newly_applied


def stored_problems(
    conn: Conn, of_modules: Iterable[Migration] = (), folded_of_modules: Iterable[Folded] = ()
) -> list[str]:
    """What in the current city's data would stop a migration it does not have yet. Changes nothing."""
    if refused := refusal(conn, folded_of_modules):
        return [refused]
    applied = recorded_versions(conn)
    found: list[str] = []
    for mig in (*MIGRATIONS, *of_modules):
        if mig.version in applied or mig.check is None:
            continue
        try:
            with conn.transaction():
                found += mig.check(conn)
        except (UndefinedColumn, UndefinedTable):
            # An earlier migration makes what it reads, so there is no stored data to check yet.
            logger.info("Migration %s was not checked: its tables are not there yet", mig.version)
    return found
