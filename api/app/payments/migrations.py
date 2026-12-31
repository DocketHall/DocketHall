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

"""The change of the bills table that gives each type of bill a table for what only it has (``bill_parts.py``)."""
from collections.abc import Callable
from dataclasses import dataclass

from ..schema_changes.migration import Migration
from ..db.rows import Conn

BILL_PARTS = """
CREATE TABLE IF NOT EXISTS citation_bills (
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
CREATE TABLE IF NOT EXISTS utility_statements (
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
CREATE INDEX IF NOT EXISTS utility_statements_batch_idx ON utility_statements (batch_id) WHERE batch_id <> '';
CREATE INDEX IF NOT EXISTS utility_statements_rolled_into_idx ON utility_statements (rolled_into);
CREATE INDEX IF NOT EXISTS utility_statements_carried_from_idx ON utility_statements (carried_from);
CREATE INDEX IF NOT EXISTS utility_statements_mail_job_idx ON utility_statements (mail_job_id) WHERE mail_job_id <> '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS utility_account_id BIGINT;
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS last_notice_on DATE;
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS waived_on_revocation BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS municipal_bills_utility_account_idx ON municipal_bills (utility_account_id);
"""

_MOVE = """
INSERT INTO citation_bills (bill_id, citation_fine_cents, dispute_status, dispute_notes, dispute_contact_email, dispute_contact_phone)
SELECT id, (statement_meta->>'citation_fine_cents')::bigint, dispute_status, dispute_notes, dispute_contact_email, dispute_contact_phone
FROM municipal_bills
WHERE dispute_status <> '' OR dispute_notes <> '' OR statement_meta ? 'citation_fine_cents';

INSERT INTO utility_statements (
    bill_id, statement_meta, batch_id, rolled_into, carried_debt_cents, carried_credit_cents, carried_off_cents,
    credit_given_cents, mail_provider, mail_job_id, mail_status, mailed_at
)
SELECT id, shown, COALESCE(statement_meta->>'batch_id', ''),
    (SELECT later.id FROM municipal_bills later WHERE later.id = (b.statement_meta->>'rolled_into')::bigint),
    (statement_meta->'brought_forward'->>'debt')::bigint, (statement_meta->'brought_forward'->>'credit')::bigint,
    (statement_meta->'brought_forward'->>'off')::bigint,
    COALESCE((statement_meta->>'credit_given_cents')::bigint, 0), mail_provider, mail_job_id, mail_status, mailed_at
FROM (
    SELECT *, statement_meta - ARRAY[
        'batch_id', 'rolled_into', 'brought_forward', 'credit_given_cents', 'citation_fine_cents',
        'waived_on_revocation', 'last_delinquency_notice_date'
    ] AS shown FROM municipal_bills
) b
WHERE shown <> '{}'::jsonb OR statement_meta ?| ARRAY['batch_id', 'rolled_into', 'brought_forward', 'credit_given_cents']
    OR mail_provider <> '' OR mail_job_id <> '' OR mail_status <> '' OR mailed_at IS NOT NULL;

UPDATE municipal_bills SET waived_on_revocation = TRUE WHERE statement_meta ? 'waived_on_revocation';
UPDATE municipal_bills SET last_notice_on = (statement_meta->>'last_delinquency_notice_date')::date
WHERE COALESCE(statement_meta->>'last_delinquency_notice_date', '') <> '';
"""

# The columns that moved, as they were.
_MOVED = {
    "dispute_status": "TEXT NOT NULL DEFAULT ''", "dispute_notes": "TEXT NOT NULL DEFAULT ''",
    "dispute_contact_email": "TEXT NOT NULL DEFAULT ''", "dispute_contact_phone": "TEXT NOT NULL DEFAULT ''",
    "statement_meta": "JSONB NOT NULL DEFAULT '{}'::jsonb", "mail_provider": "TEXT NOT NULL DEFAULT ''",
    "mail_job_id": "TEXT NOT NULL DEFAULT ''", "mail_status": "TEXT NOT NULL DEFAULT ''", "mailed_at": "TIMESTAMPTZ",
}


def _split_bills(conn: Conn) -> None:
    conn.execute(BILL_PARTS)
    if conn.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
        "AND table_name = 'municipal_bills' AND column_name = 'statement_meta'"
    ).fetchone():
        conn.execute(_MOVE)
        # A restore leaves the checks of references for later, and a table cannot be changed while any waits.
        conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        conn.execute("ALTER TABLE municipal_bills " + ", ".join(f"DROP COLUMN {column}" for column in _MOVED))


@dataclass(frozen=True)
class BillParts(Migration):
    """Moves what only citations and utility statements have to tables of their own."""

    up: str | Callable = _split_bills
    repeat_on_restore: bool = True

    def make_way(self, conn: Conn) -> None:
        conn.execute("ALTER TABLE municipal_bills " + ", ".join(
            f"ADD COLUMN IF NOT EXISTS {column} {kind}" for column, kind in _MOVED.items()
        ))

    def older_columns(self, table: str) -> list[str]:
        return list(_MOVED) if table == "municipal_bills" else []
