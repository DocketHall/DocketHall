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

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
import logging
import re

from psycopg.errors import UndefinedColumn, UndefinedTable

from .constraints import add_constraints, offenders, table_there
from .locks import AdvisoryLock
from .money import read_cents, read_summed_cents
from . import db
from .rows import Conn, returned_row

logger = logging.getLogger(__name__)

_MIGRATIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


# Recorded once a city has every table the startup SQL creates. From then on that SQL is skipped:
# it is frozen, and a later migration may have changed what it describes.
BASELINE_VERSION = "0007"


def baseline_is_frozen(conn: Conn) -> bool:
    """Whether this city's tables have passed the startup SQL and are now changed only by migrations."""
    if returned_row(conn.execute("SELECT to_regclass('schema_migrations')"))[0] is None:
        return False
    return conn.execute("SELECT 1 FROM schema_migrations WHERE version = %s", (BASELINE_VERSION,)).fetchone() is not None


def run_baseline(conn: Conn, *statements: str) -> None:
    """Run a feature's startup SQL, only on a city that has not yet recorded the baseline."""
    if baseline_is_frozen(conn):
        return
    for statement in statements:
        conn.execute(statement)


# Money that was stored as text and is now whole cents: table, old column, new column.
_BILL_MONEY = (
    ("municipal_bills", "amount_due", "amount_due_cents"),
    ("municipal_bills", "amount_paid", "amount_paid_cents"),
    ("billing_automation_settings", "flat_fee", "flat_fee_cents"),
)
_FINE_MONEY = (("complaints", "citation_amount", "citation_amount_cents"),)
TEXT_MONEY_COLUMNS = (*_BILL_MONEY, *_FINE_MONEY)


def stored_cents(text: str | None, where: str) -> int | None:
    """The cents of a stored amount, or ValueError. A sum is added up and noted in the log."""
    try:
        return read_cents(text)
    except ValueError:
        total = read_summed_cents(str(text))
        logger.warning("%s held %r, now stored as its total of %d cents", where, text, total)
        return total


type _TextColumns = tuple[tuple[str, str, str], ...]
type _Amounts = list[tuple[str, str, list[int], list[int | None]]]


def _read_text_money(conn: Conn, columns: _TextColumns, *, lock: bool) -> tuple[_Amounts, list[str]]:
    """The cents for each text column as (table, new column, ids, cents), and the amounts that cannot be read exactly."""
    found, unreadable = [], []
    for table, old, new in columns:
        rows = conn.execute(
            f"SELECT id, {old} AS amount FROM {table} ORDER BY id{' FOR UPDATE' if lock else ''}"
        ).fetchall()
        ids: list[int] = []
        cents: list[int | None] = []
        for row in rows:
            try:
                cents.append(stored_cents(row["amount"], f"{table}.{old} of row {row['id']}"))
                ids.append(row["id"])
            except ValueError:
                unreadable.append(f"{table} id {row['id']}: {old} = {row['amount']!r} is not an exact amount")
        found.append((table, new, ids, cents))
    return found, unreadable


def _unreadable_bills(conn: Conn) -> list[str]:
    return _read_text_money(conn, _BILL_MONEY, lock=False)[1]


def _unreadable_fines(conn: Conn) -> list[str]:
    return _read_text_money(conn, _FINE_MONEY, lock=False)[1]


def _exact_amounts(conn: Conn, columns: _TextColumns) -> _Amounts:
    """The cents for each text column. One that cannot be read exactly stops the upgrade before anything changes."""
    found, unreadable = _read_text_money(conn, columns, lock=True)
    if unreadable:
        listed = "\n  ".join(unreadable[:50])
        raise RuntimeError(
            f"Upgrade stopped: {len(unreadable)} stored amount(s) cannot be read exactly, and none were changed."
            f"\n  {listed}\nCorrect each to a plain amount such as '$150.00' (or '' for none), then start again."
        )
    return found


def _save_cents(conn: Conn, amounts: _Amounts) -> None:
    for table, new, ids, cents in amounts:
        conn.execute(
            f"UPDATE {table} t SET {new} = v.cents FROM unnest(%s::bigint[], %s::bigint[]) AS v(id, cents) "
            "WHERE t.id = v.id",
            (ids, cents),
        )


def _bill_money_to_cents(conn: Conn) -> None:
    """Replace the text amounts on bills and late-fee settings with whole cents."""
    amounts = _exact_amounts(conn, _BILL_MONEY)
    conn.execute("ALTER TABLE municipal_bills ADD COLUMN amount_due_cents BIGINT")
    conn.execute("ALTER TABLE municipal_bills ADD COLUMN amount_paid_cents BIGINT")
    conn.execute("ALTER TABLE billing_automation_settings ADD COLUMN flat_fee_cents BIGINT DEFAULT 1500")
    _save_cents(conn, amounts)
    conn.execute("ALTER TABLE municipal_bills DROP COLUMN amount_due")
    conn.execute("ALTER TABLE municipal_bills DROP COLUMN amount_paid")
    conn.execute("ALTER TABLE billing_automation_settings DROP COLUMN flat_fee")


def _fines_to_cents(conn: Conn) -> None:
    """Replace the text amount of a citation on a complaint with whole cents."""
    amounts = _exact_amounts(conn, _FINE_MONEY)
    conn.execute(
        "ALTER TABLE complaints ADD COLUMN citation_amount_cents BIGINT "
        "CONSTRAINT complaints_citation_amount_cents_not_negative CHECK (citation_amount_cents >= 0)"
    )
    _save_cents(conn, amounts)
    conn.execute("ALTER TABLE complaints DROP COLUMN citation_amount")


@dataclass(frozen=True)
class Migration:
    """A single ordered, idempotent database migration."""

    version: str
    name: str
    up: str | Callable
    # Also run after restoring a backup made before this migration, because it changes the data and not only the tables.
    repeat_on_restore: bool = False
    # What in the stored data would stop it, described. Asked before an upgrade is deployed, so it must only read.
    check: Callable[[Conn], list[str]] | None = None

    def apply(self, conn: Conn) -> None:
        if callable(self.up):
            self.up(conn)
        else:
            conn.execute(self.up)


def _indexes(statements: str) -> Callable[[Conn], None]:
    """Make each index whose table is there. A server without a module's folder does not make that module's tables."""
    tables = re.findall(r"^CREATE INDEX IF NOT EXISTS \w+ ON (\w+) .*;$", statements, re.MULTILINE)
    lines = statements.strip().splitlines()
    if len(tables) != len(lines):
        raise ValueError("Write each index on a line of its own")

    def up(conn: Conn) -> None:
        for table, statement in zip(tables, lines, strict=True):
            if table_there(conn, table):
                conn.execute(statement)

    return up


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
        # Looked up by the renewal check (permits/renewals.py) and the
        # order list and period edits (city_calendar/spot_routes.py).
        up=_indexes("""
CREATE INDEX IF NOT EXISTS permits_renewed_from_idx ON permits (renewed_from_id) WHERE renewed_from_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS spot_orders_period_idx ON spot_orders (period_id);
"""),
    ),
    Migration(
        version="0006",
        name="council_submission_submitter_index",
        # Looked up by the submitter's own list and pending count (agendas/council_submissions.py).
        up="CREATE INDEX IF NOT EXISTS council_submissions_submitter_idx ON council_submissions (submitted_by);",
    ),
    Migration(version=BASELINE_VERSION, name="freeze_startup_schema", up="SELECT 1;"),
    Migration(
        version="0008",
        name="lookup_indexes",
        # Numbers are looked up ignoring case, which the plain unique indexes cannot serve. The rest
        # are searched by account email or by the record they belong to.
        up=_indexes("""
CREATE INDEX IF NOT EXISTS municipal_bills_ref_upper_idx ON municipal_bills (UPPER(reference_number));
CREATE INDEX IF NOT EXISTS municipal_bills_acct_upper_idx ON municipal_bills (UPPER(account_number));
CREATE INDEX IF NOT EXISTS complaints_number_upper_idx ON complaints (UPPER(complaint_number));
CREATE INDEX IF NOT EXISTS permits_number_upper_idx ON permits (UPPER(permit_number));
CREATE INDEX IF NOT EXISTS public_works_orders_number_upper_idx ON public_works_orders (UPPER(work_order_number));
CREATE INDEX IF NOT EXISTS facility_reservations_number_upper_idx ON facility_reservations (UPPER(reservation_number));
CREATE INDEX IF NOT EXISTS program_registrations_number_upper_idx ON program_registrations (UPPER(registration_number));
CREATE INDEX IF NOT EXISTS public_records_requests_number_upper_idx ON public_records_requests (UPPER(request_number));
CREATE INDEX IF NOT EXISTS facility_reservations_email_idx ON facility_reservations (LOWER(requester_email));
CREATE INDEX IF NOT EXISTS public_records_requests_email_idx ON public_records_requests (LOWER(requester_email));
CREATE INDEX IF NOT EXISTS agenda_items_source_item_idx ON agenda_items (source_item_id) WHERE source_item_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS property_surveys_permit_idx ON property_surveys (permit_id) WHERE permit_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS spot_bookings_spot_idx ON spot_bookings (spot_id);
"""),
    ),
    Migration(version="0009", name="bill_money_in_cents", up=_bill_money_to_cents, check=_unreadable_bills),
    Migration(version="0010", name="data_rules", up=add_constraints, check=offenders),
    Migration(
        version="0011",
        name="agenda_packet_queue",
        up="""
CREATE TABLE IF NOT EXISTS agenda_packet_queue (
    agenda_id        BIGINT PRIMARY KEY REFERENCES agendas(id) ON DELETE CASCADE,
    queued_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    next_attempt_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts         INTEGER NOT NULL DEFAULT 0,
    last_error       TEXT NOT NULL DEFAULT ''
);
""",
    ),
    Migration(version="0012", name="citation_fines_in_cents", up=_fines_to_cents, check=_unreadable_fines),
    Migration(
        version="0013",
        name="permit_ai_reviews",
        # Older cities have it already: the assistant made it.
        up="""
CREATE TABLE IF NOT EXISTS permit_ai_reviews (
    id          BIGSERIAL PRIMARY KEY,
    permit_id   BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    check_type  TEXT NOT NULL,
    model       TEXT NOT NULL DEFAULT '',
    report      TEXT NOT NULL,
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS permit_ai_reviews_permit_idx ON permit_ai_reviews (permit_id, id DESC);
""",
    ),
    Migration(
        version="0014",
        name="site_settings_leave_agenda_preferences",
        # site_settings/schema.py has copied them by now.
        up="""
DO $$ BEGIN IF to_regclass('agenda_preferences') IS NOT NULL THEN
    ALTER TABLE agenda_preferences DROP COLUMN city_title;
    ALTER TABLE agenda_preferences DROP COLUMN city_name;
    ALTER TABLE agenda_preferences DROP COLUMN city_timezone;
    ALTER TABLE agenda_preferences DROP COLUMN city_logo_key;
    ALTER TABLE agenda_preferences DROP COLUMN hero_image_key;
    ALTER TABLE agenda_preferences DROP COLUMN backup_reminder_days;
    ALTER TABLE agenda_preferences DROP COLUMN last_backup_at;
    ALTER TABLE agenda_preferences DROP COLUMN alert_enabled;
    ALTER TABLE agenda_preferences DROP COLUMN alert_level;
    ALTER TABLE agenda_preferences DROP COLUMN alert_title;
    ALTER TABLE agenda_preferences DROP COLUMN alert_message;
    ALTER TABLE agenda_preferences DROP COLUMN alert_link_url;
    ALTER TABLE agenda_preferences DROP COLUMN alert_link_label;
    ALTER TABLE agenda_preferences DROP COLUMN footer_text;
    ALTER TABLE agenda_preferences DROP COLUMN footer_important_numbers;
    ALTER TABLE agenda_preferences DROP COLUMN city_website_url;
    ALTER TABLE agenda_preferences DROP COLUMN city_website_label;
    ALTER TABLE agenda_preferences DROP COLUMN directory_url;
    ALTER TABLE agenda_preferences DROP COLUMN directory_label;
    ALTER TABLE agenda_preferences DROP COLUMN theme_primary;
    ALTER TABLE agenda_preferences DROP COLUMN theme_secondary;
    ALTER TABLE agenda_preferences DROP COLUMN theme_tint;
    ALTER TABLE agenda_preferences DROP COLUMN theme_bg;
    ALTER TABLE agenda_preferences DROP COLUMN theme_surface;
    ALTER TABLE agenda_preferences DROP COLUMN theme_header_bg;
    ALTER TABLE agenda_preferences DROP COLUMN theme_footer_bg;
    ALTER TABLE agenda_preferences DROP COLUMN home_heading;
    ALTER TABLE agenda_preferences DROP COLUMN home_intro_body;
    ALTER TABLE agenda_preferences DROP COLUMN home_blog_enabled;
    ALTER TABLE agenda_preferences DROP COLUMN home_blog_count;
    ALTER TABLE agenda_preferences DROP COLUMN home_blog_style;
    ALTER TABLE agenda_preferences DROP COLUMN home_blog_position;
    ALTER TABLE agenda_preferences DROP COLUMN home_blog_heading;
    ALTER TABLE agenda_preferences DROP COLUMN home_hidden_cards;
END IF; END $$;
""",
    ),
)


def of_module(module_id: str, migrations: Iterable[Migration]) -> list[Migration]:
    """A module's migrations as they are recorded: ``garden_plots:0001``, so each module counts from 0001."""
    return [replace(m, version=f"{module_id}:{m.version}") for m in migrations]


def apply_migrations(conn: Conn, of_modules: Iterable[Migration] = ()) -> list[str]:
    """Apply all pending migrations on the active tenant schema: ``MIGRATIONS``, then the modules' own."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.MIGRATIONS_RUN,))
    conn.execute("SET LOCAL statement_timeout = 0")  # an index or a rewrite may take a while on a large city
    conn.execute(_MIGRATIONS_TABLE_SQL)
    applied = {
        row[0]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    newly_applied: list[str] = []
    for mig in (*MIGRATIONS, *of_modules):
        if mig.version in applied:
            continue
        mig.apply(conn)
        conn.execute(
            "INSERT INTO schema_migrations (version, name) VALUES (%s, %s) ON CONFLICT (version) DO NOTHING",
            (mig.version, mig.name),
        )
        newly_applied.append(mig.version)
        logger.info("Applied schema migration %s (%s)", mig.version, mig.name)
    return newly_applied


def run_migrations(of_modules: Iterable[Migration] = ()) -> list[str]:
    """Checkout a tenant-scoped connection and apply pending schema migrations."""

    with db.pool.connection() as conn, conn.transaction():
        return apply_migrations(conn, of_modules)


def stored_problems(conn: Conn, of_modules: Iterable[Migration] = ()) -> list[str]:
    """What in the current city's data would stop a migration it does not have yet. Changes nothing."""
    try:
        with conn.transaction():
            applied = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    except UndefinedTable:
        applied = set()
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
