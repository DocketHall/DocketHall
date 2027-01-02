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

"""The queries about payments, and about the claims that they pay."""
from __future__ import annotations

from psycopg.types.json import Jsonb

from ...db.rows import Conn, Row
from ...saving.writes import insert_row, update_row
from .payments_register import Payment


def hold_payments(conn: Conn) -> None:
    """Let one import at a time go on, so that two of the same report do not both add a payment."""
    conn.execute("LOCK TABLE spending_payments IN EXCLUSIVE MODE")


def save_payment(conn: Conn, payment: Payment, username: str) -> str:
    """Whether it was added, changed or unchanged."""
    values = {
        "vendor": payment.vendor, "description": payment.description, "voided": payment.voided, "amount_cents": payment.cents, "accounts": payment.accounts,
    }
    saved = conn.execute(
        "SELECT id, vendor, description, voided, amount_cents, accounts FROM spending_payments WHERE lower(number) = lower(%s) AND paid_on = %s",
        (payment.number, payment.day),
    ).fetchone()
    stored = {**values, "accounts": Jsonb(payment.accounts)}
    if not saved:
        insert_row(conn, "spending_payments", {**stored, "number": payment.number, "paid_on": payment.day, "created_by": username})
        return "added"
    if all(saved[name] == value for name, value in values.items()):
        return "unchanged"
    update_row(conn, "spending_payments", stored, {"id": saved["id"]})
    return "changed"


def months(conn: Conn) -> list[str]:
    rows = conn.execute("SELECT DISTINCT to_char(paid_on, 'YYYY-MM') AS month FROM spending_payments ORDER BY month DESC").fetchall()
    return [row["month"] for row in rows]


def totals(conn: Conn, month: str) -> Row:
    row = conn.execute(
        "SELECT (SELECT COALESCE(sum(amount_cents), 0)::bigint FROM spending_payments WHERE to_char(paid_on, 'YYYY-MM') = %(month)s) AS paid, "
        "  (SELECT COALESCE(sum(amount_cents), 0)::bigint FROM spending_claims WHERE to_char(claimed_on, 'YYYY-MM') = %(month)s) AS claimed",
        {"month": month},
    ).fetchone()
    assert row
    return row


def different_checks(conn: Conn, month: str) -> list[Row]:
    """Checks of the month whose claims add up to something else. One check can pay several claims."""
    return conn.execute(
        "WITH paid AS ("
        "  SELECT lower(number) AS key, min(number) AS number, min(vendor) AS vendor, bool_and(voided) AS voided, sum(amount_cents)::bigint AS cents "
        "  FROM spending_payments WHERE number <> '' GROUP BY lower(number) HAVING bool_or(to_char(paid_on, 'YYYY-MM') = %s)"
        "), claimed AS ("
        "  SELECT lower(check_number) AS key, sum(amount_cents)::bigint AS cents, array_agg(number ORDER BY id) AS claims "
        "  FROM spending_claims GROUP BY lower(check_number)"
        ") SELECT paid.number, paid.vendor, paid.voided, paid.cents AS paid_cents, claimed.cents AS claimed_cents, claimed.claims "
        "FROM paid JOIN claimed USING (key) WHERE paid.cents <> claimed.cents ORDER BY key",
        (month,),
    ).fetchall()


def unpaid_claims(conn: Conn, month: str) -> list[Row]:
    return conn.execute(
        "SELECT c.id, c.number, c.claimed_on, c.vendor, c.check_number, c.amount_cents FROM spending_claims c "
        "WHERE to_char(c.claimed_on, 'YYYY-MM') = %s AND c.amount_cents <> 0 "
        "AND NOT EXISTS (SELECT 1 FROM spending_payments p WHERE lower(p.number) = lower(c.check_number)) ORDER BY c.claimed_on, c.id",
        (month,),
    ).fetchall()


def payments_without_claim(conn: Conn, month: str) -> list[Row]:
    return conn.execute(
        "SELECT p.id, p.number, p.paid_on, p.vendor, p.description, p.amount_cents FROM spending_payments p "
        "WHERE to_char(p.paid_on, 'YYYY-MM') = %s AND p.amount_cents <> 0 "
        "AND NOT EXISTS (SELECT 1 FROM spending_claims c WHERE lower(c.check_number) = lower(p.number)) ORDER BY p.paid_on, p.id",
        (month,),
    ).fetchall()


def check_numbers(conn: Conn) -> list[Row]:
    """Those that are only a number, in order, each with the month of its check."""
    return conn.execute(
        "SELECT number::bigint AS number, min(to_char(paid_on, 'YYYY-MM')) AS month FROM spending_payments "
        "WHERE number ~ '^[0-9]{1,9}$' GROUP BY number::bigint ORDER BY number::bigint",
    ).fetchall()
