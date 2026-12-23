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
from ..rows import Conn


def lock_utility_accounts(conn: Conn, account_numbers: Iterable[str | None] = (), *, bill_id: int | None = None) -> None:
    """Lock these accounts, and the account of ``bill_id``. Call it before locking any of their bills."""
    if accounts := find_billed_accounts("utility"):
        accounts.lock(conn, account_numbers, bill_id=bill_id)


def carry_charge_forward(conn: Conn, account_number: str, amount: Decimal) -> None:
    """Add a new bill to the account's balance, so the next statement carries the charge."""
    if accounts := find_billed_accounts("utility"):
        accounts.carry_forward(conn, account_number, amount)


def sync_utility_account_balance(conn: Conn, account_number: str) -> float | None:
    """Work out the account's balance again from its open bills."""
    accounts = find_billed_accounts("utility")
    return accounts.sync(conn, account_number) if accounts else None
