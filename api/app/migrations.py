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

"""Versioned per-tenant schema migrations tracked in ``schema_migrations``."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
from .locks import AdvisoryLock
from . import db

logger = logging.getLogger(__name__)

_MIGRATIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


@dataclass(frozen=True)
class Migration:
    """A single ordered, idempotent database migration."""

    version: str
    name: str
    up: str | Callable


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version="0001",
        name="baseline_core_and_modules",
        up="SELECT 1;",
    ),
    Migration(
        version="0002",
        name="audit_log_created_at_index",
        up="CREATE INDEX IF NOT EXISTS idx_core_audit_log_created_at ON core_audit_log (created_at DESC);",
    ),
    Migration(
        version="0003",
        name="core_outbox",
        up="""
CREATE TABLE IF NOT EXISTS core_outbox (
    id              BIGSERIAL PRIMARY KEY,
    kind            TEXT NOT NULL,
    label           TEXT NOT NULL DEFAULT '',
    module_id       TEXT NOT NULL DEFAULT '',
    recipient       TEXT NOT NULL DEFAULT '',
    subject         TEXT NOT NULL DEFAULT '',
    payload         TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'pending',
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT NOT NULL DEFAULT '',
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS core_outbox_due_idx ON core_outbox (next_attempt_at, id) WHERE status = 'pending';
""",
    ),
    Migration(
        version="0004",
        name="late_fee_percent_exact",
        up="ALTER TABLE billing_automation_settings ALTER COLUMN percent_fee TYPE NUMERIC USING percent_fee::numeric;",
    ),
    Migration(
        version="0005",
        name="renewal_and_spot_order_indexes",
        # Looked up by the renewal check (permits/workflow_and_inspections.py) and the
        # order list and period edits (city_calendar/spot_routes.py).
        up="""
CREATE INDEX IF NOT EXISTS permits_renewed_from_idx ON permits (renewed_from_id) WHERE renewed_from_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS spot_orders_period_idx ON spot_orders (period_id);
""",
    ),
    Migration(
        version="0006",
        name="council_submission_submitter_index",
        # Looked up by the submitter's own list and pending count (agendas/council_submissions.py).
        up="CREATE INDEX IF NOT EXISTS council_submissions_submitter_idx ON council_submissions (submitted_by);",
    ),
)


def apply_migrations(conn) -> list[str]:
    """Apply all pending migrations in ``MIGRATIONS`` on the active tenant schema."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.MIGRATIONS_RUN,))
    conn.execute(_MIGRATIONS_TABLE_SQL)
    applied = {
        row[0]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    newly_applied: list[str] = []
    for mig in MIGRATIONS:
        if mig.version in applied:
            continue
        if callable(mig.up):
            mig.up(conn)
        else:
            conn.execute(mig.up)
        conn.execute(
            "INSERT INTO schema_migrations (version, name) VALUES (%s, %s) ON CONFLICT (version) DO NOTHING",
            (mig.version, mig.name),
        )
        newly_applied.append(mig.version)
        logger.info("Applied schema migration %s (%s)", mig.version, mig.name)
    return newly_applied


def run_migrations() -> list[str]:
    """Checkout a tenant-scoped connection and apply pending schema migrations."""

    with db.pool.connection() as conn, conn.transaction():
        return apply_migrations(conn)
