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

The module that has the accounts keeps them (``BillKind.accounts``). Without it there is nothing to update.
"""
from collections.abc import Iterable
from decimal import Decimal

from ..money import format_cents
from ..registry import find_billed_accounts
from ..rows import Conn, Row
from .bill_status import overpaid_cents, owed_cents


def lock_utility_accounts(conn: Conn, account_numbers: Iterable[str | None] = (), *, bill_id: int | None = None) -> None:
    """Lock these accounts, and the account of ``bill_id``. Call it before locking any of their bills."""
    if accounts := find_billed_accounts("utility"):
        accounts.lock(conn, account_numbers, bill_id=bill_id)


def carry_charge_forward(conn: Conn, account_number: str, amount: Decimal) -> bool:
    """Add an amount to the account's balance, so the next statement carries it. False if there is no such account."""
    accounts = find_billed_accounts("utility")
    return bool(accounts and accounts.carry_forward(conn, account_number, amount))


def _carried_cents(bill: Row) -> int:
    """What a bill adds to its account's balance. What was paid beyond it is credit, so that takes off."""
    return owed_cents(bill) - overpaid_cents(bill) if bill["bill_type"] == "utility" else 0


def where_the_rest_goes(bill: Row) -> str:
    """What the question about paying more than a bill says becomes of the rest, as `follow_bill` does it."""
    return "The rest becomes credit on the utility account." if bill["bill_type"] == "utility" and bill["account_number"] else ""


def follow_bill(conn: Conn, before: Row, after: Row | None) -> str:
    """Change the balance by what a change to one bill added or took off. No ``after`` means the bill was deleted.

    Answers what to tell staff about new credit on the account, or "".

    The balance is not worked out again from the open bills: it may include an opening balance or a credit that no
    bill shows. Both rows need the bill's type, status, account number and amounts, read while the bill is locked.
    """
    changes: dict[str, int] = {}
    found = False
    for bill, cents in ((before, -_carried_cents(before)), (after, _carried_cents(after) if after else 0)):
        if bill and cents:
            number = (bill["account_number"] or "").strip().upper()
            changes[number] = changes.get(number, 0) + cents
    for number, cents in sorted(changes.items()):
        if number and cents:
            found = carry_charge_forward(conn, number, Decimal(cents) / 100)
    credit = overpaid_cents(after) if after and after["bill_type"] == "utility" else 0
    credit -= overpaid_cents(before)  # harmless: 0 whenever the answer is used, as an overpaid bill takes no more payments
    return f"{format_cents(credit)} is now credit on account {after['account_number'].strip()}." if after and credit > 0 and found else ""
