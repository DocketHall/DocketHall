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

"""Utility account locks and balances, used by both utility billing and payments."""
from collections.abc import Iterable
from decimal import Decimal

from .rows import Conn


def lock_utility_accounts(conn: Conn, account_numbers=(), *, bill_id: int | None = None) -> None:
    """Lock these utility accounts, and the account of `bill_id`, before locking any of their bills.

    Everything that locks both must take accounts first, in id order. Otherwise two requests can
    each hold what the other needs, and PostgreSQL cancels one of them.
    """
    numbers = {(n or "").strip().upper() for n in account_numbers}
    if bill_id is not None:
        row = conn.execute(
            "SELECT account_number FROM municipal_bills WHERE id = %s AND bill_type = 'utility'", (bill_id,)
        ).fetchone()
        if row:
            numbers.add((row[0] or "").strip().upper())
    numbers.discard("")
    if numbers:
        conn.execute(
            "SELECT id FROM utility_accounts WHERE UPPER(account_number) = ANY(%s) ORDER BY id FOR UPDATE",
            (sorted(numbers),),
        )


def open_utility_cents(conn: Conn, account_numbers: Iterable[str]) -> dict[str, int]:
    """What is still owed on the open utility bills of these accounts, by account number in capitals."""
    rows = conn.execute(
        "SELECT UPPER(account_number) AS number, SUM(GREATEST(0, amount_due_cents - COALESCE(amount_paid_cents, 0)))::bigint AS cents "
        "FROM municipal_bills WHERE bill_type = 'utility' AND payment_status IN ('unpaid', 'partial') "
        "AND UPPER(account_number) = ANY(%s) GROUP BY UPPER(account_number)",
        (sorted(account_numbers),),
    ).fetchall()
    return {r["number"]: r["cents"] for r in rows}


def carry_charge_forward(conn: Conn, account_number: str, amount: Decimal) -> None:
    """Add a new bill to the account's balance, so the next statement carries the charge.

    Added rather than recomputed, so that an opening balance with no bill behind it is kept.
    """
    conn.execute(
        "UPDATE utility_accounts SET previous_balance = previous_balance + %s, updated_at = now() "
        "WHERE UPPER(account_number) = UPPER(%s)",
        (amount, account_number),
    )


def sync_utility_account_balance(conn: Conn, account_number: str) -> float | None:
    """Recompute utility_accounts.previous_balance from open unpaid/partial utility bills."""
    acct = (account_number or "").strip().upper()
    if not acct:
        return None
    # Serialize per account: concurrent payments on two of its bills must not each miss the other.
    conn.execute("SELECT id FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s) FOR UPDATE", (acct,))
    rows = conn.execute(
        "SELECT amount_due_cents, amount_paid_cents FROM municipal_bills "
        "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
        "AND payment_status IN ('unpaid', 'partial')",
        (acct,),
    ).fetchall()
    total_cents = 0
    for r in rows:
        due_c = r["amount_due_cents"] or 0
        paid_c = r["amount_paid_cents"] or 0
        total_cents += max(0, due_c - paid_c)
    bal = round(total_cents / 100.0, 2)
    conn.execute(
        "UPDATE utility_accounts SET previous_balance = %s, updated_at = now() "
        "WHERE UPPER(account_number) = UPPER(%s)",
        (bal, acct),
    )
    return bal
