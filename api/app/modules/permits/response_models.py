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

"""What the public permit endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ...answers import LEFT_OUT, PublicAnswer
from .values import (ApproverRole, ContractorRegistration, CustomFieldType, ExpirationRule, PermitKind, PermitStatus, PricingMode)


class ValuationBracketOut(PublicAnswer):
    max_valuation: float | None
    base_fee: float
    excess_over: float
    rate_per_unit: float
    unit_size: float
    round_up_fraction: bool


class CustomFieldOut(PublicAnswer):
    """One extra question on the application form."""

    key: str
    section: str = LEFT_OUT
    label: str
    type: CustomFieldType
    required: bool
    help_text: str = LEFT_OUT
    rows: list[str] = LEFT_OUT


class PortalSettingsOut(PublicAnswer):
    general_instructions: str
    required_documents_note: str
    fee_schedule_url: str
    fee_schedule_label: str
    payment_instructions: str
    payment_url: str
    valuation_brackets: list[ValuationBracketOut]
    outside_agencies: list[str]


class PermitTypeOut(PublicAnswer):
    id: int
    name: str
    description: str
    sort_order: int
    is_active: bool
    kind: PermitKind
    expiration_rule: ExpirationRule
    required_fields: list[str]
    custom_fields: list[CustomFieldOut]
    pricing_mode: PricingMode
    base_fee_cents: int | None
    state_surcharge_cents: int
    auto_issue_on_payment: bool
    requires_as_built: bool
    as_built_criteria: list[str]
    as_built_requirements_text: str
    as_built_approver_role: ApproverRole
    contractor_registration: ContractorRegistration
    decision_days: int | None
    decision_days_extended: int | None
    comes_with_purchase: bool


class ChecklistDocumentOut(PublicAnswer):
    name: str
    required: bool
    note: str = LEFT_OUT


class PermitUseOut(PublicAnswer):
    id: int
    permit_type_id: int
    name: str
    description: str
    fee_amount: str
    fee_note: str
    fee_text: str
    fee_formula: str
    # What an application is charged at once, or None; whether that depends on the project value; and what applicants read.
    charged_cents: int | None
    asks_value: bool
    apply_fee_text: str
    requires_plans: bool
    requires_coi: bool
    requires_survey: bool
    gives_occupancy: bool
    extra_documents: list[ChecklistDocumentOut]
    custom_fields: list[CustomFieldOut]
    sort_order: int
    is_active: bool
    upfront_fee_cents: int | None
    escrow_cents: int


class CatalogOut(PublicAnswer):
    settings: PortalSettingsOut
    types: list[PermitTypeOut]
    uses: list[PermitUseOut]


class PermitStatusOut(PublicAnswer):
    permit_number: str
    permit_type_name: str
    permit_use_name: str
    property_address: str
    status: PermitStatus
    created_at: str
    issued_at: str | None
