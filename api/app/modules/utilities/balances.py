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
from decimal import Decimal

from ...money import format_dollars
from ...rows import Conn


BACKWARDS_READING = "The current reading is lower than the previous reading. Check both readings."


def drops_balance(typed: float, owed: float) -> bool:
    """Whether a typed previous balance would leave out part of what the account owes, or of its credit (below zero)."""
    typed_cents, owed_cents = round(typed * 100), round(owed * 100)
    return typed_cents < owed_cents if owed_cents > 0 else owed_cents < 0 and typed_cents > owed_cents


def dropped_balance_message(typed: float, owed: float) -> str:
    if owed < 0:  # harmless: with nothing owed and no credit, no balance is dropped
        return (
            f"This account has a credit of {format_dollars(Decimal(str(-owed)))}, but the previous balance given is "
            f"{format_dollars(Decimal(str(typed)))}. Leave it blank to use the credit. To lower the credit, enter an adjustment."
        )
    return (
        f"This account owes {format_dollars(Decimal(str(owed)))}, but the previous balance given is "
        f"{format_dollars(Decimal(str(typed)))}. Leave it blank to carry over what is owed. "
        "To lower the debt, record the payment or enter an adjustment."
    )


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


def carry_charge_forward(conn: Conn, account_number: str, amount: Decimal) -> bool:
    """Add an amount to the account's balance, so the next statement carries it. A payment is below zero.

    Added rather than recomputed, so that an opening balance with no bill behind it is kept. False if there is no such account.
    """
    return conn.execute(
        "UPDATE utility_accounts SET previous_balance = previous_balance + %s, updated_at = now() "
        "WHERE UPPER(account_number) = UPPER(%s)",
        (amount, account_number),
    ).rowcount == 1


def balance_cents(conn: Conn, account_number: str) -> int | None:
    """What the account owes, below zero for a credit. None when there is no such account."""
    row = conn.execute(
        "SELECT previous_balance FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)", (account_number,)
    ).fetchone()
    return int((row["previous_balance"] or 0) * 100) if row else None
