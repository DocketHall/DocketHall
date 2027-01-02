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

"""Rental and program fees, for the reconciliation report."""
from psycopg import sql
from psycopg.types.json import Jsonb

from ...values.civic_time import CITY_TIMEZONE_SQL
from ...registry.payable import FeeLines, LedgerLine
from ...payments.bill_queries import card_payments
from ...db.rows import Conn, Row

# What is owed or was received: approved rentals and confirmed places, and anything paid, even if cancelled since.
# There is no payment date for a check or cash, so those count on the day the record was made.
_FEES = (
    "WITH s AS (SELECT * FROM jsonb_to_recordset(%s) "
    "AS c(item_type text, item_id bigint, session_id text, processed_at timestamptz)) "
    "SELECT r.reservation_number AS number, r.requester_name AS payer, r.facility_name AS what, r.fee_cents::bigint + r.deposit_cents AS cents, "
    "COALESCE(r.deposit_returned_cents, 0) AS returned, "
    "r.payment_status, COALESCE(s.processed_at, r.created_at) AS counted_at, s.session_id "
    "FROM facility_reservations r LEFT JOIN s ON s.item_type = 'reservation' AND s.item_id = r.id "
    "WHERE r.payment_status = 'paid' OR r.status = 'approved' "
    "UNION ALL "
    "SELECT r.registration_number, r.participant_name, p.title, r.fee_cents, 0, "
    "r.payment_status, COALESCE(s.processed_at, r.created_at), s.session_id "
    "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
    "LEFT JOIN s ON s.item_type = 'program_registration' AND s.item_id = r.id "
    "WHERE r.payment_status = 'paid' OR (r.status = 'confirmed' AND p.status <> 'cancelled')"
)


def _fee_lines(conn: Conn, date_from: str, date_to: str, payment_status: str) -> list[LedgerLine]:
    """Every rental and program fee. See ``FeeLines.lines``."""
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
        sql.SQL("SELECT * FROM ({fees}) f WHERE {where} ORDER BY counted_at DESC, number").format(
            fees=sql.SQL(_FEES), where=sql.SQL(" AND ").join(clauses)
        ),
        (Jsonb(card_payments(conn, ("reservation", "program_registration"))), *params),
    ).fetchall()
    return [_line(r, r["cents"]) for r in rows if r["cents"]]


def _line(r: Row, cents: int) -> LedgerLine:
    status = r["payment_status"]
    paid = status == "paid"
    return LedgerLine(
        reference_number=r["number"],
        bill_type="reservation",
        payer_name=r["payer"],
        description=r["what"],
        billed_cents=cents,
        # A deposit that was given back is no longer the city's.
        collected_cents=cents - r["returned"] if paid else 0,
        outstanding_cents=cents if status == "unpaid" else 0,
        payment_status=status,
        paid_at=r["counted_at"] if paid else None,
        payment_method="stripe" if r["session_id"] else "",
        payment_ref=r["session_id"] or "",
    )


RESERVATION_FEE_LINES = FeeLines("reservation", "calendar.manage", _fee_lines)
