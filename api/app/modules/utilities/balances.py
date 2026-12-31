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

from ...values.money import format_cents
from ...db.rows import Conn, returned_row


BACKWARDS_READING = "The current reading is lower than the previous reading. Check both readings."


def drops_balance(typed_cents: int, owed_cents: int) -> bool:
    """Whether a typed previous balance would leave out part of what the account owes, or of its credit (below zero)."""
    return typed_cents < owed_cents if owed_cents > 0 else owed_cents < 0 and typed_cents > owed_cents


def dropped_balance_message(typed_cents: int, owed_cents: int) -> str:
    if owed_cents < 0:  # harmless: with nothing owed and no credit, no balance is dropped
        return (
            f"This account has a credit of {format_cents(-owed_cents)}, but the previous balance given is "
            f"{format_cents(typed_cents)}. Leave it blank to use the credit. To lower the credit, enter an adjustment."
        )
    return (
        f"This account owes {format_cents(owed_cents)}, but the previous balance given is "
        f"{format_cents(typed_cents)}. Leave it blank to carry over what is owed. "
        "To lower the debt, record the payment or enter an adjustment."
    )


def find_account(conn: Conn, account_number: str) -> int | None:
    """The ID of the account with this number, in any capitals."""
    row = conn.execute("SELECT id FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)", (account_number.strip(),)).fetchone()
    return row["id"] if row else None


def lock_utility_accounts(conn: Conn, account_numbers=(), *, ids: Iterable[int] = (), bill_id: int | None = None) -> list[int]:
    """Lock these utility accounts, and the account of `bill_id`, before locking any of their bills. Gives their IDs.

    Everything that locks both must take accounts first, in id order. Otherwise two requests can
    each hold what the other needs, and PostgreSQL cancels one of them.
    """
    rows = conn.execute(
        "SELECT id FROM utility_accounts WHERE UPPER(account_number) = ANY(%s) OR id = ANY(%s) "
        "OR id = (SELECT utility_account_id FROM municipal_bills WHERE id = %s) ORDER BY id FOR UPDATE",
        (sorted({(n or "").strip().upper() for n in account_numbers} - {""}), sorted(ids), bill_id),
    ).fetchall()
    return [row["id"] for row in rows]


def carry_charge_forward(conn: Conn, account_id: int, cents: int) -> None:
    """Add these cents to the account's balance, so the next statement carries it. A payment is below zero.

    Added rather than recomputed, so that an opening balance with no bill behind it is kept.
    """
    conn.execute(
        "UPDATE utility_accounts SET previous_balance_cents = previous_balance_cents + %s, updated_at = now() WHERE id = %s",
        (cents, account_id),
    )


def balance_cents(conn: Conn, account_id: int) -> int:
    """What the account owes, below zero for a credit."""
    return returned_row(conn.execute("SELECT previous_balance_cents FROM utility_accounts WHERE id = %s", (account_id,)))["previous_balance_cents"]


def number_of(conn: Conn, account_id: int) -> str:
    return returned_row(conn.execute("SELECT account_number FROM utility_accounts WHERE id = %s", (account_id,)))["account_number"]
