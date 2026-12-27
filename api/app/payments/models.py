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

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from typing import Any

from ..answers import Answer, PublicAnswer, Scalar


class BillOut(Answer):
    """A bill as staff see it. The public view is ``PublicBillOut``."""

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
    balance_due: str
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
    notice_held: bool | None = None
    notes: str | None = None
    created_by: str | None = None
    updated_at: str | None = None
    dispute_notes: str | None = None
    dispute_contact_email: str | None = None
    dispute_contact_phone: str | None = None


class BillLineOut(PublicAnswer):
    label: str | None = None
    amount: Scalar = None


class PublicStatementMetaOut(PublicAnswer):
    """The billing details a customer may see (``_PUBLIC_SAFE_META_KEYS``)."""

    billing_period: Scalar = None
    period_start: Scalar = None
    period_end: Scalar = None
    statement_date: Scalar = None
    cycle: Scalar = None
    meter_number: Scalar = None
    previous_reading: Scalar = None
    current_reading: Scalar = None
    usage: Scalar = None
    usage_units: Scalar = None
    rate_tier: Scalar = None
    service_type: Scalar = None
    account_type: Scalar = None
    ordinance_section: Scalar = None


class PublicBillOut(PublicAnswer):
    """A bill as the customer sees it: no payer, payment reference, notes or account code."""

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
    line_items: list[BillLineOut]
    amount_paid: str
    balance_due: str
    late_fee_applied: bool
    dispute_status: str
    statement_meta: PublicStatementMetaOut
    receipt_held_back: bool = False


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


class PaymentReversalOut(Answer):
    id: int
    stripe_id: str
    kind: str
    item_type: str
    item_id: int
    bill_type: str
    reference_number: str
    amount: str
    currency: str
    reason: str
    created_at: str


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
    # The types of bills that follow their module's rule instead, as staff call them.
    own_rules: list[str]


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


class PaymentConfigOut(PublicAnswer):
    enabled: bool
    currency: str | None
    external_payment_url: str | None


class CheckoutOut(PublicAnswer):
    checkout_url: str | None
    session_id: str | None


class VerifySessionOut(PublicAnswer):
    paid: bool
    credited: bool
    item_type: str | None
    item_id: int
    # The number of what was paid for, to tell the payer.
    reference: str


class WebhookOut(PublicAnswer):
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
