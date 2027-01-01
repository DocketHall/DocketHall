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

"""What the endpoints for signed-in people answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ...answers import LEFT_OUT, Answer
from ...payments.models import BillOut, StaffBillLineOut
from .values import AccountStatus


class UtilityAccountOut(Answer):
    id: int
    account_number: str
    customer_name: str
    customer_email: str
    mailing_address_line1: str
    mailing_address_line2: str
    mailing_city: str
    mailing_state: str
    mailing_zip: str
    paperless_only: bool
    service_address: str
    billing_cycle: str
    meter_id: str
    last_read_date: str
    last_read_value: float
    previous_balance: float
    previous_balance_cents: int
    gl_account_code: str
    notes: str
    status: AccountStatus
    parcel_id: str
    opened_at: str | None
    closed_at: str | None
    transferred_from_account_id: int | None
    tax_certified_year: int | None
    tax_certified_at: str | None
    created_at: str
    updated_at: str
    outside_city: bool
    closed_prior_balance: int = LEFT_OUT


class AccountTransferOut(Answer):
    closed_account_id: int
    new_account: UtilityAccountOut


class StatementBatchOut(Answer):
    batch_id: str
    bill_count: int
    paid_count: int
    held_count: int
    created_at: str
    billing_date: str
    pdf_url: str


class EmailedBillsOut(Answer):
    emailed: int


class ImportNoteOut(Answer):
    row: int
    account_number: str
    error: str


class CsvBatchResultOut(Answer):
    batch_id: str
    created_count: int
    new_accounts: list[str]
    errors: list[ImportNoteOut]
    notes: list[ImportNoteOut]
    bills: list[BillOut]
    pdf_url: str


class MailErrorOut(Answer):
    reference_number: str
    error: str


class MailedBillsOut(Answer):
    batch_id: str
    vendor: str
    sent_count: int
    skipped_count: int
    failed_count: int
    remaining_count: int
    errors: list[MailErrorOut]


class WaterTierOut(Answer):
    rate: float
    label: str
    up_to: float = LEFT_OUT


class UtilityOutsideRateOut(Answer):
    water_tiers: list[WaterTierOut] = LEFT_OUT
    fixed_charges: list[StaffBillLineOut] = LEFT_OUT
    sewer_zero_ok: bool = LEFT_OUT
    water_zero_ok: bool = LEFT_OUT
    sewer_min_charge: float = LEFT_OUT
    water_min_charge: float = LEFT_OUT
    sewer_unit_divisor: float = LEFT_OUT
    water_unit_divisor: float = LEFT_OUT
    sewer_rate_per_unit: float = LEFT_OUT
    water_rate_per_unit: float = LEFT_OUT


class UtilitySettingsOut(Answer):
    utility_name: str
    utility_address_line1: str
    utility_address_line2: str
    billing_phone: str
    water_emergency_phone: str
    sewer_emergency_phone: str
    payable_to: str
    remit_to_name: str
    remit_to_address_line1: str
    remit_to_address_line2: str
    promo_notice: str
    late_fee_mode: str
    late_penalty_pct: float
    late_fee_flat: float
    late_fee_grace_days: int
    tax_cert_min_balance: float
    tax_cert_cutoff_month: int
    tax_cert_admin_fee: float
    tax_cert_county_name: str
    water_rate_per_unit: float
    water_unit_divisor: float
    water_min_charge: float
    water_tiers: list[WaterTierOut]
    sewer_rate_per_unit: float
    sewer_unit_divisor: float
    sewer_min_charge: float
    fixed_charges: list[StaffBillLineOut]
    gl_account_code: str
    outside_rates: UtilityOutsideRateOut | None
    water_zero_ok: bool
    sewer_zero_ok: bool


class UtilityCalculationOut(Answer):
    outside_city: bool
    line_items: list[StaffBillLineOut]
    current_charges_cents: int
    current_charges_display: str
    total_due_cents: int
    total_due_display: str
    credit_left_cents: int
    after_due_date_amount: str
    previous_balance_display: str
    payments_display: str
    adjustments_display: str
    current_charges: float
    total_due: float
    credit_left: float


class TaxRollRowOut(Answer):
    account_id: int
    account_number: str
    parcel_id: str
    service_address: str
    customer_name: str
    status: str
    balance_cents: int
    admin_fee_cents: int
    total_cents: int
    utility_balance: float
    admin_fee: float
    total_certified: float
    tax_certified_year: int | None
    certified_at: str = LEFT_OUT


class TaxRollOut(Answer):
    year: int
    county_name: str
    min_balance: float
    admin_fee: float
    count: int
    total_certified: float
    certified_count: int
    certified_total: float
    items: list[TaxRollRowOut]
    no_parcel: list[TaxRollRowOut]


class TaxCertifiedOut(Answer):
    year: int
    certified_count: int
    no_parcel: list[str]
