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

"""What the routes of Spending Approvals answer. Amounts are written out, such as "$1,234.50"."""

from ...answers import Answer
from .values import SpendingLevel, SpendingStatus


class SpendingApprovalOut(Answer):
    id: int
    purpose: str
    vendor: str
    account_code: str
    # What a schedule of the council calls it, such as AUTH-GG-01.
    code: str
    ends_on: str
    ended: bool
    status: SpendingStatus
    approved_on: str
    decided_on: str
    reference: str
    limit: str
    # The most in one month or quarter, or "".
    month_limit: str
    quarter_limit: str
    spent: str
    left: str
    percent: int | None
    level: SpendingLevel
    invoice_count: int


class SpendingDecisionOut(Answer):
    id: int
    decided_on: str
    reference: str
    limit: str
    month_limit: str
    quarter_limit: str
    created_by: str


class SpendingInvoiceOut(Answer):
    id: int
    number: str
    invoiced_on: str
    amount: str
    note: str
    permit_number: str
    past_reason: str
    created_by: str


class ClaimAccountOut(Answer):
    code: str
    amount: str


class ClaimOut(Answer):
    id: int
    number: str
    claimed_on: str
    vendor: str
    description: str
    check_number: str
    approved: bool
    voided: bool
    amount: str
    accounts: list[ClaimAccountOut]
    # The approval that it counts toward.
    approval_id: int | None
    approval_purpose: str
    # It can still be counted toward one.
    may_count: bool
    # Other claims of the same vendor and amount a few weeks apart. They may be one bill that was entered twice.
    alike: list[str]


class ReportImportOut(Answer):
    added: int
    changed: int
    unchanged: int
    # Without those that were voided.
    total: str
    first_on: str
    last_on: str


class ClaimsImportOut(ReportImportOut):
    # Claims whose amount changed after they were counted toward an approval. Their invoice still has the old amount.
    counted_differently: list[str]


class PaymentOut(Answer):
    id: int
    number: str
    paid_on: str
    vendor: str
    description: str
    amount: str


class DifferentCheckOut(Answer):
    """A check and the claims that name it, which do not have the same amount."""

    number: str
    vendor: str
    voided: bool
    paid: str
    claimed: str
    claims: list[str]


class UnpaidClaimOut(Answer):
    id: int
    number: str
    claimed_on: str
    vendor: str
    check_number: str
    amount: str


class ChecksComparedOut(Answer):
    # The months that have payments, the latest first.
    months: list[str]
    month: str
    paid: str
    claimed: str
    different: list[DifferentCheckOut]
    # Claims whose check is in no register.
    unpaid: list[UnpaidClaimOut]
    # Check numbers that were passed over, such as "33305 to 33312".
    missing: list[str]
    # Payroll and what is paid by itself. Most months have some.
    without_claim: list[PaymentOut]


class SpendingApprovalDetailOut(SpendingApprovalOut):
    decisions: list[SpendingDecisionOut]
    invoices: list[SpendingInvoiceOut]
