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
from .bill_queries import open_utility_cents
from .bill_status import overpaid_cents, owed_cents


def lock_utility_accounts(conn: Conn, account_numbers: Iterable[str | None] = (), *, bill_id: int | None = None) -> None:
    """Lock these accounts, and the account of ``bill_id``. Call it before locking any of their bills."""
    if accounts := find_billed_accounts("utility"):
        accounts.lock(conn, account_numbers, bill_id=bill_id)


def carry_charge_forward(conn: Conn, account_number: str, amount: Decimal) -> bool:
    """Add an amount to the account's balance, so the next statement carries it. False if there is no such account."""
    accounts = find_billed_accounts("utility")
    return bool(accounts and accounts.carry_forward(conn, account_number, amount))


_CREDIT_GIVEN = "credit_given_cents"


def _credit_given(bill: Row) -> int:
    """What of an overpayment really went to the account. Nothing for one from before that was done, or without an account."""
    return min(overpaid_cents(bill), (bill["statement_meta"] or {}).get(_CREDIT_GIVEN, 0))


def where_the_rest_goes(conn: Conn, bill: Row, cents: int) -> str:
    """What a question about paying `cents` beyond a bill adds to its sentence, as `follow_bill` does it. Without an account there is no credit."""
    accounts = find_billed_accounts("utility")
    number = (bill["account_number"] or "").strip().upper()
    if cents <= 0 or bill["bill_type"] != "utility" or not accounts or accounts.balance_cents(conn, number) is None:
        return ""
    return f", and {format_cents(cents)} of it becomes credit on utility account {number}"


def follow_bill(conn: Conn, before: Row, after: Row | None) -> str:
    """Change the balance by what a change to one bill added or took off. No ``after`` means the bill was deleted.

    Answers what to tell staff about credit that the account gets or loses, or "".

    The balance is not worked out again from the open bills: it may include an opening balance or a credit that no
    bill shows. Both rows are of ``BILL_COLS``, the first read while the bill is locked.
    """
    given = _credit_given(before)
    credit = 0
    if after and after["bill_type"] == "utility":
        # A refund takes back only credit that was given. What is paid beyond the bill now is given now.
        credit = min(overpaid_cents(after), given + max(0, overpaid_cents(after) - overpaid_cents(before)))
    changes: dict[str, int] = {}
    for bill, cents in ((before, given - owed_cents(before)), (after, owed_cents(after) - credit if after else 0)):
        if bill and bill["bill_type"] == "utility" and cents:
            number = (bill["account_number"] or "").strip().upper()
            changes[number] = changes.get(number, 0) + cents
    found = {number: carry_charge_forward(conn, number, Decimal(cents) / 100) for number, cents in sorted(changes.items()) if number and cents}
    if not after:
        return ""
    number = (after["account_number"] or "").strip().upper()
    if not found.get(number, bool(credit)):
        credit = 0
    if credit != given:
        conn.execute(
            "UPDATE municipal_bills SET statement_meta = statement_meta || jsonb_build_object(%s::text, %s::bigint) WHERE id = %s",
            (_CREDIT_GIVEN, credit, after["id"]),
        )
    if credit > given:
        return f"{format_cents(credit - given)} is now credit on account {number}."
    return _credit_taken_back(conn, number, given - credit) if credit < given else ""


def _credit_taken_back(conn: Conn, number: str, cents: int) -> str:
    """What to say when an overpayment that was credit on the account is refunded. A later statement may have used it."""
    accounts = find_billed_accounts("utility")
    owed = (accounts.balance_cents(conn, number) if accounts else None) or 0
    on_no_bill = owed - open_utility_cents(conn, [number]).get(number, 0)
    used = max(0, min(cents, on_no_bill))
    return " ".join(line for line in (
        f"The {format_cents(cents)} that was paid beyond it is no longer credit on account {number}.",
        f"{format_cents(used)} of that credit was used already, so the account owes {format_cents(used)} more, which the next statement asks for."
        if used else "",
    ) if line)
