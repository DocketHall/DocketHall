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

"""The tables of Utility Billing."""

from ...migrations import Migration
from ...payments.bill_queries import give_bills_their_account, remember_where_carried_from
from ...schema_changes.text_to_cents import OldAmount, TextToCents, amount_or_credit, one_amount
from ...schema_changes.text_to_dates import TextToDates
from ...db.rows import Conn

TABLES = """
CREATE TABLE utility_billing_settings (
    id                     INTEGER PRIMARY KEY DEFAULT 1
        CONSTRAINT utility_billing_settings_id_single_row CHECK (id = 1),
    utility_name           TEXT NOT NULL DEFAULT '',
    utility_address_line1  TEXT NOT NULL DEFAULT '',
    utility_address_line2  TEXT NOT NULL DEFAULT '',
    billing_phone          TEXT NOT NULL DEFAULT '',
    water_emergency_phone  TEXT NOT NULL DEFAULT '',
    sewer_emergency_phone  TEXT NOT NULL DEFAULT '',
    payable_to             TEXT NOT NULL DEFAULT '',
    remit_to_name          TEXT NOT NULL DEFAULT '',
    remit_to_address_line1 TEXT NOT NULL DEFAULT '',
    remit_to_address_line2 TEXT NOT NULL DEFAULT '',
    promo_notice           TEXT NOT NULL DEFAULT '',
    late_fee_mode          TEXT NOT NULL DEFAULT 'percent'
        CONSTRAINT utility_billing_settings_late_fee_mode_allowed CHECK (late_fee_mode IN (
            'percent', 'flat', 'both'
        )),
    late_penalty_pct       NUMERIC(6, 2) NOT NULL DEFAULT 5.00,
    late_fee_flat          NUMERIC(12, 2) NOT NULL DEFAULT 0,
    late_fee_grace_days    INTEGER NOT NULL DEFAULT 0,
    tax_cert_min_balance   NUMERIC(12, 2) NOT NULL DEFAULT 0,
    tax_cert_cutoff_month  INTEGER NOT NULL DEFAULT 11,
    tax_cert_admin_fee     NUMERIC(12, 2) NOT NULL DEFAULT 0,
    tax_cert_county_name   TEXT NOT NULL DEFAULT '',
    water_rate_per_unit    NUMERIC(12, 6) NOT NULL DEFAULT 0,
    water_unit_divisor     NUMERIC(12, 4) NOT NULL DEFAULT 1000,
    water_min_charge       NUMERIC(12, 2) NOT NULL DEFAULT 0,
    water_tiers            JSONB NOT NULL DEFAULT '[]'::jsonb,
    sewer_rate_per_unit    NUMERIC(12, 6) NOT NULL DEFAULT 0,
    sewer_unit_divisor     NUMERIC(12, 4) NOT NULL DEFAULT 1000,
    sewer_min_charge       NUMERIC(12, 2) NOT NULL DEFAULT 0,
    fixed_charges          JSONB NOT NULL DEFAULT '[]'::jsonb,
    gl_account_code        TEXT NOT NULL DEFAULT '4000-UTIL',
    outside_rates          JSONB,
    water_zero_ok          BOOLEAN NOT NULL DEFAULT FALSE,
    sewer_zero_ok          BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE utility_accounts (
    id                          BIGSERIAL PRIMARY KEY,
    account_number              TEXT NOT NULL UNIQUE,
    customer_name               TEXT NOT NULL DEFAULT '',
    customer_email              TEXT NOT NULL DEFAULT '',
    mailing_address_line1       TEXT NOT NULL DEFAULT '',
    mailing_address_line2       TEXT NOT NULL DEFAULT '',
    mailing_city                TEXT NOT NULL DEFAULT '',
    mailing_state               TEXT NOT NULL DEFAULT '',
    mailing_zip                 TEXT NOT NULL DEFAULT '',
    paperless_only              BOOLEAN NOT NULL DEFAULT FALSE,
    service_address             TEXT NOT NULL DEFAULT '',
    billing_cycle               TEXT NOT NULL DEFAULT '1',
    meter_id                    TEXT NOT NULL DEFAULT '',
    last_read_date              TEXT NOT NULL DEFAULT '',
    last_read_value             NUMERIC(14, 2) NOT NULL DEFAULT 0,
    previous_balance            NUMERIC(12, 2) NOT NULL DEFAULT 0,
    gl_account_code             TEXT NOT NULL DEFAULT '',
    notes                       TEXT NOT NULL DEFAULT '',
    status                      TEXT NOT NULL DEFAULT 'active'
        CONSTRAINT utility_accounts_status_allowed CHECK (status IN ('active', 'pending', 'closed')),
    parcel_id                   TEXT NOT NULL DEFAULT '',
    opened_at                   TIMESTAMPTZ,
    closed_at                   TIMESTAMPTZ,
    transferred_from_account_id BIGINT REFERENCES utility_accounts(id) ON DELETE SET NULL,
    tax_certified_year          INTEGER,
    tax_certified_at            TIMESTAMPTZ,
    applicant_user_id           BIGINT REFERENCES users(id) ON DELETE SET NULL,
    outside_city                BOOLEAN NOT NULL DEFAULT FALSE,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX utility_accounts_account_number_upper_idx ON utility_accounts (UPPER(account_number));
CREATE INDEX utility_accounts_meter_idx ON utility_accounts (meter_id);
CREATE INDEX utility_accounts_status_idx ON utility_accounts (status);
CREATE INDEX utility_accounts_transferred_from_account_idx ON utility_accounts (transferred_from_account_id) WHERE transferred_from_account_id IS NOT NULL;
CREATE INDEX utility_accounts_applicant_user_idx ON utility_accounts (applicant_user_id) WHERE applicant_user_id IS NOT NULL;

CREATE TABLE utility_tax_certifications (
    id              BIGSERIAL PRIMARY KEY,
    tax_year        INTEGER NOT NULL,
    account_id      BIGINT NOT NULL REFERENCES utility_accounts(id) ON DELETE RESTRICT,
    account_number  TEXT NOT NULL,
    parcel_id       TEXT NOT NULL DEFAULT '',
    service_address TEXT NOT NULL DEFAULT '',
    customer_name   TEXT NOT NULL DEFAULT '',
    account_status  TEXT NOT NULL DEFAULT '',
    balance_cents   INTEGER NOT NULL DEFAULT 0,
    admin_fee_cents INTEGER NOT NULL DEFAULT 0
        CONSTRAINT utility_tax_certifications_admin_fee_cents_not_negative CHECK (admin_fee_cents >= 0),
    certified_by    TEXT NOT NULL DEFAULT '',
    certified_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX utility_tax_certifications_year_acct_idx ON utility_tax_certifications (tax_year, account_id);
CREATE INDEX utility_tax_certifications_account_idx ON utility_tax_certifications (account_id);
"""

def _find_accounts_of_bills(conn: Conn) -> None:
    accounts = {row["id"]: row["account_number"] for row in conn.execute("SELECT id, account_number FROM utility_accounts").fetchall()}
    give_bills_their_account(conn, accounts)
    remember_where_carried_from(conn)


MIGRATIONS: tuple[Migration, ...] = (
    TextToDates(
        version="0001",
        name="last_read_date",
        columns=(
            ("utility_accounts", "last_read_date"),
        ),
    ),
    TextToCents(version="0002", name="utility_amounts_in_cents", amounts=(
        # Below zero for a credit.
        OldAmount(
            "utility_accounts", "previous_balance", (("previous_balance_cents", "BIGINT NOT NULL DEFAULT 0"),),
            amount_or_credit("previous_balance_cents"),
        ),
        *(
            OldAmount(
                "utility_billing_settings", name, ((f"{name}_cents", f"BIGINT NOT NULL DEFAULT 0 CHECK ({name}_cents >= 0)"),),
                one_amount(f"{name}_cents"),
            )
            for name in ("late_fee_flat", "tax_cert_min_balance", "tax_cert_admin_fee", "water_min_charge", "sewer_min_charge")
        ),
    )),
    # A bill used to belong to an account only by the text of its number.
    Migration(version="0003", name="bills_know_their_account", up=_find_accounts_of_bills, repeat_on_restore=True),
)


def add_defaults(conn: Conn) -> None:
    conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1)")
