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

"""What only one type of bill has, kept in a table of its own beside ``municipal_bills``.

- ``citation_bills``: the fine of the case, and what became of a contest.
- ``utility_statements``: what the statement shows, the balance it took over from the account, and its letter.

A bill has a row there only once it needs one. ``BILL_COLS`` reads the bill and its parts together, so the rest of the code
sees one bill. ``save_parts`` is the only way to write them.
"""
from psycopg import sql

from ..db.rows import Conn

# Each column with what a bill without the part has.
_PARTS: dict[str, dict[str, str]] = {
    "citation_bills": {
        "citation_fine_cents": "NULL", "dispute_status": "''", "dispute_notes": "''",
        "dispute_contact_email": "''", "dispute_contact_phone": "''",
    },
    "utility_statements": {
        "statement_meta": "'{}'::jsonb", "batch_id": "''", "rolled_into": "NULL",
        "carried_from": "NULL", "carried_debt_cents": "NULL", "carried_credit_cents": "NULL", "carried_off_cents": "NULL",
        "credit_given_cents": "0", "mail_provider": "''", "mail_job_id": "''", "mail_status": "''", "mailed_at": "NULL",
    },
}
PART_NAMES = [column for columns in _PARTS.values() for column in columns]

# The columns of the parts, for a query of municipal_bills. Also right after RETURNING, for parts saved before that statement.
PART_COLS = ", ".join(
    f"COALESCE((SELECT part.{column} FROM {table} part WHERE part.bill_id = municipal_bills.id), {none}) AS {column}"
    for table, columns in _PARTS.items() for column, none in columns.items()
)


def split(values: dict) -> tuple[dict, dict]:
    """The values of the bill itself, and those of its parts."""
    return {k: v for k, v in values.items() if k not in PART_NAMES}, {k: v for k, v in values.items() if k in PART_NAMES}


def save_parts(conn: Conn, bill_id: int, values: dict) -> None:
    """Set these columns of the bill's parts. The others keep what they hold."""
    for table, columns in _PARTS.items():
        mine = {column: value for column, value in values.items() if column in columns}
        if mine:
            names = [sql.Identifier(column) for column in mine]
            conn.execute(
                sql.SQL("INSERT INTO {} (bill_id, {}) VALUES (%s, {}) ON CONFLICT (bill_id) DO UPDATE SET {}").format(
                    sql.Identifier(table), sql.SQL(", ").join(names), sql.SQL(", ").join(value if isinstance(value, sql.Composable) else sql.Placeholder() for value in mine.values()),
                    sql.SQL(", ").join(sql.SQL("{0} = EXCLUDED.{0}").format(name) for name in names),
                ),
                (bill_id, *(value for value in mine.values() if not isinstance(value, sql.Composable))),
            )
