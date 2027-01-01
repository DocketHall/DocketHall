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

from ....values.civic_time import CITY_TIMEZONE_SQL
from ....registry.payable import FeeLines, LedgerLine
from ....registry import permits_sold_by_modules
from ....db.rows import Conn, Row
from .totals import fee_totals_by_permit


def _fee_lines(conn: Conn, date_from: str, date_to: str, payment_status: str) -> list[LedgerLine]:
    """Every received permit with a fee, by the day it was paid or else created. See ``FeeLines.lines``."""
    # A permit that came with a purchase is that purchase's line.
    clauses = [sql.SQL("p.status <> 'draft'"), sql.SQL("p.id <> ALL(%s)")]
    params: list = [list(permits_sold_by_modules(conn))]
    if payment_status:
        clauses.append(sql.SQL("p.payment_status = %s"))
        params.append(payment_status)
    if date_from:
        clauses.append(sql.SQL(f"COALESCE(e.paid_at, p.created_at) >= (%s::date)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
        params.append(date_from)
    if date_to:
        clauses.append(sql.SQL(f"COALESCE(e.paid_at, p.created_at) < (%s::date + 1)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
        params.append(date_to)
    permits = conn.execute(
        sql.SQL(
            "SELECT p.id, p.permit_number, p.status, p.fee_amount_cents, p.payment_status, p.parcel_id, p.applicant_name, "
            "p.property_address, p.permit_type_name || ' - ' || p.permit_use_name AS description, "
            "u.gl_account_code, e.paid_at, last.payment_method, last.reference_number "
            "FROM permits p LEFT JOIN permit_uses u ON u.id = p.permit_use_id "
            "LEFT JOIN (SELECT permit_id, MAX(paid_at) AS paid_at FROM permit_fee_entries GROUP BY permit_id) e ON e.permit_id = p.id "
            "LEFT JOIN LATERAL (SELECT payment_method, reference_number FROM permit_fee_entries "
            "WHERE permit_id = p.id AND entry_type = 'payment' ORDER BY paid_at DESC NULLS LAST, id DESC LIMIT 1) last ON TRUE "
            "WHERE {where} ORDER BY p.id DESC"
        ).format(where=sql.SQL(" AND ").join(clauses)),
        tuple(params),
    ).fetchall()
    totals = fee_totals_by_permit(conn, permits)
    lines = [_line(p, totals[p["id"]]) for p in permits]
    return [line for line in lines if line.billed_cents or line.collected_cents]


def _line(permit: Row, totals: dict[str, int]) -> LedgerLine:
    return LedgerLine(
        reference_number=permit["permit_number"],
        bill_type="permit",
        gl_account_code=permit["gl_account_code"] or "",
        account_number=permit["parcel_id"] or "",
        payer_name=permit["applicant_name"],
        service_address=permit["property_address"],
        description=permit["description"],
        billed_cents=totals["fees_assessed_cents"] + totals["escrow_shortfall_cents"],  # what the payments and the balance are for
        collected_cents=totals["payments_cents"],
        outstanding_cents=totals["balance_due_cents"],
        payment_status=permit["payment_status"],
        paid_at=permit["paid_at"],
        payment_method=permit["payment_method"] or "",
        payment_ref=permit["reference_number"] or "",
    )


PERMIT_FEE_LINES = FeeLines("permit", "permits.manage", _fee_lines)
