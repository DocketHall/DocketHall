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

"""The balances of the accounts that utility bills belong to.

The module that has the accounts keeps them (``CivicModule.billed_accounts``). Without it there is nothing to update.
"""
from collections.abc import Iterable
from decimal import Decimal

from ..registry import find_billed_accounts
from ..rows import Conn, Row


def lock_utility_accounts(conn: Conn, account_numbers: Iterable[str | None] = (), *, bill_id: int | None = None) -> None:
    """Lock these accounts, and the account of ``bill_id``. Call it before locking any of their bills."""
    if accounts := find_billed_accounts("utility"):
        accounts.lock(conn, account_numbers, bill_id=bill_id)


def carry_charge_forward(conn: Conn, account_number: str, amount: Decimal) -> None:
    """Add an amount to the account's balance, so the next statement carries it."""
    if accounts := find_billed_accounts("utility"):
        accounts.carry_forward(conn, account_number, amount)


def _owed_cents(bill: Row) -> int:
    """What a bill adds to its account's balance: the part still owed, while the bill is open."""
    if bill["bill_type"] != "utility" or bill["payment_status"] not in ("unpaid", "partial"):
        return 0
    return max(0, (bill["amount_due_cents"] or 0) - (bill["amount_paid_cents"] or 0))


def follow_bill(conn: Conn, before: Row, after: Row | None) -> None:
    """Change the balance by what a change to one bill added or took off. No ``after`` means the bill was deleted.

    The balance is not worked out again from the open bills: it may include an opening balance or a credit that no
    bill shows. Both rows need the bill's type, status, account number and amounts, read while the bill is locked.
    """
    changes: dict[str, int] = {}
    for bill, cents in ((before, -_owed_cents(before)), (after, _owed_cents(after) if after else 0)):
        if bill and cents:
            number = (bill["account_number"] or "").strip().upper()
            changes[number] = changes.get(number, 0) + cents
    for number, cents in sorted(changes.items()):
        if number and cents:
            carry_charge_forward(conn, number, Decimal(cents) / 100)
