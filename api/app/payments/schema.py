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

"""Configurable Native Online Payments via Stripe Checkout REST API."""
from datetime import date
import logging
import re


from ..db import pool
from ..locks import AdvisoryLock
from .. import migrations
from ..rows import Conn

logger = logging.getLogger(__name__)
SCHEMA = """
CREATE TABLE IF NOT EXISTS municipal_bills (
    id               BIGSERIAL PRIMARY KEY,
    reference_number TEXT NOT NULL UNIQUE,
    bill_type        TEXT NOT NULL DEFAULT 'utility',
    account_number   TEXT NOT NULL DEFAULT '',
    payer_name       TEXT NOT NULL DEFAULT '',
    payer_email      TEXT NOT NULL DEFAULT '',
    service_address  TEXT NOT NULL DEFAULT '',
    description      TEXT NOT NULL DEFAULT '',
    amount_due       TEXT NOT NULL DEFAULT '',
    due_date         TEXT NOT NULL DEFAULT '',
    payment_status   TEXT NOT NULL DEFAULT 'unpaid',
    paid_at          TIMESTAMPTZ,
    payment_method   TEXT NOT NULL DEFAULT '',
    payment_ref      TEXT NOT NULL DEFAULT '',
    notes            TEXT NOT NULL DEFAULT '',
    created_by       TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    line_items       JSONB NOT NULL DEFAULT '[]'::jsonb,
    amount_paid      TEXT NOT NULL DEFAULT '',
    late_fee_applied BOOLEAN NOT NULL DEFAULT FALSE,
    dispute_status   TEXT NOT NULL DEFAULT '',
    dispute_notes    TEXT NOT NULL DEFAULT '',
    gl_account_code  TEXT NOT NULL DEFAULT '',
    statement_meta   JSONB NOT NULL DEFAULT '{}'::jsonb,
    mail_provider    TEXT NOT NULL DEFAULT '',
    mail_job_id      TEXT NOT NULL DEFAULT '',
    mail_status      TEXT NOT NULL DEFAULT '',
    mailed_at        TIMESTAMPTZ
);
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS line_items JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS amount_paid TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS late_fee_applied BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS dispute_status TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS dispute_notes TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS gl_account_code TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS statement_meta JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS mail_provider TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS mail_job_id TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS mail_status TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS mailed_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS municipal_bills_ref_idx ON municipal_bills(reference_number);
CREATE INDEX IF NOT EXISTS municipal_bills_acct_idx ON municipal_bills(account_number);
CREATE INDEX IF NOT EXISTS municipal_bills_email_idx ON municipal_bills(LOWER(payer_email));

CREATE TABLE IF NOT EXISTS bill_transactions (
    id              BIGSERIAL PRIMARY KEY,
    bill_id         BIGINT NOT NULL REFERENCES municipal_bills(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL DEFAULT 'payment',
    amount_cents    INTEGER NOT NULL DEFAULT 0,
    payment_method  TEXT NOT NULL DEFAULT '',
    payment_ref     TEXT NOT NULL DEFAULT '',
    reason          TEXT NOT NULL DEFAULT '',
    recorded_by     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS bill_transactions_bill_idx ON bill_transactions(bill_id, id);

CREATE TABLE IF NOT EXISTS billing_automation_settings (
    id                      INTEGER PRIMARY KEY DEFAULT 1,
    auto_late_fees_enabled  BOOLEAN NOT NULL DEFAULT FALSE,
    grace_days              INTEGER NOT NULL DEFAULT 5,
    flat_fee                TEXT NOT NULL DEFAULT '$15.00',
    percent_fee             DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    delinquency_notice_days INTEGER NOT NULL DEFAULT 15,
    send_emails             BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO billing_automation_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS stripe_processed_sessions (
    session_id   TEXT PRIMARY KEY,
    item_type    TEXT NOT NULL DEFAULT '',
    item_id      BIGINT NOT NULL DEFAULT 0,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS unapplied_payments (
    id               BIGSERIAL PRIMARY KEY,
    session_id       TEXT NOT NULL UNIQUE,
    item_type        TEXT NOT NULL DEFAULT '',
    item_id          BIGINT NOT NULL DEFAULT 0,
    bill_type        TEXT NOT NULL DEFAULT '',
    reference_number TEXT NOT NULL DEFAULT '',
    amount_cents     INTEGER NOT NULL DEFAULT 0,
    currency         TEXT NOT NULL DEFAULT '',
    reason           TEXT NOT NULL DEFAULT '',
    status           TEXT NOT NULL DEFAULT 'open',
    resolution       TEXT NOT NULL DEFAULT '',
    resolution_note  TEXT NOT NULL DEFAULT '',
    resolved_by      TEXT NOT NULL DEFAULT '',
    resolved_at      TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

TABLES = """
CREATE TABLE municipal_bills (
    id                BIGSERIAL PRIMARY KEY,
    reference_number  TEXT NOT NULL UNIQUE,
    bill_type         TEXT NOT NULL DEFAULT 'utility'
        CONSTRAINT municipal_bills_bill_type_allowed CHECK (bill_type IN ('utility', 'citation', 'license', 'misc')),
    account_number    TEXT NOT NULL DEFAULT '',
    payer_name        TEXT NOT NULL DEFAULT '',
    payer_email       TEXT NOT NULL DEFAULT '',
    service_address   TEXT NOT NULL DEFAULT '',
    description       TEXT NOT NULL DEFAULT '',
    amount_due_cents  BIGINT
        CONSTRAINT municipal_bills_amount_due_cents_not_negative CHECK (amount_due_cents >= 0),
    due_date          TEXT NOT NULL DEFAULT '',
    payment_status    TEXT NOT NULL DEFAULT 'unpaid'
        CONSTRAINT municipal_bills_payment_status_allowed CHECK (payment_status IN (
            'unpaid', 'partial', 'paid', 'waived', 'refunded', 'rolled_over', 'certified_to_tax'
        )),
    paid_at           TIMESTAMPTZ,
    payment_method    TEXT NOT NULL DEFAULT '',
    payment_ref       TEXT NOT NULL DEFAULT '',
    notes             TEXT NOT NULL DEFAULT '',
    created_by        TEXT NOT NULL DEFAULT '',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    line_items        JSONB NOT NULL DEFAULT '[]'::jsonb,
    amount_paid_cents BIGINT
        CONSTRAINT municipal_bills_amount_paid_cents_not_negative CHECK (amount_paid_cents >= 0),
    late_fee_applied  BOOLEAN NOT NULL DEFAULT FALSE,
    dispute_status    TEXT NOT NULL DEFAULT ''
        CONSTRAINT municipal_bills_dispute_status_allowed CHECK (dispute_status IN (
            '', 'contested', 'upheld', 'dismissed', 'waived'
        )),
    dispute_notes     TEXT NOT NULL DEFAULT '',
    gl_account_code   TEXT NOT NULL DEFAULT '',
    statement_meta    JSONB NOT NULL DEFAULT '{}'::jsonb,
    mail_provider     TEXT NOT NULL DEFAULT '',
    mail_job_id       TEXT NOT NULL DEFAULT '',
    mail_status       TEXT NOT NULL DEFAULT '',
    mailed_at         TIMESTAMPTZ
);
CREATE INDEX municipal_bills_ref_idx ON municipal_bills (reference_number);
CREATE INDEX municipal_bills_acct_idx ON municipal_bills (account_number);
CREATE INDEX municipal_bills_email_idx ON municipal_bills (LOWER(payer_email));
-- Numbers are looked up ignoring case.
CREATE INDEX municipal_bills_ref_upper_idx ON municipal_bills (UPPER(reference_number));
CREATE INDEX municipal_bills_acct_upper_idx ON municipal_bills (UPPER(account_number));

CREATE TABLE bill_transactions (
    id             BIGSERIAL PRIMARY KEY,
    bill_id        BIGINT NOT NULL REFERENCES municipal_bills(id) ON DELETE CASCADE,
    kind           TEXT NOT NULL DEFAULT 'payment'
        CONSTRAINT bill_transactions_kind_allowed CHECK (kind IN ('payment', 'refund', 'void')),
    amount_cents   INTEGER NOT NULL DEFAULT 0
        CONSTRAINT bill_transactions_amount_cents_not_negative CHECK (amount_cents >= 0),
    payment_method TEXT NOT NULL DEFAULT '',
    payment_ref    TEXT NOT NULL DEFAULT '',
    reason         TEXT NOT NULL DEFAULT '',
    recorded_by    TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX bill_transactions_bill_idx ON bill_transactions (bill_id, id);

CREATE TABLE billing_automation_settings (
    id                      INTEGER PRIMARY KEY DEFAULT 1
        CONSTRAINT billing_automation_settings_id_single_row CHECK (id = 1),
    auto_late_fees_enabled  BOOLEAN NOT NULL DEFAULT FALSE,
    grace_days              INTEGER NOT NULL DEFAULT 5,
    flat_fee_cents          BIGINT DEFAULT 1500
        CONSTRAINT billing_automation_settings_flat_fee_cents_not_negative CHECK (flat_fee_cents >= 0),
    percent_fee             NUMERIC NOT NULL DEFAULT 0.0,
    delinquency_notice_days INTEGER NOT NULL DEFAULT 15,
    send_emails             BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE stripe_processed_sessions (
    session_id   TEXT PRIMARY KEY,
    item_type    TEXT NOT NULL DEFAULT '',
    item_id      BIGINT NOT NULL DEFAULT 0,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE unapplied_payments (
    id               BIGSERIAL PRIMARY KEY,
    session_id       TEXT NOT NULL UNIQUE,
    item_type        TEXT NOT NULL DEFAULT '',
    item_id          BIGINT NOT NULL DEFAULT 0,
    bill_type        TEXT NOT NULL DEFAULT '',
    reference_number TEXT NOT NULL DEFAULT '',
    amount_cents     INTEGER NOT NULL DEFAULT 0
        CONSTRAINT unapplied_payments_amount_cents_not_negative CHECK (amount_cents >= 0),
    currency         TEXT NOT NULL DEFAULT '',
    reason           TEXT NOT NULL DEFAULT '',
    status           TEXT NOT NULL DEFAULT 'open'
        CONSTRAINT unapplied_payments_status_allowed CHECK (status IN ('open', 'resolved')),
    resolution       TEXT NOT NULL DEFAULT '',
    resolution_note  TEXT NOT NULL DEFAULT '',
    resolved_by      TEXT NOT NULL DEFAULT '',
    resolved_at      TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

_US_DATE_RE = re.compile(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})$")


def normalize_date(raw: str | None) -> str:
    """Return a typed calendar date as YYYY-MM-DD. Accepts YYYY-MM-DD and US M/D/YYYY; raises ValueError."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    m = _US_DATE_RE.match(cleaned)
    if m:
        year = int(m.group(3))
        parsed = date(year + 2000 if year < 100 else year, int(m.group(1)), int(m.group(2)))
    elif re.match(r"^\d{4}-\d{2}-\d{2}$", cleaned):
        parsed = date.fromisoformat(cleaned)
    else:
        raise ValueError("expected YYYY-MM-DD or MM/DD/YYYY")
    if parsed.year < 1900:
        raise ValueError("year is out of range")
    return parsed.isoformat()


def _backfill_due_dates(conn: Conn) -> None:
    """Rewrite due dates stored as typed (MM/DD/YYYY): late fees only match YYYY-MM-DD."""
    rows = conn.execute(
        "SELECT id, due_date FROM municipal_bills "
        "WHERE due_date ~ '^[[:space:]]*[0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4}[[:space:]]*$' FOR UPDATE"
    ).fetchall()
    for row in rows:
        bill_id = row["id"]
        try:
            clean = normalize_date(row["due_date"])
        except ValueError:
            logger.warning("Bill #%s has an unreadable due date and will not receive late fees", bill_id)
            continue
        conn.execute("UPDATE municipal_bills SET due_date = %s WHERE id = %s", (clean, bill_id))


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.PAYMENTS_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
        _backfill_due_dates(conn)
