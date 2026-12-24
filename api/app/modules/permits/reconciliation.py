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

"""Permit fees in the general ledger reconciliation report."""
from psycopg import sql

from ...civic_time import CITY_TIMEZONE_SQL
from ...payable import FeeLines
from ...rows import Conn


def _fee_lines(conn: Conn, date_from: str, date_to: str, payment_status: str, totals: bool) -> list[dict]:
    """Every permit with a fee, by the day it was paid or else created. See ``FeeLines.lines``."""
    items: list[dict] = []
    p_clauses = [sql.SQL("p.fee_amount != ''")]
    p_params: list = []
    if payment_status:
        p_clauses.append(sql.SQL("p.payment_status = %s"))
        p_params.append(payment_status)
    if date_from:
        p_clauses.append(
            sql.SQL(f"COALESCE(paid_ts, p.created_at) >= (%s::date)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}")
        )
        p_params.append(date_from)
    if date_to:
        p_clauses.append(
            sql.SQL(f"COALESCE(paid_ts, p.created_at) < (%s::date + 1)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}")
        )
        p_params.append(date_to)
    select_sql, tail_sql = (
        ("'' AS permit_number, gl_code, '' AS parcel_id, '' AS applicant_name, '' AS property_address, '' AS descr, "
         "fee_amount, payment_status, NULL::timestamptz AS paid_ts, ledger_paid_cents, COUNT(*) AS count ",
         "GROUP BY gl_code, fee_amount, payment_status, ledger_paid_cents")
        if totals
        else ("permit_number, gl_code, parcel_id, applicant_name, property_address, descr, "
              "fee_amount, payment_status, paid_ts, ledger_paid_cents, 1 AS count ",
              "ORDER BY p.id DESC")
    )
    prows = conn.execute(
        sql.SQL(
            "WITH permit_paid AS ("
            "  SELECT p.id, p.permit_number, COALESCE(u.gl_account_code, '') AS gl_code, p.parcel_id, "
            "  p.applicant_name, p.property_address, p.permit_type_name || ' - ' || p.permit_use_name AS descr, "
            "  p.fee_amount, p.payment_status, p.created_at, p.updated_at, "
            "  (SELECT COALESCE(SUM(CASE WHEN e.entry_type = 'payment' THEN e.amount_cents WHEN e.entry_type = 'refund' THEN -e.amount_cents ELSE 0 END), 0) "
            "   FROM permit_fee_entries e WHERE e.permit_id = p.id) AS ledger_paid_cents, "
            "  (SELECT MAX(e.paid_at) FROM permit_fee_entries e WHERE e.permit_id = p.id AND e.paid_at IS NOT NULL) AS ledger_paid_at "
            "  FROM permits p LEFT JOIN permit_uses u ON u.id = p.permit_use_id"
            "), normalized AS ("
            "  SELECT *, CASE WHEN ledger_paid_at IS NOT NULL THEN ledger_paid_at WHEN payment_status = 'paid' THEN updated_at ELSE NULL END AS paid_ts "
            "  FROM permit_paid"
            ") "
            "SELECT {select} FROM normalized p WHERE {where} {tail}"
        ).format(select=sql.SQL(select_sql), where=sql.SQL(" AND ").join(p_clauses), tail=sql.SQL(tail_sql)),
        tuple(p_params),
    ).fetchall()
    for r in prows:
        ledger_c = int(r["ledger_paid_cents"] or 0)
        paid_val = f"${ledger_c / 100:.2f}" if ledger_c > 0 else (r["fee_amount"] if r["payment_status"] == "paid" else "")
        items.append({
            "reference_number": r["permit_number"],
            "bill_type": "permit",
            "gl_account_code": r["gl_code"] or "",
            "account_number": r["parcel_id"] or "",
            "payer_name": r["applicant_name"] or "",
            "service_address": r["property_address"] or "",
            "description": r["descr"] or "Permit Fee",
            "amount_due": r["fee_amount"] or "",
            "amount_paid": paid_val,
            "payment_status": r["payment_status"] or "unpaid",
            "paid_at": r["paid_ts"].isoformat() if r["paid_ts"] else None,
            "payment_method": "permit",
            "payment_ref": r["permit_number"],
            "count": r["count"],
        })
    return items


PERMIT_FEE_LINES = FeeLines("permit", "permits.manage", _fee_lines)
