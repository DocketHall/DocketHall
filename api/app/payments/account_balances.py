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

from ..values.money import format_cents
from ..registry import find_billed_accounts
from ..db.rows import Conn, Row
from .bill_kinds import kind_of
from .bill_parts import save_parts
from .bill_queries import open_utility_cents
from .bill_status import overpaid_cents, owed_cents


def lock_utility_accounts(
    conn: Conn, account_numbers: Iterable[str | None] = (), *, ids: Iterable[int] = (), bill_id: int | None = None
) -> list[int]:
    """Lock these accounts, and the account of ``bill_id``, and give their IDs. Call it before locking any of their bills."""
    accounts = find_billed_accounts()
    return accounts.lock(conn, account_numbers, ids=ids, bill_id=bill_id) if accounts else []


def carry_charge_forward(conn: Conn, account_id: int | None, cents: int) -> None:
    """Add these cents to the account's balance, so the next statement carries it. Nothing for a bill without an account."""
    accounts = find_billed_accounts()
    if accounts and account_id and cents:
        accounts.carry_forward(conn, account_id, cents)


def account_name(conn: Conn, account_id: int) -> str:
    """The number that people know this account by."""
    accounts = find_billed_accounts()
    return accounts.number_of(conn, account_id) if accounts else ""


def _account_of(bill: Row) -> int | None:
    """The account whose balance this bill is part of."""
    return bill["utility_account_id"] if kind_of(bill["bill_type"]).accounts else None


def _credit_given(bill: Row) -> int:
    """What of an overpayment really went to the account. Nothing for one from before that was done, or without an account."""
    return min(overpaid_cents(bill), bill["credit_given_cents"])


def where_the_rest_goes(conn: Conn, bill: Row, cents: int) -> str:
    """What a question about paying `cents` beyond a bill adds to its sentence, as `follow_bill` does it. Without an account there is no credit."""
    account = _account_of(bill)
    if cents <= 0 or not account:
        return ""
    return f", and {format_cents(cents)} of it becomes credit on utility account {account_name(conn, account)}"


def follow_bill(conn: Conn, before: Row, after: Row | None) -> str:
    """Change the balance by what a change to one bill added or took off. No ``after`` means the bill was deleted.

    Answers what to tell staff about credit that the account gets or loses, or "".

    The balance is not worked out again from the open bills: it may include an opening balance or a credit that no
    bill shows. Both rows are of ``BILL_COLS``, the first read while the bill is locked.
    """
    given = _credit_given(before)
    credit = 0
    if after and _account_of(after):
        # A refund takes back only credit that was given. What is paid beyond the bill now is given now.
        credit = min(overpaid_cents(after), given + max(0, overpaid_cents(after) - overpaid_cents(before)))
    changes: dict[int, int] = {}
    for bill, cents in ((before, given - owed_cents(before)), (after, owed_cents(after) - credit if after else 0)):
        if bill and (account := _account_of(bill)):
            changes[account] = changes.get(account, 0) + cents
    for account, cents in sorted(changes.items()):
        carry_charge_forward(conn, account, cents)
    if not after:
        return ""
    if credit != given:
        save_parts(conn, after["id"], {"credit_given_cents": credit})
    account = _account_of(after)
    if account and credit > given:
        return f"{format_cents(credit - given)} is now credit on account {account_name(conn, account)}."
    return _credit_taken_back(conn, account, given - credit) if account and credit < given else ""


def _credit_taken_back(conn: Conn, account_id: int, cents: int) -> str:
    """What to say when an overpayment that was credit on the account is refunded. A later statement may have used it."""
    accounts = find_billed_accounts()
    owed = accounts.balance_cents(conn, account_id) if accounts else 0
    on_no_bill = owed - open_utility_cents(conn, [account_id]).get(account_id, 0)
    used = max(0, min(cents, on_no_bill))
    number = account_name(conn, account_id)
    return " ".join(line for line in (
        f"The {format_cents(cents)} that was paid beyond it is no longer credit on account {number}.",
        f"{format_cents(used)} of that credit was used already, so the account owes {format_cents(used)} more, which the next statement asks for."
        if used else "",
    ) if line)
