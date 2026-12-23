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

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from typing import Any

from ..answers import Answer


class PortalSettingsOut(Answer):
    general_instructions: str | None = None
    required_documents_note: str | None = None
    fee_schedule_url: str | None = None
    fee_schedule_label: str | None = None
    payment_instructions: str | None = None
    payment_url: str | None = None
    valuation_brackets: list[Any]


class PermitTypeOut(Answer):
    id: int
    name: str | None
    description: str | None
    sort_order: int | None
    is_active: bool
    kind: str
    expiration_rule: str
    required_fields: list[Any]
    custom_fields: list[Any]
    workflow_template: list[Any]
    pricing_mode: str
    base_fee_cents: int | None
    state_surcharge_cents: int
    auto_issue_on_payment: bool
    requires_as_built: bool
    as_built_requirements_text: str
    as_built_approver_role: str
    sold_by_spot: bool


class PermitUseOut(Answer):
    id: int
    permit_type_id: int
    name: str | None
    description: str | None
    fee_amount: str | None
    requires_plans: bool
    requires_coi: bool
    requires_survey: bool
    sort_order: int | None
    is_active: bool
    gl_account_code: str
    upfront_fee_cents: int | None
    escrow_cents: int


class CatalogOut(Answer):
    settings: PortalSettingsOut
    types: list[PermitTypeOut]
    uses: list[PermitUseOut]


class PermitStatusOut(Answer):
    permit_number: str | None
    permit_type_name: str | None
    permit_use_name: str | None
    property_address: str | None
    status: str | None
    created_at: str | None
    issued_at: str | None
