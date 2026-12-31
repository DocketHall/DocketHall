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

"""The SQL for what was paid, refunded and voided on each bill."""
from __future__ import annotations

from ..db.rows import Conn, Row


def add_transaction(
    conn: Conn, bill_id: int, kind: str, cents: int, *, method: str, payment_ref: str, username: str, reason: str = ""
) -> None:
    """Add a `payment`, `refund` or `void` to the history of a bill."""
    conn.execute(
        "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (bill_id, kind, cents, method, payment_ref, reason, username),
    )


def transactions_of(conn: Conn, bill_id: int) -> list[Row]:
    """The history of a bill, newest first."""
    return conn.execute(
        "SELECT id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by, created_at "
        "FROM bill_transactions WHERE bill_id = %s ORDER BY id DESC",
        (bill_id,),
    ).fetchall()


def last_payment(conn: Conn, bill_id: int) -> Row | None:
    """The latest payment, or balance moved in from a later statement."""
    return conn.execute(
        "SELECT kind, amount_cents, payment_method, payment_ref FROM bill_transactions "
        "WHERE bill_id = %s AND kind IN ('payment', 'moved_in') ORDER BY id DESC LIMIT 1",
        (bill_id,),
    ).fetchone()


def bill_paid_with(conn: Conn, payment_ref: str) -> int | None:
    """The bill that a payment was put on."""
    row = conn.execute(
        "SELECT bill_id FROM bill_transactions WHERE kind = 'payment' AND payment_ref = %s ORDER BY id LIMIT 1", (payment_ref,)
    ).fetchone()
    return row["bill_id"] if row else None
