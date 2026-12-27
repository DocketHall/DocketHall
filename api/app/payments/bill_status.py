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

# The payer still owes what is left. A bill with any other status asks for nothing.
OPEN_BILL_STATUSES = ("unpaid", "partial")


def unpaid_cents(bill: Row | dict) -> int:
    """What was not paid of a bill, whether or not it is still asked for."""
    return max(0, (bill["amount_due_cents"] or 0) - (bill["amount_paid_cents"] or 0))


def owed_cents(bill: Row | dict) -> int:
    """What the payer still owes: nothing on a bill that was waived, refunded, certified or moved to a newer one."""
    return unpaid_cents(bill) if bill["payment_status"] in OPEN_BILL_STATUSES else 0


def billed_cents(bill: Row | dict) -> int:
    """What a bill charges by itself. The unpaid rest of a rolled-over one is on the statement that followed it."""
    return (bill["amount_paid_cents"] if bill["payment_status"] == "rolled_over" else bill["amount_due_cents"]) or 0
