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

"""What a feature tells the payment screens about the things it charges for.

Payments takes money for permits, reservations and more. Each feature lists its own kinds in
``Billing.payables`` (module_parts.py), and payments looks them up in the registry instead of importing the feature.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from dataclasses import dataclass
from datetime import datetime
from typing import NamedTuple

from fastapi import Request

from ..auth.sessions import in_person
from ..env import constant_time_equal
from ..db.rows import Conn
from ..values.money import percent_of

# Raised with a 400 when a captured payment does not cover the fee. Staff see it as the reason the money was held.
UNDERPAID = "Amount paid is less than the current fee"


class Charge(NamedTuple):
    """What one checkout session asks Stripe to collect, and where it sends the payer afterwards."""

    cents: int
    desc: str
    success_url: str
    cancel_url: str
    extra_form: dict[str, str] | None = None


class PayableItem(NamedTuple):
    """An item that was paid for, as a receipt and the staff who settle payments should see it."""

    reference: str
    status: str
    # Said instead of "<kind> is <status>" when the payment status does not explain it.
    problem: str = ""
    # Where a receipt goes: an address the city may write to about this item, or "".
    email: str = ""


@dataclass(frozen=True)
class PayableKind:
    """One kind of thing that can be paid for online, with its feature's own rules."""

    item_type: str
    # (conn, item ID, reference number given, user or None, site address). Refuses whoever may not pay, or an item
    # that cannot be paid now.
    charge: Callable[[Conn, int, str, dict | None, str], Charge]
    # (conn, item ID, payment session, cents captured or None for the balance). Credits the payment in the caller's
    # transaction and returns the ID credited, or None when the item can no longer be paid. Payments then records the
    # session, and undoes the credit if the session was recorded before.
    record_payment: Callable[[Conn, int, str, int | None], int | None]
    describe: Callable[[Conn, int], PayableItem | None]
    # (conn, item ID, reference number and second detail given, user or None, request). Refuses a payer who has not
    # shown enough to see the amount, which the checkout page displays. None when the reference number is enough.
    check_payer: Callable[[Conn, int, str, str, dict | None, Request], None] | None = None
    # The feature emails its own confirmation of a payment, so no receipt is sent beside it.
    sends_own_receipt: bool = False


@dataclass(frozen=True)
class BilledAccounts:
    """The accounts that bills of one type belong to, kept by the module that issues them (``BillKind.accounts``).

    Payments calls these in its own transaction, whether or not the module is on: money may arrive after it is off.
    """

    # (conn, account number). The ID of the account with this number, or None.
    find: Callable[[Conn, str], int | None]
    # (conn, account numbers, ids=IDs, bill_id=ID or None). Locks these accounts and the bill's, and gives their IDs. Always
    # called before any of their bills are locked, so that two requests cannot each hold what the other needs.
    lock: Callable[..., list[int]]
    # (conn, account ID, cents). Adds the amount to the account's balance. A payment is an amount below zero.
    carry_forward: Callable[[Conn, int, int], None]
    # (conn, account ID). What the account owes in cents, below zero for a credit.
    balance_cents: Callable[[Conn, int], int]
    # (conn, account ID). The number that people know the account by.
    number_of: Callable[[Conn, int], str]


class LateFeeRule(NamedTuple):
    """What an overdue bill is charged: ``flat_cents``, else ``percent`` of what is still owed, or both."""

    flat_cents: int
    percent: float
    grace_days: int
    combine: bool = False

    def fee_on(self, owed_cents: int) -> int:
        """The late fee in cents when this much is still owed. Nothing owed, nothing charged."""
        if owed_cents <= 0:
            return 0
        share = percent_of(owed_cents, self.percent)
        if self.combine:
            return self.flat_cents + share
        return self.flat_cents if self.flat_cents > 0 else share


@dataclass(frozen=True, kw_only=True)
class LedgerLine:
    """One charge in the reconciliation report, reckoned by whatever keeps the record: the report only adds up.

    ``billed_cents`` is what was charged, also when it was waived or refunded later. ``outstanding_cents`` is what the
    city still asks for, so the two amounts and what was collected need not add up.
    """

    reference_number: str
    bill_type: str
    billed_cents: int
    collected_cents: int
    outstanding_cents: int
    payment_status: str
    gl_account_code: str = ""
    account_number: str = ""
    payer_name: str = ""
    service_address: str = ""
    description: str = ""
    paid_at: datetime | None = None
    payment_method: str = ""
    payment_ref: str = ""
    count: int = 1  # equal bills that this line stands for, in the totals


@dataclass(frozen=True)
class FeeLines:
    """Fees a module charges without a bill, for the reconciliation report (``Billing.fee_lines``).

    They are left out while the module is off.
    """

    # What the report calls them, beside the types of bills.
    bill_type: str
    # Staff need this, or ``billing.manage``.
    permission: str
    # (conn, first day or "", last day or "", payment status or ""). A sale that has a line of its own elsewhere, such
    # as a permit that came with a spot, is left out.
    lines: Callable[[Conn, str, str, str], list[LedgerLine]]


@dataclass(frozen=True)
class BillKind:
    """One type of bill, with the rules of the module that issues it (``Billing.bill_kinds``).

    Bills outlive the module, so payments asks this whether or not it is on. A type that no installed module issues is
    treated like one whose module is off: staff with ``billing.manage`` still see its bills and record payments.
    """

    bill_type: str
    # Empty when every city may issue them.
    module: str
    # What the messages about a feature that is turned off call these bills.
    label: str
    # Starts the number of a bill that staff enter without one.
    number_prefix: str
    # Staff need this or ``billing.manage``. The page that lists these bills is ``ledger_route``, without "/app/".
    permission: str
    ledger_route: str
    # The section of the home page while which is shown, residents may look up and pay these bills without signing in.
    # When empty, only staff and the signed-in customer can.
    public_card: str = ""
    # Whether knowing the amount shows that a bill is one's own. Fines are often a standard amount.
    amount_is_proof: bool = False
    # Whether the bill's number may be built from its account number, which then proves nothing more.
    account_in_reference: bool = False
    # Switches in the module's ``features`` that also turn off late fees and CSV imports.
    late_fee_feature: str = ""
    # The module's own rule for late fees, when it has one: its bills may print it. The daily job then uses it instead
    # of the rule on the Automatic Late Fees page.
    late_fee_rule: Callable[[Conn], LateFeeRule] | None = None
    import_feature: str = ""
    # When each bill belongs to an account whose balance follows it. Its total may then carry a balance that is not one
    # of its lines, and it is emailed once staff have looked at it.
    accounts: BilledAccounts | None = None
    # What a message calls one, and how its paper names the payer and what it is for.
    noun: str = "bill"
    payer_label: str = "Billed To"
    about_label: str = "Description"
    # (values about to be saved, today) and (cents). Raise what is wrong with one that staff enter or change.
    check_new: Callable[[dict, date], None] | None = None
    check_amount: Callable[[int], None] | None = None
    # (conn, number) for an email and (conn, bill) for the paper: how to contest it, and on paper how to pay it.
    how_to_contest: Callable[[Conn, str], str] | None = None
    paper_instructions: Callable[[Conn, dict], str] | None = None
    # (bill, how to get another format, address to pay at). The PDF of a bill that has the details of a statement.
    print_statement: Callable[[dict, str, str], bytes] | None = None


def is_verified_owner(user: dict | None, record_email: str | None) -> bool:
    user = in_person(user)
    if not user or not user.get("email_verified"):
        return False
    u_email = (user.get("email") or "").strip().lower()
    r_email = (record_email or "").strip().lower()
    return bool(u_email and r_email and constant_time_equal(u_email, r_email))
