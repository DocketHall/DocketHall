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

from ...civic_time import CITY_TIMEZONE_SQL
from ...money import format_cents, parse_fee_cents
from ...payable import FeeLines
from ...payments.bill_queries import card_payments
from ...rows import Conn

# What is owed or was received: approved rentals and confirmed places, and anything paid, even if cancelled since.
# There is no payment date for a check or cash, so those count on the day the record was made.
_FEES = (
    "WITH s AS (SELECT * FROM jsonb_to_recordset(%s) "
    "AS c(item_type text, item_id bigint, session_id text, processed_at timestamptz)) "
    "SELECT r.reservation_number AS number, r.requester_name AS payer, r.facility_name AS what, r.fee_amount, "
    "r.payment_status, COALESCE(s.processed_at, r.created_at) AS counted_at, s.session_id "
    "FROM facility_reservations r LEFT JOIN s ON s.item_type = 'reservation' AND s.item_id = r.id "
    "WHERE r.payment_status = 'paid' OR r.status = 'approved' "
    "UNION ALL "
    "SELECT r.registration_number, r.participant_name, p.title, r.fee_amount, "
    "r.payment_status, COALESCE(s.processed_at, r.created_at), s.session_id "
    "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
    "LEFT JOIN s ON s.item_type = 'program_registration' AND s.item_id = r.id "
    "WHERE r.payment_status = 'paid' OR (r.status = 'confirmed' AND p.status <> 'cancelled')"
)


def _fee_lines(conn: Conn, date_from: str, date_to: str, payment_status: str, _totals: bool) -> list[dict]:
    """Every rental and program fee, one by one, with totals too. See ``FeeLines.lines``."""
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
    items = []
    for r in rows:
        cents = parse_fee_cents(r["fee_amount"])
        if not cents:
            continue
        status = r["payment_status"]
        items.append({
            "reference_number": r["number"],
            "bill_type": "reservation",
            "gl_account_code": "",
            "account_number": "",
            "payer_name": r["payer"],
            "service_address": "",
            "description": r["what"],
            "amount_due": "$0.00" if status == "waived" else format_cents(cents),
            "amount_paid": format_cents(cents) if status == "paid" else "",
            "payment_status": status,
            "paid_at": r["counted_at"].isoformat() if status == "paid" else None,
            "payment_method": "card" if r["session_id"] else "",
            "payment_ref": r["session_id"] or "",
            "count": 1,
        })
    return items


RESERVATION_FEE_LINES = FeeLines("reservation", "calendar.manage", _fee_lines)
