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

from ...schema_changes.migration import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0001",
        "claims",
        """
-- What the city was asked to pay, as the accounting program reports it. Most claims have no approval of their own.
CREATE TABLE spending_claims (
    id           BIGSERIAL PRIMARY KEY,
    number       TEXT NOT NULL,
    claimed_on   DATE NOT NULL,
    vendor       TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    check_number TEXT NOT NULL DEFAULT '',
    approved     BOOLEAN NOT NULL,
    voided       BOOLEAN NOT NULL DEFAULT FALSE,
    -- Below zero for a credit.
    amount_cents BIGINT NOT NULL,
    -- What it is charged to: [{"code": "100-41955-314", "cents": 59798}]
    accounts     JSONB NOT NULL DEFAULT '[]'::jsonb,
    -- The invoice that counts it toward an approval.
    invoice_id   BIGINT REFERENCES spending_invoices(id) ON DELETE SET NULL,
    created_by   TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX spending_claims_number_idx ON spending_claims (lower(number));
CREATE INDEX spending_claims_day_idx ON spending_claims (claimed_on, id);
CREATE INDEX spending_claims_same_idx ON spending_claims (lower(vendor), amount_cents);
CREATE INDEX spending_claims_invoice_idx ON spending_claims (invoice_id) WHERE invoice_id IS NOT NULL;
""",
    ),
    Migration(
        "0002",
        "payments",
        """
-- Every check and electronic payment, payroll too, as the accounting program reports it.
CREATE TABLE spending_payments (
    id           BIGSERIAL PRIMARY KEY,
    number       TEXT NOT NULL,
    paid_on      DATE NOT NULL,
    vendor       TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    voided       BOOLEAN NOT NULL DEFAULT FALSE,
    amount_cents BIGINT NOT NULL,
    accounts     JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_by   TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Electronic payments use a number again on another day.
CREATE UNIQUE INDEX spending_payments_number_idx ON spending_payments (lower(number), paid_on);
CREATE INDEX spending_payments_day_idx ON spending_payments (paid_on);
CREATE INDEX spending_claims_check_idx ON spending_claims (lower(check_number));
""",
    ),
    Migration(
        "0003",
        "codes_and_shorter_limits",
        """
-- What the council calls it in a schedule of what may be spent in a year, such as AUTH-GG-01.
ALTER TABLE spending_approvals ADD COLUMN code TEXT NOT NULL DEFAULT '';
-- The most in one month or quarter of the calendar, beside the limit for all of it.
ALTER TABLE spending_decisions ADD COLUMN month_limit_cents BIGINT
    CONSTRAINT spending_decisions_month_limit_cents_check CHECK (month_limit_cents > 0);
ALTER TABLE spending_decisions ADD COLUMN quarter_limit_cents BIGINT
    CONSTRAINT spending_decisions_quarter_limit_cents_check CHECK (quarter_limit_cents > 0);
""",
    ),
)
