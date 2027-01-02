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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Pydantic request and response models for the permits module."""
from typing import get_args
import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator

from ...values.bounded_types import PHONE_LENGTH, Email, Phone, RequiredText, TypedCents, validate_jsonb_payload
from ...values.fee_formulas import FORMULA_LENGTH
from ...values.money import read_cents, require_one_amount
from ...payments.bill_fields import PaymentMethodIfAny
from .catalog.decision_deadline import MOST_DAYS
from .review.agencies import AGENCY_LENGTH
from .review.as_built import CRITERION_LENGTH
from .values import ApproverRole, ContractorRegistration, PerformedBy, ExpirationRule, PermitKind, PricingMode
from .values import ComplianceResult, ComplianceStatus, ContractorStatus, FeeItemStatus

PERMIT_FEE_LENGTH = 500  # characters in the fee of one permit, which may be in words

class ValuationBracketIn(BaseModel):
    max_valuation: float | None = Field(default=None, gt=0.0, le=1_000_000_000.0, allow_inf_nan=False)
    base_fee: float = Field(default=0.0, ge=0.0, le=1_000_000.0, allow_inf_nan=False)
    excess_over: float = Field(default=0.0, ge=0.0, le=1_000_000_000.0, allow_inf_nan=False)
    rate_per_unit: float = Field(default=0.0, ge=0.0, le=100_000.0, allow_inf_nan=False)
    unit_size: float = Field(default=1000.0, gt=0.0, le=1_000_000.0, allow_inf_nan=False)
    round_up_fraction: bool = False


AsBuiltCriterion = Annotated[str, Field(max_length=CRITERION_LENGTH)]


class PortalSettingsIn(BaseModel):
    general_instructions: str = Field(default="", max_length=20000)
    required_documents_note: str = Field(default="", max_length=1000)
    fee_schedule_url: str = Field(default="", max_length=2000)
    fee_schedule_label: str = Field(default="", max_length=500)
    payment_instructions: str = Field(default="", max_length=20000)
    payment_url: str = Field(default="", max_length=2000)
    valuation_brackets: list[ValuationBracketIn] | None = Field(default=None, max_length=50)
    # The agencies to choose from when a permit needs the approval of one. Left out, they stay as they are.
    outside_agencies: list[Annotated[str, Field(max_length=AGENCY_LENGTH)]] | None = Field(default=None, max_length=100)


class PermitTypeIn(BaseModel):
    name: RequiredText = Field(..., max_length=500)
    description: str = Field(default="", max_length=20000)
    sort_order: int = 0
    is_active: bool = True
    kind: PermitKind = "construction"
    expiration_rule: ExpirationRule = "none"
    required_fields: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(["property_address"]), max_length=200)
    custom_fields: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    workflow_template: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    pricing_mode: PricingMode = "quote_required"
    base_fee_cents: int | None = None
    state_surcharge_cents: int = 0
    auto_issue_on_payment: bool = False
    requires_as_built: bool = False
    # Empty: always required, when it is. Otherwise only for a project that meets one of these.
    as_built_criteria: list[AsBuiltCriterion] = Field(default_factory=list, max_length=30)
    as_built_requirements_text: str = Field(default="", max_length=20000)
    as_built_approver_role: ApproverRole = "city_engineer"
    contractor_registration: ContractorRegistration = "not_needed"
    # How long the city has to decide, and how long once an extension notice was sent. None is no deadline.
    decision_days: int | None = Field(default=None, ge=1, le=MOST_DAYS)
    decision_days_extended: int | None = Field(default=None, ge=1, le=MOST_DAYS)

    @field_validator("custom_fields", "workflow_template")
    @classmethod
    def _validate_jsonb(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


class PermitTypePatch(BaseModel):
    name: RequiredText | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    sort_order: int | None = None
    is_active: bool | None = None
    kind: PermitKind | None = None
    expiration_rule: ExpirationRule | None = None
    required_fields: list[Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=200)
    custom_fields: list[dict[str, Any]] | None = Field(default=None, max_length=100)
    workflow_template: list[dict[str, Any]] | None = Field(default=None, max_length=50)
    pricing_mode: PricingMode | None = None
    base_fee_cents: int | None = None
    state_surcharge_cents: int | None = None
    auto_issue_on_payment: bool | None = None
    requires_as_built: bool | None = None
    as_built_criteria: list[AsBuiltCriterion] | None = Field(default=None, max_length=30)
    as_built_requirements_text: str | None = Field(default=None, max_length=20000)
    as_built_approver_role: ApproverRole | None = None
    contractor_registration: ContractorRegistration | None = None
    decision_days: int | None = Field(default=None, ge=1, le=MOST_DAYS)
    decision_days_extended: int | None = Field(default=None, ge=1, le=MOST_DAYS)

    @field_validator("custom_fields", "workflow_template")
    @classmethod
    def _validate_jsonb(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


# Ticked on the catalog item itself, so they cannot be listed again.
_BUILT_IN_DOCUMENTS = ("design plans", "certificate of insurance", "land survey / photos")


class ChecklistDocument(BaseModel):
    """One more document a catalog item asks for."""

    name: RequiredText = Field(..., max_length=120)
    required: bool = True
    note: str = Field(default="", max_length=500)


def _clean_checklist(items: list[ChecklistDocument] | None) -> list[ChecklistDocument] | None:
    if items is None:
        return None
    seen: set[str] = set(_BUILT_IN_DOCUMENTS)
    for item in items:
        item.name = " ".join(item.name.split())
        item.note = item.note.strip()
        if item.name.lower() in seen:
            raise ValueError(f"'{item.name}' is already on the checklist")
        seen.add(item.name.lower())
    return items


class PermitUseIn(BaseModel):
    permit_type_id: int
    name: RequiredText = Field(..., max_length=500)
    description: str = Field(default="", max_length=20000)
    # One amount, which is charged. Anything else about the price, such as "Varies by size", is the note.
    fee_amount: str = Field(default="", max_length=32)
    fee_note: str = Field(default="", max_length=500)
    # Charged when the application is submitted, such as "$50 + $8 per $1,000 of value".
    fee_formula: str = Field(default="", max_length=FORMULA_LENGTH)
    requires_plans: bool = False
    requires_coi: bool = False
    requires_survey: bool = False
    gives_occupancy: bool = False
    extra_documents: list[ChecklistDocument] = Field(default_factory=list, max_length=30)
    # Asked after the questions of the category.
    custom_fields: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    sort_order: int = 0
    is_active: bool = True
    gl_account_code: str = Field(default="", max_length=1000)
    # None charges what the permit type charges; 0 charges nothing when the application is submitted.
    upfront_fee_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    escrow_cents: int = Field(default=0, ge=0, le=100_000_000)

    @field_validator("extra_documents")
    @classmethod
    def _checklist(cls, v: list[ChecklistDocument] | None) -> list[ChecklistDocument] | None:
        return _clean_checklist(v)

    @field_validator("custom_fields")
    @classmethod
    def _validate_jsonb(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


class PermitUsePatch(BaseModel):
    permit_type_id: int | None = None
    name: RequiredText | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    fee_amount: str | None = Field(default=None, max_length=32)
    fee_note: str | None = Field(default=None, max_length=500)
    fee_formula: str | None = Field(default=None, max_length=FORMULA_LENGTH)
    requires_plans: bool | None = None
    requires_coi: bool | None = None
    requires_survey: bool | None = None
    gives_occupancy: bool | None = None
    extra_documents: list[ChecklistDocument] | None = Field(default=None, max_length=30)
    custom_fields: list[dict[str, Any]] | None = Field(default=None, max_length=100)
    sort_order: int | None = None
    is_active: bool | None = None
    gl_account_code: str | None = Field(default=None, max_length=1000)
    upfront_fee_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    escrow_cents: int | None = Field(default=None, ge=0, le=100_000_000)

    @field_validator("extra_documents")
    @classmethod
    def _checklist(cls, v: list[ChecklistDocument] | None) -> list[ChecklistDocument] | None:
        return _clean_checklist(v)

    @field_validator("custom_fields")
    @classmethod
    def _validate_jsonb(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


def validate_estimate(value: str) -> str:
    """An estimated project value: one amount, or nothing. Kept as it was typed."""
    clean = value.strip()
    try:
        read_cents(clean)
    except ValueError:
        raise ValueError("Enter one amount, such as $15,000, or leave it empty") from None
    return clean


class PermitCreateIn(BaseModel):
    permit_type_id: int
    permit_use_id: int
    applicant_name: str = Field(default="", max_length=500)
    applicant_email: Email = ""
    applicant_phone: Phone = ""
    property_address: str = Field(default="", max_length=500)
    building_name: str = Field(default="", max_length=500)
    suite_name: str = Field(default="", max_length=500)
    parcel_id: str = Field(default="", max_length=500)
    owner_name: str = Field(default="", max_length=500)
    contractor_id: int | None = None
    contractor_name: str = Field(default="", max_length=500)
    contractor_license: str = Field(default="", max_length=500)
    performed_by: PerformedBy = ""
    project_description: str = Field(default="", max_length=20000)
    estimated_value: str = Field(default="", max_length=500)
    accepted_terms: bool = False
    save_as_draft: bool = False
    project_name: str = Field(default="", max_length=500)
    custom_data: dict[str, Any] = Field(default_factory=dict, max_length=100)
    prerequisite_permit_id: int | None = None
    related_permit_id: int | None = None

    _validate_estimated_value = field_validator("estimated_value")(validate_estimate)

    @field_validator("custom_data")
    @classmethod
    def validate_custom_data(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


class PermitDraftPatchIn(BaseModel):
    permit_type_id: int | None = None
    permit_use_id: int | None = None
    applicant_name: str | None = Field(default=None, max_length=500)
    applicant_email: Email | None = None
    applicant_phone: str | None = Field(default=None, max_length=PHONE_LENGTH)
    property_address: str | None = Field(default=None, max_length=500)
    building_name: str | None = Field(default=None, max_length=500)
    suite_name: str | None = Field(default=None, max_length=500)
    parcel_id: str | None = Field(default=None, max_length=500)
    owner_name: str | None = Field(default=None, max_length=500)
    contractor_id: int | None = None
    contractor_name: str | None = Field(default=None, max_length=500)
    contractor_license: str | None = Field(default=None, max_length=500)
    performed_by: PerformedBy | None = None
    project_description: str | None = Field(default=None, max_length=20000)
    estimated_value: str | None = Field(default=None, max_length=500)
    accepted_terms: bool | None = None
    project_name: str | None = Field(default=None, max_length=500)
    prerequisite_permit_id: int | None = None  # sent only when it was changed; null removes it
    custom_data: dict[str, Any] | None = Field(default=None, max_length=100)


    @field_validator("custom_data")
    @classmethod
    def validate_custom_data(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


class PermitLinkIn(BaseModel):
    related_permit_id: int
    relationship: Literal["enabled_by", "enables", "related"] = "enabled_by"
    notes: str = Field(default="", max_length=20000)


class PermitPatchIn(BaseModel):
    status: str | None = Field(default=None, max_length=120)
    fee_amount: str | None = Field(default=None, max_length=PERMIT_FEE_LENGTH)
    payment_status: str | None = Field(default=None, max_length=1000)
    review_notes: str | None = Field(default=None, max_length=20000)
    assigned_to: str | None = Field(default=None, max_length=500)
    expires_at: str | None = Field(default=None, max_length=64)
    assessment_final_date: str | None = Field(default=None, max_length=64)
    applicant_name: str | None = Field(default=None, max_length=500)
    applicant_email: Email | None = None
    applicant_phone: str | None = Field(default=None, max_length=PHONE_LENGTH)
    property_address: str | None = Field(default=None, max_length=500)
    building_name: str | None = Field(default=None, max_length=500)
    suite_name: str | None = Field(default=None, max_length=500)
    parcel_id: str | None = Field(default=None, max_length=500)
    owner_name: str | None = Field(default=None, max_length=500)
    contractor_id: int | None = None
    contractor_name: str | None = Field(default=None, max_length=500)
    contractor_license: str | None = Field(default=None, max_length=500)
    performed_by: PerformedBy | None = None
    project_description: str | None = Field(default=None, max_length=20000)
    estimated_value: str | None = Field(default=None, max_length=500)
    project_name: str | None = Field(default=None, max_length=500)
    custom_data: dict[str, Any] | None = Field(default=None, max_length=100)
    planning_data: dict[str, Any] | None = Field(default=None, max_length=50)
    parcel_verified: bool | None = None
    # The review step that this decision finishes, so that one press is one change and one email.
    approves_step: int | None = None


    @field_validator("custom_data", "planning_data")
    @classmethod
    def _validate_jsonb(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


CONTRACTOR_STATUSES = get_args(ContractorStatus)


class ContractorIn(BaseModel):
    license_number: RequiredText = Field(..., max_length=500)
    business_name: RequiredText = Field(..., max_length=500)
    license_type: str = Field(default="General Contractor", max_length=500)
    contact_name: str = Field(default="", max_length=500)
    email: Email = ""
    phone: Phone = ""
    address: str = Field(default="", max_length=500)
    license_expires_at: str = Field(default="", max_length=64)
    insurance_carrier: str = Field(default="", max_length=1000)
    insurance_policy_no: str = Field(default="", max_length=1000)
    insurance_expires_at: str = Field(default="", max_length=64)
    bond_amount: str = Field(default="", max_length=500)
    bond_expires_at: str = Field(default="", max_length=64)
    status: str = Field(default="active", max_length=120)
    notes: str = Field(default="", max_length=20000)


    _one_bond = field_validator("bond_amount")(require_one_amount)


class ContractorSelfRegisterIn(BaseModel):
    license_number: RequiredText = Field(..., max_length=500)
    business_name: RequiredText = Field(..., max_length=500)
    license_type: str = Field(default="General Contractor", max_length=500)
    contact_name: str = Field(default="", max_length=500)
    email: Email = ""
    phone: Phone = ""
    address: str = Field(default="", max_length=500)
    license_expires_at: str = Field(default="", max_length=64)
    insurance_carrier: str = Field(default="", max_length=1000)
    insurance_policy_no: str = Field(default="", max_length=1000)
    insurance_expires_at: str = Field(default="", max_length=64)
    bond_amount: str = Field(default="", max_length=500)
    bond_expires_at: str = Field(default="", max_length=64)


    _one_bond = field_validator("bond_amount")(require_one_amount)


class ContractorSelfPatchIn(BaseModel):
    license_number: RequiredText | None = Field(default=None, max_length=500)
    business_name: RequiredText | None = Field(default=None, max_length=500)
    license_type: str | None = Field(default=None, max_length=500)
    contact_name: str | None = Field(default=None, max_length=500)
    email: Email | None = None
    phone: Phone | None = None
    address: str | None = Field(default=None, max_length=500)
    license_expires_at: str | None = Field(default=None, max_length=64)
    insurance_carrier: str | None = Field(default=None, max_length=1000)
    insurance_policy_no: str | None = Field(default=None, max_length=1000)
    insurance_expires_at: str | None = Field(default=None, max_length=64)
    bond_amount: str | None = Field(default=None, max_length=500)
    bond_expires_at: str | None = Field(default=None, max_length=64)


    _one_bond = field_validator("bond_amount")(require_one_amount)


class ContractorPatch(BaseModel):
    license_number: RequiredText | None = Field(default=None, max_length=500)
    business_name: RequiredText | None = Field(default=None, max_length=500)
    license_type: str | None = Field(default=None, max_length=500)
    contact_name: str | None = Field(default=None, max_length=500)
    email: Email | None = None
    phone: Phone | None = None
    address: str | None = Field(default=None, max_length=500)
    license_expires_at: str | None = Field(default=None, max_length=64)
    insurance_carrier: str | None = Field(default=None, max_length=1000)
    insurance_policy_no: str | None = Field(default=None, max_length=1000)
    insurance_expires_at: str | None = Field(default=None, max_length=64)
    bond_amount: str | None = Field(default=None, max_length=500)
    bond_expires_at: str | None = Field(default=None, max_length=64)
    status: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=20000)


    _one_bond = field_validator("bond_amount")(require_one_amount)


class ParcelIn(BaseModel):
    parcel_id: RequiredText = Field(..., max_length=500)
    address: str = Field(default="", max_length=500)
    building_name: str = Field(default="", max_length=500)
    suite_name: str = Field(default="", max_length=500)
    owner_name: str = Field(default="", max_length=500)
    lot: str = Field(default="", max_length=1000)
    block: str = Field(default="", max_length=1000)
    section: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=20000)
    zoning_district: str = Field(default="", max_length=1000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)


class ParcelPatch(BaseModel):
    """Permits name a parcel by its ID, so the ID stays."""

    address: str | None = Field(default=None, max_length=500)
    building_name: str | None = Field(default=None, max_length=500)
    suite_name: str | None = Field(default=None, max_length=500)
    owner_name: str | None = Field(default=None, max_length=500)
    lot: str | None = Field(default=None, max_length=1000)
    block: str | None = Field(default=None, max_length=1000)
    section: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=20000)
    zoning_district: str | None = Field(default=None, max_length=1000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)


class WorkflowStepIn(BaseModel):
    step_name: RequiredText = Field(..., max_length=500)
    department: str = Field(default="", max_length=500)
    assigned_to: str = Field(default="", max_length=500)
    status: str = Field(default="pending", max_length=120)
    notes: str = Field(default="", max_length=20000)


class WorkflowStepPatch(BaseModel):
    status: str | None = Field(default=None, max_length=120)
    # What the applicant must change, sent to them with "revisions_required". `notes` stays internal.
    applicant_message: str | None = Field(default=None, max_length=20000)
    assigned_to: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=20000)


class InspectionIn(BaseModel):
    inspection_type: RequiredText = Field(..., max_length=1000)
    scheduled_date: str = Field(default="", max_length=64)
    requested_window: str = Field(default="", max_length=1000)
    inspector: str = Field(default="", max_length=1000)
    result: str = Field(default="scheduled", max_length=1000)
    notes: str = Field(default="", max_length=20000)
    checklist: list[dict[str, Any]] | None = Field(default=None, max_length=100)

    @field_validator("checklist")
    @classmethod
    def _validate_checklist(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


MAX_SIGNATURE_CHARS = 200_000
_SIGNATURE_RE = re.compile(r"data:image/png;base64,iVBORw0KGgo[A-Za-z0-9+/]*={0,2}")


class InspectionPatch(BaseModel):
    scheduled_date: str | None = Field(default=None, max_length=64)
    requested_window: str | None = Field(default=None, max_length=1000)
    inspector: str | None = Field(default=None, max_length=1000)
    result: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=20000)
    checklist: list[dict[str, Any]] | None = Field(default=None, max_length=100)
    signature_data: str | None = Field(default=None, max_length=MAX_SIGNATURE_CHARS)
    signed_by: str | None = Field(default=None, max_length=1000)
    # Staff confirm the day an applicant asked for. Naming an inspector does not.
    accept_request: bool = False

    @field_validator("signature_data")
    @classmethod
    def _validate_signature(cls, v: str | None) -> str | None:
        if v and not _SIGNATURE_RE.fullmatch(v):
            raise ValueError("Signature must be a PNG image")
        return v

    @field_validator("checklist")
    @classmethod
    def _validate_checklist(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


class PermitMessageIn(BaseModel):
    body: RequiredText = Field(..., max_length=20000)
    is_internal: bool = False


FEE_ENTRY_TYPES = ("fee", "payment", "refund", "waiver", "escrow_deposit", "escrow_refund", "escrow_charge")
FEE_CATEGORIES = ("base_permit", "state_surcharge", "admin", "planner", "engineer", "consultant", "other")
FEE_ITEM_STATUSES = get_args(FeeItemStatus)


class FeeEntryIn(BaseModel):
    entry_type: str = Field(default="fee", max_length=1000)
    category: str = Field(default="other", max_length=120)
    description: RequiredText = Field(..., max_length=20000)
    amount_cents: TypedCents = Field(..., alias="amount_dollars")
    status: str = Field(default="", max_length=120)
    invoice_ref: str = Field(default="", max_length=1000)
    invoice_date: str = Field(default="", max_length=64)
    payment_method: PaymentMethodIfAny = Field(default="", max_length=64)
    reference_number: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=20000)
    # Required with status "paid" on a fee: what was paid toward it.
    amount_paid_cents: TypedCents | None = Field(default=None, alias="amount_paid_dollars")


class FeeEntryPatch(BaseModel):
    description: RequiredText | None = Field(default=None, max_length=20000)
    amount_cents: TypedCents | None = Field(default=None, alias="amount_dollars")
    category: str | None = Field(default=None, max_length=120)
    status: str | None = Field(default=None, max_length=120)
    invoice_ref: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=20000)
    # Required with status "paid" on a fee; the method and reference go on the payment it records.
    amount_paid_cents: TypedCents | None = Field(default=None, alias="amount_paid_dollars")
    payment_method: PaymentMethodIfAny = Field(default="", max_length=64)
    reference_number: str = Field(default="", max_length=500)


COMPLIANCE_PROGRAM_STATUSES = get_args(ComplianceStatus)
COMPLIANCE_RESULTS = get_args(ComplianceResult)


class AsBuiltReviewIn(BaseModel):
    action: Literal["approve", "request_revisions"]
    notes: str = Field(default="", max_length=20000)


class AsBuiltCriteriaIn(BaseModel):
    """The criteria that the project meets. None of them means that it needs no drawing."""

    met: list[AsBuiltCriterion] = Field(max_length=60)


class ComplianceProgramIn(BaseModel):
    program_type: str = Field(default="Rental Housing", max_length=1000)
    property_address: RequiredText = Field(..., max_length=500)
    parcel_id: str = Field(default="", max_length=500)
    unit_count: int = Field(default=1, ge=1, le=100_000)
    owner_name: str = Field(default="", max_length=500)
    local_agent_name: str = Field(default="", max_length=500)
    local_agent_phone: Phone = ""
    local_agent_email: Email = ""
    cycle_months: int = Field(default=12, ge=1, le=600)
    last_inspected_date: str = Field(default="", max_length=64)
    next_inspection_date: str = Field(default="", max_length=64)
    last_result: str = Field(default="pending", max_length=1000)
    inspector: str = Field(default="", max_length=1000)
    certificate_number: str = Field(default="", max_length=500)
    status: str = Field(default="active", max_length=120)
    notes: str = Field(default="", max_length=20000)



class ComplianceProgramPatch(BaseModel):
    program_type: str | None = Field(default=None, max_length=1000)
    property_address: RequiredText | None = Field(default=None, max_length=500)
    parcel_id: str | None = Field(default=None, max_length=500)
    unit_count: int | None = Field(default=None, ge=1, le=100_000)
    owner_name: str | None = Field(default=None, max_length=500)
    local_agent_name: str | None = Field(default=None, max_length=500)
    local_agent_phone: Phone | None = None
    local_agent_email: Email | None = None
    cycle_months: int | None = Field(default=None, ge=1, le=600)
    last_inspected_date: str | None = Field(default=None, max_length=64)
    next_inspection_date: str | None = Field(default=None, max_length=64)
    last_result: str | None = Field(default=None, max_length=1000)
    inspector: str | None = Field(default=None, max_length=1000)
    certificate_number: str | None = Field(default=None, max_length=500)
    status: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=20000)



class ComplianceRecordInspectionIn(BaseModel):
    result: str = Field(default="passed", max_length=1000)
    inspected_date: str = Field(default="", max_length=64)
    inspector: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=20000)

