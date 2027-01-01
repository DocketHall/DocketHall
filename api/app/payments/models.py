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


from ..answers import LEFT_OUT, Answer, PublicAnswer, Scalar
from .values import BillType, DisputeStatus, PaymentStatus, ReversalKind


class MeterReadingOut(Answer):
    cur_date: str
    cur_read: float
    meter_id: str
    prev_date: str
    prev_read: float
    consumption: float
    cur_read_display: str
    prev_read_display: str
    consumption_display: str


class StaffBillLineOut(Answer):
    label: str
    amount: float | str


class StatementMetaOut(Answer):
    """What a utility statement was worked out from. A bill of another kind has some of these or none."""

    due_date: str | None = None
    payable_to: str = LEFT_OUT
    mailing_zip: str = LEFT_OUT
    billing_date: str = LEFT_OUT
    mailing_city: str = LEFT_OUT
    promo_notice: str = LEFT_OUT
    utility_name: str = LEFT_OUT
    billing_cycle: str = LEFT_OUT
    billing_phone: str = LEFT_OUT
    customer_name: str = LEFT_OUT
    mailing_state: str = LEFT_OUT
    remit_to_name: str = LEFT_OUT
    account_number: str = LEFT_OUT
    late_fee_label: str = LEFT_OUT
    meter_readings: list[MeterReadingOut] = LEFT_OUT
    paperless_only: bool = LEFT_OUT
    service_period: str = LEFT_OUT
    service_address: str = LEFT_OUT
    late_penalty_pct: float = LEFT_OUT
    payments_display: str = LEFT_OUT
    adjustments_display: str = LEFT_OUT
    after_due_date_amount: str = LEFT_OUT
    mailing_address_line1: str = LEFT_OUT
    mailing_address_line2: str = LEFT_OUT
    sewer_emergency_phone: str = LEFT_OUT
    utility_address_line1: str = LEFT_OUT
    utility_address_line2: str = LEFT_OUT
    water_emergency_phone: str = LEFT_OUT
    remit_to_address_line1: str = LEFT_OUT
    remit_to_address_line2: str = LEFT_OUT
    previous_balance_display: str = LEFT_OUT
    total_consumption_display: str = LEFT_OUT
    credit_left_display: str = LEFT_OUT
    undated_usage: str = LEFT_OUT
    rates_applied: str = LEFT_OUT


class BillOut(Answer):
    """A bill as staff see it. The public view is ``PublicBillOut``."""

    id: int
    reference_number: str
    bill_type: BillType
    account_number: str
    service_address: str
    description: str
    amount_due: str
    due_date: str | None
    payment_status: PaymentStatus
    paid_at: str | None
    created_at: str
    line_items: list[StaffBillLineOut]
    amount_paid: str
    balance_due: str
    late_fee_applied: bool
    dispute_status: DisputeStatus
    gl_account_code: str
    statement_meta: StatementMetaOut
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
    # Only in the answer to a change: whether the payer was emailed about it, in the words of told.py.
    told: str = LEFT_OUT


class BillLineOut(PublicAnswer):
    label: str
    amount: str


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
    reference_number: str
    bill_type: BillType
    account_number: str
    service_address: str
    description: str
    amount_due: str
    due_date: str | None
    payment_status: PaymentStatus
    paid_at: str | None
    created_at: str
    line_items: list[BillLineOut]
    amount_paid: str
    balance_due: str
    late_fee_applied: bool
    dispute_status: DisputeStatus
    statement_meta: PublicStatementMetaOut
    receipt_held_back: bool = False


class UnappliedPaymentOut(Answer):
    id: int
    session_id: str
    item_type: str
    item_id: int
    bill_type: str
    reference_number: str
    amount: str
    amount_cents: int
    currency: str
    reason: str
    created_at: str


class PaymentReversalOut(Answer):
    id: int
    stripe_id: str
    kind: ReversalKind
    item_type: str
    item_id: int
    bill_type: str
    reference_number: str
    amount: str
    currency: str
    reason: str
    created_at: str


class LateFeesOut(Answer):
    applied: int
    emailed: int
    left_out: str


class BillingAutomationOut(Answer):
    auto_late_fees_enabled: bool
    grace_days: int
    flat_fee: str
    percent_fee: float
    delinquency_notice_days: int
    send_emails: bool
    # The types of bills that follow their module's rule instead, as staff call them.
    own_rules: list[str]


class GlSummaryOut(Answer):
    gl_account_code: str
    count: int
    billed: str
    collected: str
    outstanding: str


class ReconciliationOut(Answer):
    summary: list[GlSummaryOut]
    total_rows: int


class ImportErrorOut(Answer):
    row: int
    reference_number: str
    error: str


class BillImportOut(Answer):
    created: int
    updated: int
    skipped: int
    emailed: int
    errors: list[ImportErrorOut]


class PaymentConfigOut(PublicAnswer):
    enabled: bool
    currency: str
    external_payment_url: str


class CheckoutOut(PublicAnswer):
    checkout_url: str | None
    session_id: str


class VerifySessionOut(PublicAnswer):
    paid: bool
    credited: bool
    item_type: str
    item_id: int
    # The number of what was paid for, to tell the payer.
    reference: str


class WebhookOut(PublicAnswer):
    received: bool


class StripeSettingsOut(Answer):
    provider: str
    enabled: bool
    has_secret_key: bool
    secret_key_masked: str
    publishable_key: str
    has_webhook_secret: bool
    webhook_secret_masked: str
    currency: str
    external_payment_url: str
    validated_at: str | None
    last_status: str
    updated_by: str
    updated_at: str | None
