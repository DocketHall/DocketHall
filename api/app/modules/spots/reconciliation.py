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

"""Spot reservation payments, for the reconciliation report."""
from psycopg import sql

from ...civic_time import CITY_TIMEZONE_SQL
from ...money import format_cents
from ...payable import FeeLines
from ...rows import Conn

# Orders that were paid, and those waiting for a check or cash. A refunded spot is no longer owed or collected.
_ORDERS = (
    "SELECT o.order_number, o.buyer_name, o.buyer_address, p.name AS season, o.payment_status, o.payment_method, "
    "o.payment_ref, o.paid_at, COALESCE(o.paid_at, o.created_at) AS counted_at, "
    "o.total_cents - COALESCE((SELECT SUM(b.refunded_cents) FROM spot_bookings b WHERE b.order_id = o.id), 0) AS cents "
    "FROM spot_orders o JOIN spot_periods p ON p.id = o.period_id "
    "WHERE o.payment_status <> 'unpaid' OR o.status = 'awaiting_payment'"
)


def _fee_lines(conn: Conn, date_from: str, date_to: str, payment_status: str, _totals: bool) -> list[dict]:
    """Every spot order, one by one, with totals too. See ``FeeLines.lines``."""
    clauses = [sql.SQL("TRUE")]
    params: list = []
    if payment_status:
        clauses.append(sql.SQL("payment_status = %s"))
        params.append(payment_status)
    if date_from:
        clauses.append(sql.SQL(f"counted_at >= (%s::date)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
        params.append(date_from)
    if date_to:
        clauses.append(sql.SQL(f"counted_at < (%s::date + 1)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
        params.append(date_to)
    rows = conn.execute(
        sql.SQL("SELECT * FROM ({orders}) o WHERE {where} ORDER BY counted_at DESC, order_number").format(
            orders=sql.SQL(_ORDERS), where=sql.SQL(" AND ").join(clauses)
        ),
        tuple(params),
    ).fetchall()
    return [
        {
            "reference_number": r["order_number"],
            "bill_type": "spot",
            "gl_account_code": "",
            "account_number": "",
            "payer_name": r["buyer_name"],
            "service_address": r["buyer_address"],
            "description": r["season"],
            "amount_due": format_cents(int(r["cents"])),
            "amount_paid": "" if r["payment_status"] == "unpaid" else format_cents(int(r["cents"])),
            "payment_status": r["payment_status"],
            "paid_at": r["paid_at"].isoformat() if r["paid_at"] else None,
            "payment_method": r["payment_method"],
            "payment_ref": r["payment_ref"],
            "count": 1,
        }
        for r in rows if r["cents"]
    ]


SPOT_FEE_LINES = FeeLines("spot", "calendar.manage", _fee_lines)
