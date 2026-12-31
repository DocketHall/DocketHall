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

from ...answers import PublicAnswer


class ValuationBracketOut(PublicAnswer):
    max_valuation: float | None
    base_fee: float
    excess_over: float
    rate_per_unit: float
    unit_size: float
    round_up_fraction: bool


class CustomFieldOut(PublicAnswer):
    """One extra question on the application form."""

    key: str | None = None
    section: str | None = None
    label: str | None = None
    type: str | None = None
    required: bool | None = None
    help_text: str | None = None
    options: list[str] | None = None
    rows: list[str] | None = None


class PortalSettingsOut(PublicAnswer):
    general_instructions: str | None = None
    required_documents_note: str | None = None
    fee_schedule_url: str | None = None
    fee_schedule_label: str | None = None
    payment_instructions: str | None = None
    payment_url: str | None = None
    valuation_brackets: list[ValuationBracketOut]


class PermitTypeOut(PublicAnswer):
    id: int
    name: str | None
    description: str | None
    sort_order: int | None
    is_active: bool
    kind: str
    expiration_rule: str
    required_fields: list[str]
    custom_fields: list[CustomFieldOut]
    pricing_mode: str
    base_fee_cents: int | None
    state_surcharge_cents: int
    auto_issue_on_payment: bool
    requires_as_built: bool
    as_built_requirements_text: str
    as_built_approver_role: str
    decision_days: int | None
    decision_days_extended: int | None
    comes_with_purchase: bool


class ChecklistDocumentOut(PublicAnswer):
    name: str
    required: bool
    note: str


class PermitUseOut(PublicAnswer):
    id: int
    permit_type_id: int
    name: str | None
    description: str | None
    fee_amount: str | None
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
    sort_order: int | None
    is_active: bool
    upfront_fee_cents: int | None
    escrow_cents: int


class CatalogOut(PublicAnswer):
    settings: PortalSettingsOut
    types: list[PermitTypeOut]
    uses: list[PermitUseOut]


class PermitStatusOut(PublicAnswer):
    permit_number: str | None
    permit_type_name: str | None
    permit_use_name: str | None
    property_address: str | None
    status: str | None
    created_at: str | None
    issued_at: str | None
