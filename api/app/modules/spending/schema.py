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

"""The tables of Spending Approvals."""

TABLES = """
CREATE TABLE spending_approvals (
    id           BIGSERIAL PRIMARY KEY,
    purpose      TEXT NOT NULL,
    vendor       TEXT NOT NULL,
    account_code TEXT NOT NULL DEFAULT '',
    ends_on      DATE,
    status       TEXT NOT NULL DEFAULT 'open'
        CONSTRAINT spending_approvals_status_allowed CHECK (status IN ('open', 'closed')),
    created_by   TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- What the council decided about the limit. The first is the approval itself; each later one is an amendment, and the
-- last one holds. No limit_cents: it was approved without a limit.
CREATE TABLE spending_decisions (
    id          BIGSERIAL PRIMARY KEY,
    approval_id BIGINT NOT NULL REFERENCES spending_approvals(id) ON DELETE CASCADE,
    decided_on  DATE NOT NULL,
    reference   TEXT NOT NULL,
    limit_cents BIGINT
        CONSTRAINT spending_decisions_limit_cents_check CHECK (limit_cents > 0),
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX spending_decisions_approval_idx ON spending_decisions (approval_id, id);

CREATE TABLE spending_invoices (
    id            BIGSERIAL PRIMARY KEY,
    approval_id   BIGINT NOT NULL REFERENCES spending_approvals(id) ON DELETE CASCADE,
    number        TEXT NOT NULL,
    invoiced_on   DATE NOT NULL,
    amount_cents  BIGINT NOT NULL
        CONSTRAINT spending_invoices_amount_cents_check CHECK (amount_cents > 0),
    note          TEXT NOT NULL DEFAULT '',
    permit_number TEXT NOT NULL DEFAULT '',
    past_reason   TEXT NOT NULL DEFAULT '',
    created_by    TEXT NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX spending_invoices_number_idx ON spending_invoices (approval_id, lower(number));
"""
