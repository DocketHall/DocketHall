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

"""What the payment endpoints answer, for the generated API description.

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from typing import Any

from ..answers import Answer


class BillOut(Answer):
    """A bill. The fields after ``statement_meta`` are only in the staff view."""

    id: int
    reference_number: str | None
    bill_type: str | None
    account_number: str | None
    service_address: str | None
    description: str | None
    amount_due: str | None
    due_date: str | None
    payment_status: str | None
    paid_at: str | None
    created_at: str | None
    line_items: list[Any]
    amount_paid: str
    late_fee_applied: bool
    dispute_status: str
    gl_account_code: str
    statement_meta: dict[str, Any]
    payer_name: str | None = None
    payer_email: str | None = None
    payment_method: str | None = None
    payment_ref: str | None = None
    mail_provider: str | None = None
    mail_job_id: str | None = None
    mail_status: str | None = None
    mailed_at: str | None = None
    notes: str | None = None
    created_by: str | None = None
    updated_at: str | None = None
    dispute_notes: str | None = None


class DeletedOut(Answer):
    deleted: bool


class OkOut(Answer):
    ok: bool


class UnappliedPaymentOut(Answer):
    id: int
    session_id: str | None
    item_type: str | None
    item_id: int | None
    bill_type: str | None
    reference_number: str | None
    amount: str
    amount_cents: int
    currency: str | None
    reason: str | None
    created_at: str | None


class LateFeesOut(Answer):
    """A preview has ``dry_run``, ``fee_total_cents`` and ``emails``; a real run has ``emailed``."""

    applied: int
    dry_run: bool | None = None
    fee_total_cents: int | None = None
    emails: int | None = None
    emailed: int | None = None


class BillingAutomationOut(Answer):
    auto_late_fees_enabled: bool
    grace_days: int | None
    flat_fee: str | None
    percent_fee: float
    delinquency_notice_days: int | None
    send_emails: bool


class GlSummaryOut(Answer):
    gl_account_code: str | None
    count: int
    billed: str
    collected: str
    outstanding: str


class ReconciliationOut(Answer):
    summary: list[GlSummaryOut]
    total_rows: int


class ImportErrorOut(Answer):
    row: int
    reference_number: str | None
    error: str


class BillImportOut(Answer):
    created: int
    updated: int
    skipped: int
    emailed: int
    errors: list[ImportErrorOut]


class PaymentConfigOut(Answer):
    enabled: bool
    currency: str | None
    external_payment_url: str | None


class CheckoutOut(Answer):
    checkout_url: str | None
    session_id: str | None


class VerifySessionOut(Answer):
    paid: bool
    item_type: str | None
    item_id: int


class WebhookOut(Answer):
    received: bool


class StripeSettingsOut(Answer):
    provider: str
    enabled: bool
    has_secret_key: bool
    secret_key_masked: str | None
    publishable_key: str
    has_webhook_secret: bool
    webhook_secret_masked: str | None
    currency: str | None
    external_payment_url: str | None
    validated_at: str | None
    last_status: str | None
    updated_by: str | None
    updated_at: str | None
