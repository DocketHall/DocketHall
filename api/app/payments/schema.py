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

from ..db.rows import Conn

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
    due_date          DATE,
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
    gl_account_code   TEXT NOT NULL DEFAULT '',
    notice_held          BOOLEAN NOT NULL DEFAULT FALSE,
    utility_account_id   BIGINT,
    last_notice_on       DATE,
    waived_on_revocation BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX municipal_bills_acct_idx ON municipal_bills (account_number);
CREATE INDEX municipal_bills_email_idx ON municipal_bills (LOWER(payer_email));
-- Numbers are looked up ignoring case.
CREATE INDEX municipal_bills_ref_upper_idx ON municipal_bills (UPPER(reference_number));
CREATE INDEX municipal_bills_acct_upper_idx ON municipal_bills (UPPER(account_number));
CREATE INDEX municipal_bills_utility_account_idx ON municipal_bills (utility_account_id);

-- What only citations and utility statements have.
CREATE TABLE citation_bills (
    bill_id               BIGINT PRIMARY KEY REFERENCES municipal_bills(id) ON DELETE CASCADE,
    citation_fine_cents   BIGINT,
    dispute_status        TEXT NOT NULL DEFAULT ''
        CONSTRAINT citation_bills_dispute_status_allowed CHECK (dispute_status IN (
            '', 'contested', 'upheld', 'dismissed', 'waived'
        )),
    dispute_notes         TEXT NOT NULL DEFAULT '',
    dispute_contact_email TEXT NOT NULL DEFAULT '',
    dispute_contact_phone TEXT NOT NULL DEFAULT ''
);

CREATE TABLE utility_statements (
    bill_id              BIGINT PRIMARY KEY REFERENCES municipal_bills(id) ON DELETE CASCADE,
    statement_meta       JSONB NOT NULL DEFAULT '{}'::jsonb,
    batch_id             TEXT NOT NULL DEFAULT '',
    -- The later statement that carries what was unpaid of this one.
    rolled_into          BIGINT REFERENCES municipal_bills(id) ON DELETE SET NULL,
    -- What this statement took over from the account. NULL on one from before that was kept.
    carried_from         BIGINT,
    carried_debt_cents   BIGINT,
    carried_credit_cents BIGINT,
    carried_off_cents    BIGINT,
    credit_given_cents   BIGINT NOT NULL DEFAULT 0,
    mail_provider        TEXT NOT NULL DEFAULT '',
    mail_job_id          TEXT NOT NULL DEFAULT '',
    mail_status          TEXT NOT NULL DEFAULT '',
    mailed_at            TIMESTAMPTZ
);
CREATE INDEX utility_statements_batch_idx ON utility_statements (batch_id) WHERE batch_id <> '';
CREATE INDEX utility_statements_rolled_into_idx ON utility_statements (rolled_into);
CREATE INDEX utility_statements_carried_from_idx ON utility_statements (carried_from);
CREATE INDEX utility_statements_mail_job_idx ON utility_statements (mail_job_id) WHERE mail_job_id <> '';

CREATE TABLE bill_transactions (
    id             BIGSERIAL PRIMARY KEY,
    bill_id        BIGINT NOT NULL REFERENCES municipal_bills(id) ON DELETE CASCADE,
    kind           TEXT NOT NULL DEFAULT 'payment'
        CONSTRAINT bill_transactions_kind_allowed CHECK (kind IN ('payment', 'refund', 'void', 'moved_out', 'moved_in')),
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

CREATE TABLE payment_reversals (
    id               BIGSERIAL PRIMARY KEY,
    stripe_id        TEXT NOT NULL UNIQUE,
    kind             TEXT NOT NULL
        CONSTRAINT payment_reversals_kind_allowed CHECK (kind IN ('dispute', 'refund', 'refund_failed')),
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
"""


def add_defaults(conn: Conn) -> None:
    conn.execute("INSERT INTO billing_automation_settings (id) VALUES (1)")
