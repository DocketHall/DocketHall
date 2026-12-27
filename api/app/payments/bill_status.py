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


"""What the status of a bill means for its money."""
from ..rows import Row

# The payer still owes what is left, and can pay it. A bill with any other status asks for nothing and takes no payment.
OPEN_BILL_STATUSES = ("unpaid", "partial")
# The money of these is settled, so their amounts and status are not edited. Refunding or reopening says what happened.
SETTLED_BILL_STATUSES = ("paid", "certified_to_tax", "rolled_over")
# The city gave up the rest of these. Only reopening one, with a reason, asks for the money again.
GIVEN_UP_BILL_STATUSES = ("waived", "refunded")


def unpaid_cents(bill: Row | dict) -> int:
    """What was not paid of a bill, whether or not it is still asked for."""
    return max(0, (bill["amount_due_cents"] or 0) - (bill["amount_paid_cents"] or 0))


def owed_cents(bill: Row | dict) -> int:
    """What the payer still owes: nothing on a bill that was waived, refunded, certified or moved to a newer one."""
    return unpaid_cents(bill) if bill["payment_status"] in OPEN_BILL_STATUSES else 0


def overpaid_cents(bill: Row | dict) -> int:
    """What was paid beyond a bill, and was not given back."""
    return max(0, (bill["amount_paid_cents"] or 0) - (bill["amount_due_cents"] or 0)) if bill["payment_status"] == "paid" else 0


def billed_cents(bill: Row | dict) -> int:
    """What a bill charges by itself. The unpaid rest of a rolled-over one is on the statement that followed it."""
    return (bill["amount_paid_cents"] if bill["payment_status"] == "rolled_over" else bill["amount_due_cents"]) or 0


def open_status(due_cents: int, paid_cents: int) -> str:
    """The status of a bill that is not waived, cancelled, rolled over or certified.

    Any payment on a bill for nothing is more than it asks for. Without one it is open, so that it can be deleted.
    """
    if paid_cents > 0 and paid_cents >= due_cents:
        return "paid"
    return "partial" if paid_cents > 0 else "unpaid"
