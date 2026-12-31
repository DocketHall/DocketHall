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

"""The SQL of the bills in the general ledger report."""
from __future__ import annotations

from collections.abc import Iterable

from psycopg import sql

from ..values.civic_time import CITY_TIMEZONE_SQL
from ..db.rows import Conn, Row


# The columns that decide the totals, and the rest of a bill's line in the file.
_TOTAL_COLS = ("bill_type", "gl_account_code", "payment_status", "amount_due_cents", "amount_paid_cents")
DETAIL_COLS = (
    "reference_number", "account_number", "payer_name", "service_address", "description", "payment_method", "payment_ref",
)


# When a bill was paid: in full, or else its latest payment that staff did not void.
_PAID_AT = (
    "COALESCE(paid_at, CASE WHEN amount_paid_cents > 0 THEN (SELECT MAX(made.created_at) FROM ("
    "SELECT t.kind, t.created_at, LEAD(t.kind) OVER (ORDER BY t.id) AS next_kind "
    "FROM bill_transactions t WHERE t.bill_id = municipal_bills.id) made "
    "WHERE made.kind IN ('payment', 'moved_in') AND made.next_kind IS DISTINCT FROM 'void') END)"
)


def ledger_rows(
    conn: Conn, bill_types: Iterable[str], *, only: list[str], date_from: str, date_to: str, payment_status: str, totals: bool
) -> list[Row]:
    """Bills of these types, or of the ones in `only`. With `totals`, equal bills are one row with their `count`."""
    clauses = [sql.SQL("bill_type = ANY(%s)")]
    params: list = [sorted(bill_types)]
    if only:
        clauses.append(sql.SQL("bill_type = ANY(%s)"))
        params.append(only)
    if payment_status:
        clauses.append(sql.SQL("payment_status = %s"))
        params.append(payment_status)
    if date_from:
        clauses.append(sql.SQL(f"COALESCE({_PAID_AT}, created_at) >= (%s::date)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
        params.append(date_from)
    if date_to:
        clauses.append(sql.SQL(f"COALESCE({_PAID_AT}, created_at) < (%s::date + 1)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
        params.append(date_to)
    decide = sql.SQL(", ").join(map(sql.Identifier, _TOTAL_COLS))
    query = (
        sql.SQL("SELECT {decide}, COUNT(*) AS count FROM municipal_bills WHERE {where} GROUP BY {decide}")
        if totals
        else sql.SQL("SELECT {decide}, {detail}, {paid_at} AS paid_at FROM municipal_bills WHERE {where} ORDER BY id DESC")
    ).format(
        decide=decide, detail=sql.SQL(", ").join(map(sql.Identifier, DETAIL_COLS)), paid_at=sql.SQL(_PAID_AT),
        where=sql.SQL(" AND ").join(clauses),
    )
    return conn.execute(query, tuple(params)).fetchall()
