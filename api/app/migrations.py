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

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
import logging

from psycopg.errors import UndefinedColumn, UndefinedTable

from .crypto import encrypt_secret
from .rows import Conn, returned_row

logger = logging.getLogger(__name__)

TABLES = """
CREATE TABLE schema_migrations (
    version    TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

# Recorded when the tables themselves are made: ``0000`` for the shared ones, ``garden_plots:0000`` for a module's.
TABLES_VERSION = "0000"

FROM_EARLIER_VERSION = (
    "This database was made by an earlier version of DocketHall that this version cannot update. Nothing was changed. "
    "Set the city up again with an empty database, or keep using the earlier version."
)

TOO_OLD = (
    "This {what} is too old for this version of DocketHall to use directly. Nothing was changed. "
    "{first} release {release} first, then upgrade to this version."
)


@dataclass(frozen=True)
class Migration:
    """A single ordered database migration."""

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

    def make_way(self, conn: Conn) -> None:
        """Take away what would refuse rows from before this migration, just before a restore puts them in.

        Only for one with ``repeat_on_restore``: ``apply`` then puts it back.
        """


def _encrypt_stored_secrets(conn: Conn) -> None:
    """Some earlier versions saved passwords and keys as they were typed."""
    for row in conn.execute(
        "SELECT provider, api_key FROM core_integrations WHERE btrim(api_key) <> '' AND api_key NOT LIKE 'enc:v1:%' FOR UPDATE"
    ).fetchall():
        conn.execute(
            "UPDATE core_integrations SET api_key = %s WHERE provider = %s",
            (encrypt_secret(row["api_key"].strip()), row["provider"]),
        )
    for row in conn.execute(
        "SELECT i.provider, s.name, i.config->>s.name AS value FROM core_integrations i "
        "CROSS JOIN (VALUES ('webhook_secret'), ('archive_password')) AS s(name) "
        "WHERE btrim(i.config->>s.name) <> '' AND i.config->>s.name NOT LIKE 'enc:v1:%' FOR UPDATE OF i"
    ).fetchall():
        conn.execute(
            "UPDATE core_integrations SET config = jsonb_set(config, ARRAY[%s::text], to_jsonb(%s::text)) WHERE provider = %s",
            (row["name"], encrypt_secret(row["value"]), row["provider"]),
        )
    for row in conn.execute(
        "SELECT id, secret FROM outbound_webhooks WHERE btrim(secret) <> '' AND secret NOT LIKE 'enc:v1:%' FOR UPDATE"
    ).fetchall():
        conn.execute("UPDATE outbound_webhooks SET secret = %s WHERE id = %s", (encrypt_secret(row["secret"]), row["id"]))
    for row in conn.execute(
        "SELECT id, totp_secret FROM users WHERE btrim(totp_secret) <> '' AND totp_secret NOT LIKE 'enc:v1:%' FOR UPDATE"
    ).fetchall():
        conn.execute("UPDATE users SET totp_secret = %s WHERE id = %s", (encrypt_secret(row["totp_secret"]), row["id"]))


# What was public before first publications were noted. A table is missing where the city lacks that module.
_NOTE_WHAT_IS_PUBLIC = """
DO $$
DECLARE place RECORD;
BEGIN
    FOR place IN SELECT * FROM (VALUES
        ('notices', 'city_notices', 'is_published'),
        ('blog', 'blog_posts', 'is_published AND pending_announcement = '''''),
        ('records', 'repository_documents', 'is_public'),
        ('agendas', 'agendas', 'finalized_at IS NOT NULL')
    ) AS v(topic, tbl, public) LOOP
        IF to_regclass(place.tbl) IS NOT NULL THEN
            EXECUTE format(
                'INSERT INTO first_publications (topic, item_id) SELECT %L, id FROM %I WHERE ' || place.public
                || ' ON CONFLICT DO NOTHING', place.topic, place.tbl);
        END IF;
    END LOOP;
END $$
"""


# Changes to the shared tables, numbered from "0001". Never change one that has been released: add another.
MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0001",
        "billing_permission",
        # settings.manage used to open every bill and utility account. Whoever was given it by hand keeps that access,
        # now as a permission of its own that an administrator can see and take away.
        """
        UPDATE users SET permissions = permissions || '["billing.manage"]'::jsonb
        WHERE permissions ? 'settings.manage' AND NOT permissions ? 'billing.manage'
        """,
        repeat_on_restore=True,
    ),
    Migration(
        "0002",
        "payment_reversals",
        # Payments disputed with the card company, or refunded in Stripe, that staff have to follow up.
        """
        CREATE TABLE payment_reversals (
            id               BIGSERIAL PRIMARY KEY,
            stripe_id        TEXT NOT NULL UNIQUE,
            kind             TEXT NOT NULL
                CONSTRAINT payment_reversals_kind_allowed CHECK (kind IN ('dispute', 'refund')),
            session_id       TEXT NOT NULL DEFAULT '',
            item_type        TEXT NOT NULL DEFAULT '',
            item_id          BIGINT NOT NULL DEFAULT 0,
            bill_type        TEXT NOT NULL DEFAULT '',
            reference_number TEXT NOT NULL DEFAULT '',
            amount_cents     BIGINT NOT NULL DEFAULT 0
                CONSTRAINT payment_reversals_amount_cents_not_negative CHECK (amount_cents >= 0),
            currency         TEXT NOT NULL DEFAULT '',
            reason           TEXT NOT NULL DEFAULT '',
            status           TEXT NOT NULL DEFAULT 'open'
                CONSTRAINT payment_reversals_status_allowed CHECK (status IN ('open', 'resolved')),
            resolution_note  TEXT NOT NULL DEFAULT '',
            resolved_by      TEXT NOT NULL DEFAULT '',
            resolved_at      TIMESTAMPTZ,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """,
    ),
    Migration("0003", "encrypt_stored_secrets", _encrypt_stored_secrets, repeat_on_restore=True),
    Migration(
        "0004",
        "pdf_conversions_and_repairs",
        # What the automatic conversion of a PDF produced, so that it cannot be published unread, and which file each
        # repair made, so that a kept original is known to be the same document.
        """
        CREATE TABLE pdf_conversions (
            source_type   TEXT NOT NULL,
            source_id     BIGINT NOT NULL,
            html_sha256   TEXT NOT NULL,
            source_sha256 TEXT NOT NULL,
            used_ocr      BOOLEAN NOT NULL DEFAULT FALSE,
            warnings      JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (source_type, source_id, html_sha256)
        );
        ALTER TABLE pdf_original_versions ADD COLUMN repaired_sha256 TEXT NOT NULL DEFAULT '';
        """,
    ),
    Migration(
        "0005",
        "saved_contact_details",
        # What people keep on their account to fill in forms (saved_contact.py). Nobody has checked it.
        """
        ALTER TABLE users ADD COLUMN phone TEXT NOT NULL DEFAULT '';
        ALTER TABLE users ADD COLUMN preferred_contact TEXT NOT NULL DEFAULT ''
            CONSTRAINT users_preferred_contact_allowed CHECK (preferred_contact IN ('', 'email', 'phone', 'text'));
        CREATE TABLE user_addresses (
            id         BIGSERIAL PRIMARY KEY,
            user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            label      TEXT NOT NULL,
            line1      TEXT NOT NULL,
            line2      TEXT NOT NULL DEFAULT '',
            city       TEXT NOT NULL,
            state      TEXT NOT NULL,
            zip_code   TEXT NOT NULL,
            connection TEXT NOT NULL
                CONSTRAINT user_addresses_connection_allowed
                CHECK (connection IN ('owner', 'renter', 'manager', 'business', 'other')),
            is_mailing BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX user_addresses_user_id_idx ON user_addresses (user_id);
        CREATE UNIQUE INDEX user_addresses_one_mailing_uniq ON user_addresses (user_id) WHERE is_mailing;
        """,
    ),
    Migration(
        "0006",
        "bill_dispute_contact",
        # How to reach the person who contested a citation, as they typed it. Never a proof of who owns the bill.
        """
        ALTER TABLE municipal_bills ADD COLUMN dispute_contact_email TEXT NOT NULL DEFAULT '';
        ALTER TABLE municipal_bills ADD COLUMN dispute_contact_phone TEXT NOT NULL DEFAULT '';
        """,
    ),
    Migration(
        "0007",
        "verified_addresses",
        # Which addresses staff have checked, and whom the city counts as a resident (residency.py). A request outlives
        # its address, without the proof, so that the city can tell who decided what.
        """
        CREATE TABLE residency_settings (
            id              INTEGER PRIMARY KEY DEFAULT 1
                CONSTRAINT residency_settings_id_single_row CHECK (id = 1),
            enabled         BOOLEAN NOT NULL DEFAULT FALSE,
            connections     TEXT[] NOT NULL DEFAULT '{owner,renter}',
            must_live_there BOOLEAN NOT NULL DEFAULT TRUE,
            owner_years     INTEGER NOT NULL DEFAULT 3
                CONSTRAINT residency_settings_owner_years_allowed CHECK (owner_years BETWEEN 1 AND 10),
            renter_years    INTEGER NOT NULL DEFAULT 1
                CONSTRAINT residency_settings_renter_years_allowed CHECK (renter_years BETWEEN 1 AND 10),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE address_verifications (
            id              BIGSERIAL PRIMARY KEY,
            user_id         BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            address_id      BIGINT REFERENCES user_addresses(id) ON DELETE SET NULL,
            address_text    TEXT NOT NULL,
            household_key   TEXT NOT NULL,
            connection      TEXT NOT NULL,
            lives_there     BOOLEAN NOT NULL DEFAULT FALSE,
            status          TEXT NOT NULL DEFAULT 'waiting'
                CONSTRAINT address_verifications_status_allowed
                CHECK (status IN ('waiting', 'approved', 'declined', 'ended', 'cancelled')),
            proof_kind      TEXT NOT NULL,
            proof_file_key  TEXT NOT NULL DEFAULT '',
            proof_file_name TEXT NOT NULL DEFAULT '',
            reason          TEXT NOT NULL DEFAULT '',
            requested_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            decided_by      TEXT NOT NULL DEFAULT '',
            decided_at      TIMESTAMPTZ,
            expires_on      DATE
        );
        CREATE INDEX address_verifications_user_idx ON address_verifications (user_id);
        CREATE INDEX address_verifications_household_idx ON address_verifications (household_key) WHERE status = 'approved';
        CREATE UNIQUE INDEX address_verifications_one_waiting_uniq ON address_verifications (address_id) WHERE status = 'waiting';
        CREATE UNIQUE INDEX address_verifications_one_approved_uniq ON address_verifications (address_id) WHERE status = 'approved';
        """,
    ),
    Migration(
        "0008",
        "office_address_and_phone",
        # Printed under the city's name on letters, certificates and receipts (pdf/letterhead.py).
        """
        ALTER TABLE site_settings ADD COLUMN office_address TEXT NOT NULL DEFAULT '';
        ALTER TABLE site_settings ADD COLUMN office_phone TEXT NOT NULL DEFAULT '';
        """,
    ),
    Migration(
        "0009",
        "reconfirm_preexisting_document_exemptions",
        # What must be confirmed for a preexisting document became wider. An answer to the narrower question does not
        # answer this one, so each such exemption ends. The audit log keeps what was confirmed, and by whom. Those
        # confirmed since are told apart by the name of the condition.
        """
        INSERT INTO core_audit_log (actor_username, action, target_type, target_id, summary)
        SELECT 'system', 'pdf.exemption_withdrawn', source_type, source_id::text,
               format('Removed the preexisting document exemption of %s #%s because its conditions changed. Staff must '
                      'decide again. It was last saved by %s, with the reason: %s', source_type, source_id, updated_by, exempt_reason)
        FROM pdf_triage_status
        WHERE triage_status = 'archived_exempt' AND exemption_type = 'preexisting_document'
          AND NOT conditions ? 'not_used_and_not_instructions'
        ORDER BY source_type, source_id;
        UPDATE pdf_triage_status
        SET triage_status = 'archive_candidate', exempt_reason = '', updated_by = 'system:confirm-again', updated_at = now()
        WHERE triage_status = 'archived_exempt' AND exemption_type = 'preexisting_document'
          AND NOT conditions ? 'not_used_and_not_instructions';
        """,
        repeat_on_restore=True,
    ),
    Migration(
        "0010",
        "failed_refunds",
        # A refund that Stripe later could not send is listed for staff like a dispute.
        """
        ALTER TABLE payment_reversals DROP CONSTRAINT payment_reversals_kind_allowed;
        ALTER TABLE payment_reversals ADD CONSTRAINT payment_reversals_kind_allowed
            CHECK (kind IN ('dispute', 'refund', 'refund_failed'));
        """,
    ),
    Migration(
        "0011",
        "storage_removals",
        # Files that could not be deleted when their records were, to be tried again (storage/removals.py).
        """
        CREATE TABLE storage_removals (
            object_key      TEXT PRIMARY KEY,
            queued_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            attempts        INTEGER NOT NULL DEFAULT 0,
            next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            last_error      TEXT NOT NULL DEFAULT ''
        );
        """,
    ),
    Migration(
        "0012",
        "compliance_date_of_smaller_cities",
        # The ADA rule's date for a government with fewer than 50,000 people, which is who uses DocketHall. A date in
        # settings that somebody has saved stays as it is.
        """
        ALTER TABLE pdf_accessibility_settings ALTER COLUMN compliance_date SET DEFAULT '2028-04-26';
        UPDATE pdf_accessibility_settings SET compliance_date = '2028-04-26'
        WHERE compliance_date = '2027-04-26' AND updated_by = '';
        """,
        repeat_on_restore=True,
    ),
    Migration(
        "0013",
        "bills_not_emailed_yet",
        # Whether the payer's email about the bill waits for staff to send it. Bills made before this were emailed at once.
        "ALTER TABLE municipal_bills ADD COLUMN notice_held BOOLEAN NOT NULL DEFAULT FALSE",
    ),
    Migration(
        "0014",
        "records_law_name",
        # What people here call the law on public records, shown on the request form. Each state has its own.
        "ALTER TABLE site_settings ADD COLUMN records_law_name TEXT NOT NULL DEFAULT ''",
    ),
    Migration(
        "0015",
        "work_order_permission",
        # complaints.manage used to open work orders and assets too. Whoever was given it by hand keeps them. Deleting
        # for good and changing the 311 settings are now given separately, by an administrator.
        """
        UPDATE users SET permissions = permissions || '["complaints.work_orders"]'::jsonb
        WHERE permissions ? 'complaints.manage' AND NOT permissions ? 'complaints.work_orders'
        """,
        repeat_on_restore=True,
    ),
    Migration(
        "0016",
        "subscription_unsubscribed_at",
        # Tells an address that asked to stop from one that never opened its confirmation link.
        "ALTER TABLE public_subscriptions ADD COLUMN unsubscribed_at TIMESTAMPTZ",
    ),
    Migration(
        "0017",
        "first_publications",
        # What the public could once read, so that publishing it again emails nobody a second time (announcements.py).
        """
        CREATE TABLE first_publications (
            topic        TEXT NOT NULL,
            item_id      BIGINT NOT NULL,
            published_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (topic, item_id)
        );
        """,
    ),
    Migration("0018", "note_what_is_public_already", _NOTE_WHAT_IS_PUBLIC, repeat_on_restore=True),
    Migration(
        "0019",
        "payments_moved_between_statements",
        # What was paid of an older statement on a later one, once the later one is undone (payments/carried_debt.py).
        """
        ALTER TABLE bill_transactions DROP CONSTRAINT bill_transactions_kind_allowed;
        ALTER TABLE bill_transactions ADD CONSTRAINT bill_transactions_kind_allowed
            CHECK (kind IN ('payment', 'refund', 'void', 'moved_out', 'moved_in'));
        """,
    ),
    Migration(
        "0020",
        "newsletter_issues",
        """
        CREATE TABLE IF NOT EXISTS newsletter_issues (
            id              BIGSERIAL PRIMARY KEY,
            slug            TEXT NOT NULL UNIQUE,
            topic           TEXT NOT NULL DEFAULT 'announcements',
            subject         TEXT NOT NULL,
            subtitle        TEXT NOT NULL DEFAULT '',
            window_start    DATE NOT NULL,
            window_end      DATE NOT NULL,
            sections_json   JSONB NOT NULL DEFAULT '[]'::jsonb,
            rendered_html   TEXT NOT NULL DEFAULT '',
            rendered_text   TEXT NOT NULL DEFAULT '',
            status          TEXT NOT NULL DEFAULT 'draft'
                CONSTRAINT newsletter_issues_status_allowed CHECK (status IN ('draft', 'scheduled', 'sent')),
            scheduled_for   TIMESTAMPTZ,
            sent_at         TIMESTAMPTZ,
            recipient_count INTEGER NOT NULL DEFAULT 0,
            created_by      TEXT NOT NULL DEFAULT '',
            sent_by         TEXT NOT NULL DEFAULT '',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS newsletter_issues_status_idx ON newsletter_issues (status, window_start DESC);
        """,
    ),
)


@dataclass(frozen=True)
class Folded:
    """Migrations that are now part of ``TABLES``."""

    versions: tuple[str, ...]
    # The last release that still had them as migrations: what an older city installs first, such as "v2.9.0".
    last_release: str


# Folded migrations of the shared tables, oldest first. Never take one out.
FOLDED: tuple[Folded, ...] = ()


def version_of(module_id: str, version: str) -> str:
    """How a module's version is recorded: ``garden_plots:0001``, so that each module counts from 0001."""
    return f"{module_id}:{version}"


def of_module(module_id: str, migrations: Iterable[Migration]) -> list[Migration]:
    """A module's migrations as they are recorded."""
    return [replace(m, version=version_of(module_id, m.version)) for m in migrations]


def folded_of_module(module_id: str, folded: Iterable[Folded]) -> list[Folded]:
    """A module's folded migrations as they are recorded."""
    return [replace(f, versions=tuple(version_of(module_id, v) for v in f.versions)) for f in folded]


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
