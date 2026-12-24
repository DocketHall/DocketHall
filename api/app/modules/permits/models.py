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
import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator

from ...contact_answers import CONTACT_KINDS, check_contact_answer
from ...email_addresses import validate_email_field, validate_optional_email
from ...bounded_types import validate_jsonb_payload
from ...field_errors import field_error
from ...money import read_cents
from ...phone_numbers import validate_phone_field

class CertificateOverrideIn(BaseModel):
    reason: str = Field(max_length=2000)

    @field_validator("reason")
    @classmethod
    def _needs_a_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a reason")
        return value.strip()


class ValuationBracketIn(BaseModel):
    max_valuation: float | None = Field(default=None, gt=0.0, le=1_000_000_000.0, allow_inf_nan=False)
    base_fee: float = Field(default=0.0, ge=0.0, le=1_000_000.0, allow_inf_nan=False)
    excess_over: float = Field(default=0.0, ge=0.0, le=1_000_000_000.0, allow_inf_nan=False)
    rate_per_unit: float = Field(default=0.0, ge=0.0, le=100_000.0, allow_inf_nan=False)
    unit_size: float = Field(default=1000.0, gt=0.0, le=1_000_000.0, allow_inf_nan=False)
    round_up_fraction: bool = False


class PortalSettingsIn(BaseModel):
    general_instructions: str = Field(default="", max_length=20000)
    required_documents_note: str = Field(default="", max_length=1000)
    fee_schedule_url: str = Field(default="", max_length=2000)
    fee_schedule_label: str = Field(default="", max_length=500)
    payment_instructions: str = Field(default="", max_length=20000)
    payment_url: str = Field(default="", max_length=2000)
    valuation_brackets: list[ValuationBracketIn] | None = Field(default=None, max_length=50)


_REQUIRED_FIELD_LABELS = {
    "applicant_email": "Email Address",
    "applicant_phone": "Phone Number",
    "property_address": "Location / Land Address",
    "building_name": "Building / Beach / Zone",
    "suite_name": "Suite / Rack / Slot #",
    "parcel_id": "Parcel Number",
    "owner_name": "Owner Name",
    "contractor_name": "Contractor Name",
    "contractor_license": "Contractor License #",
    "estimated_value": "Estimated Value",
    "project_description": "Description / Vessel Details",
}


VARIANCE_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "legal_description",
        "section": "E. Legal Description",
        "label": "Legal Description of Property",
        "type": "textarea",
        "required": False,
        "help_text": "Lot, Block, Subdivision, or metes & bounds from deed/survey.",
    },
    {
        "key": "city_code_sections",
        "section": "G. Applicable City Code Sections",
        "label": "City Code Section(s) from which variance is requested",
        "type": "text",
        "required": True,
        "help_text": "List the specific zoning or city code section numbers (e.g., Section 302.040 Setbacks).",
    },
    {
        "key": "variance_request_details",
        "section": "H. Variance Request",
        "label": "State how you wish to vary from the City Code",
        "type": "textarea",
        "required": True,
        "help_text": "Describe exact dimensions, setbacks, height, or impervious surface relief requested.",
    },
    {
        "key": "practical_difficulties_unique",
        "section": "J. Variance Criteria",
        "label": "1. Are there practical difficulties or particular hardships due to unique circumstances of the property?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Explain why the lot shape, topography, wetlands, or existing conditions make compliance difficult.",
    },
    {
        "key": "strict_interpretation_hardship",
        "section": "J. Variance Criteria",
        "label": "2. Would strict interpretation of the Zoning Ordinance deprive the property of reasonable use?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Explain how the variance puts the property to use in a reasonable manner permitted by the ordinance.",
    },
    {
        "key": "not_self_created",
        "section": "J. Variance Criteria",
        "label": "3. Are the unique circumstances NOT created by the landowner?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Confirm the plight is due to circumstances unique to the property and not created by the owner.",
    },
    {
        "key": "no_special_privilege",
        "section": "J. Variance Criteria",
        "label": "4. Will granting the variance avoid conferring a special privilege denied to neighboring properties?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Economic considerations alone do not constitute practical difficulties.",
    },
    {
        "key": "essential_character_preserved",
        "section": "J. Variance Criteria",
        "label": "5. Is the variance in harmony with the Zoning Ordinance and will it preserve the essential character of the locality?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Address neighborhood character, views, drainage, and public health/safety.",
    },
    {
        "key": "other_gov_permits",
        "section": "K. Other Governmental Permits",
        "label": "Are other governmental permits required (DNR, Watershed District, County, State)?",
        "type": "yes_no_explain",
        "required": False,
        "help_text": "If Yes, list the agency and permit status or attach copies.",
    },
    {
        "key": "exceeds_25_impervious",
        "section": "L. Impervious Surface",
        "label": "Does the proposed project exceed 25% total impervious surface on the lot?",
        "type": "yes_no_explain",
        "required": False,
        "help_text": "Explain mitigation or stormwater plan if exceeding 25%.",
    },
    {
        "key": "impervious_surface_table",
        "section": "L. Impervious Surface",
        "label": "Impervious Surface Breakdown (sq ft)",
        "type": "impervious_table",
        "required": False,
        "help_text": "Enter Existing, Proposed, and Change (sq ft) for each applicable surface.",
        "rows": [
            "Home Footprint",
            "Garage",
            "Deck / Porch / Patio",
            "Driveway / Parking",
            "Sidewalks / Walkways",
            "Shed / Accessory Structures",
            "Pool / Spa",
            "Retaining Walls / Other",
            "Total Impervious Surface (sq ft)",
            "Lot Area / % Impervious",
        ],
    },
]

VACANT_BUILDING_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "vacancy_start_date",
        "section": "Vacancy Details",
        "label": "Date Building Became Vacant",
        "type": "date",
        "required": True,
    },
    {
        "key": "vacancy_reason",
        "section": "Vacancy Details",
        "label": "Reason for Vacancy & Expected Duration",
        "type": "textarea",
        "required": True,
    },
    {
        "key": "maintenance_contact",
        "section": "Emergency & Maintenance Contact",
        "label": "Local Caretaker / Property Manager (Name, Address & 24-Hr Phone)",
        "type": "text",
        "required": True,
    },
    {
        "key": "utilities_secured",
        "section": "Property Security & Safety",
        "label": "Are all doors/windows secured and utilities safely maintained or shut off?",
        "type": "yes_no_explain",
        "required": True,
    },
]

HOME_OCCUPANCY_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "business_name",
        "section": "Home Occupation Details",
        "label": "Business / Trade Name",
        "type": "text",
        "required": True,
    },
    {
        "key": "business_description",
        "section": "Home Occupation Details",
        "label": "Describe the nature of the home occupation and activities conducted on-site",
        "type": "textarea",
        "required": True,
    },
    {
        "key": "floor_area_pct",
        "section": "Zoning Compliance Checklist",
        "label": "Percentage of dwelling floor area used for the home occupation (%)",
        "type": "number",
        "required": True,
    },
    {
        "key": "nonresident_employees",
        "section": "Zoning Compliance Checklist",
        "label": "Will any non-resident employees work on the premises?",
        "type": "yes_no_explain",
        "required": True,
    },
    {
        "key": "customer_traffic",
        "section": "Zoning Compliance Checklist",
        "label": "Expected customer/client visits or deliveries per week & off-street parking available",
        "type": "textarea",
        "required": True,
    },
    {
        "key": "exterior_signage_storage",
        "section": "Zoning Compliance Checklist",
        "label": "Any exterior signage, outdoor storage, noise, or equipment visible from neighboring properties?",
        "type": "yes_no_explain",
        "required": True,
    },
]

ESCROW_REFUND_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "original_permit_number",
        "section": "Escrow & Permit Reference",
        "label": "Original Permit / Application Number",
        "type": "text",
        "required": True,
    },
    {
        "key": "escrow_amount",
        "section": "Escrow & Permit Reference",
        "label": "Escrow Deposit Amount ($)",
        "type": "number",
        "required": True,
    },
    {
        "key": "completion_date",
        "section": "Escrow & Permit Reference",
        "label": "Project Completion / Final Inspection Date",
        "type": "date",
        "required": True,
    },
    {
        "key": "payee_name_address",
        "section": "Refund Payee",
        "label": "Payee Name & Mailing Address for Refund Check",
        "type": "textarea",
        "required": True,
    },
]

ROW_FRANCHISEE_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "company_name",
        "section": "Franchisee Registration",
        "label": "Franchisee / Utility Company Legal Name",
        "type": "text",
        "required": True,
    },
    {
        "key": "franchise_authority",
        "section": "Franchisee Registration",
        "label": "Franchise Ordinance / Statutory Authority",
        "type": "text",
        "required": False,
    },
    {
        "key": "emergency_contact",
        "section": "24/7 Operations Contact",
        "label": "24-Hour Emergency Dispatch Contact (Name & Phone)",
        "type": "text",
        "required": True,
    },
    {
        "key": "facilities_scope",
        "section": "24/7 Operations Contact",
        "label": "Summary of facilities or work planned in City Right-of-Way",
        "type": "textarea",
        "required": False,
    },
]

def clean_workflow_template(steps: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    if steps is None:
        return None
    out: list[dict[str, Any]] = []
    for raw in steps:
        if not isinstance(raw, dict):
            continue
        step_name = str(raw.get("step_name") or "").strip()[:120]
        if not step_name:
            continue
        out.append({
            "step_name": step_name,
            "department": str(raw.get("department") or "").strip()[:80],
            "assigned_to": str(raw.get("assigned_to") or "").strip()[:120],
        })
    return out


_VALID_CUSTOM_FIELD_TYPES = {"text", "textarea", "number", "date", "yes_no_explain", "impervious_table", *CONTACT_KINDS}


def clean_custom_fields(fields: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    if fields is None:
        return None
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(fields):
        if not isinstance(raw, dict):
            continue
        label = str(raw.get("label") or "").strip()
        if not label:
            continue
        raw_key = str(raw.get("key") or "").strip().lower()
        key = "".join(c if (c.isalnum() or c == "_") else "_" for c in raw_key).strip("_")
        if not key:
            key = "".join(c if (c.isalnum() or c == "_") else "_" for c in label.lower()).strip("_")[:40] or f"field_{idx + 1}"
        if key in seen:
            key = f"{key}_{idx + 1}"
        seen.add(key)
        ftype = str(raw.get("type") or "text").strip()
        if ftype not in _VALID_CUSTOM_FIELD_TYPES:
            ftype = "text"
        item: dict[str, Any] = {
            "key": key,
            "section": str(raw.get("section") or "").strip(),
            "label": label,
            "type": ftype,
            "required": bool(raw.get("required", False)),
            "help_text": str(raw.get("help_text") or "").strip(),
        }
        if ftype == "impervious_table":
            raw_rows = raw.get("rows")
            rows = [str(r).strip() for r in raw_rows if str(r).strip()] if isinstance(raw_rows, list) else []
            item["rows"] = rows or [
                "Home Footprint",
                "Garage",
                "Deck / Porch / Patio",
                "Driveway / Parking",
                "Total Impervious Surface (sq ft)",
            ]
        out.append(item)
    return out


def clean_custom_data(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if str(k).strip()}


def validate_custom_data(custom_fields: list[dict[str, Any]], custom_data: dict[str, Any], type_name: str) -> None:  # noqa: C901
    for f in custom_fields:
        try:
            check_contact_answer(f.get("type") or "text", custom_data.get(f["key"]))
        except ValueError as exc:
            raise field_error(str(exc), ("custom_data", f["key"])) from exc
        if not f.get("required"):
            continue
        key = f["key"]
        label = f.get("label") or key
        ftype = f.get("type") or "text"
        val = custom_data.get(key)
        if ftype == "yes_no_explain":
            ans = str(val.get("answer") or "").strip().lower() if isinstance(val, dict) else ""
            exp = str(val.get("explanation") or "").strip() if isinstance(val, dict) else ""
            if ans not in ("yes", "no") or not exp:
                raise field_error(f"'{label}' requires a Yes/No selection and explanation for {type_name}", ("custom_data", key))
        elif ftype == "impervious_table":
            has_any = False
            if isinstance(val, dict):
                for row_vals in val.values():
                    if isinstance(row_vals, dict) and any(str(row_vals.get(col) or "").strip() for col in ("existing", "proposed", "change")):
                        has_any = True
                        break
            if not has_any:
                raise field_error(f"'{label}' requires at least one entry for {type_name}", ("custom_data", key))
        else:
            if not str(val or "").strip():
                raise field_error(f"'{label}' is required for {type_name}", ("custom_data", key))


def clean_required_fields(fields: list[str] | None) -> list[str] | None:
    if fields is None:
        return None
    out: list[str] = []
    seen: set[str] = set()
    for f in fields:
        k = str(f or "").strip()
        if k in _REQUIRED_FIELD_LABELS and k not in seen:
            out.append(k)
            seen.add(k)
    return out


class PermitTypeIn(BaseModel):
    name: str = Field(..., max_length=500)
    description: str = Field(default="", max_length=20000)
    sort_order: int = 0
    is_active: bool = True
    kind: Literal["construction", "annual_license"] = "construction"
    expiration_rule: Literal["none", "calendar_year", "one_year"] = "none"
    required_fields: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(["property_address"]), max_length=200)
    custom_fields: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    workflow_template: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    pricing_mode: Literal["fixed_instant", "base_plus_review", "quote_required"] = "quote_required"
    base_fee_cents: int | None = None
    state_surcharge_cents: int = 0
    auto_issue_on_payment: bool = False
    requires_as_built: bool = False
    as_built_requirements_text: str = Field(default="", max_length=20000)
    as_built_approver_role: Literal["building_inspector", "city_engineer", "zoning_admin", "clerk"] = "city_engineer"

    @field_validator("custom_fields", "workflow_template")
    @classmethod
    def _validate_jsonb(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


class PermitTypePatch(BaseModel):
    name: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    sort_order: int | None = None
    is_active: bool | None = None
    kind: Literal["construction", "annual_license"] | None = None
    expiration_rule: Literal["none", "calendar_year", "one_year"] | None = None
    required_fields: list[Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=200)
    custom_fields: list[dict[str, Any]] | None = Field(default=None, max_length=100)
    workflow_template: list[dict[str, Any]] | None = Field(default=None, max_length=50)
    pricing_mode: Literal["fixed_instant", "base_plus_review", "quote_required"] | None = None
    base_fee_cents: int | None = None
    state_surcharge_cents: int | None = None
    auto_issue_on_payment: bool | None = None
    requires_as_built: bool | None = None
    as_built_requirements_text: str | None = Field(default=None, max_length=20000)
    as_built_approver_role: Literal["building_inspector", "city_engineer", "zoning_admin", "clerk"] | None = None

    @field_validator("custom_fields", "workflow_template")
    @classmethod
    def _validate_jsonb(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


# Ticked on the catalog item itself, so they cannot be listed again.
_BUILT_IN_DOCUMENTS = ("design plans", "certificate of insurance", "land survey / photos")


class ChecklistDocument(BaseModel):
    """One more document a catalog item asks for."""

    name: str = Field(..., max_length=120)
    required: bool = True
    note: str = Field(default="", max_length=500)


def _clean_checklist(items: list[ChecklistDocument] | None) -> list[ChecklistDocument] | None:
    if items is None:
        return None
    seen: set[str] = set(_BUILT_IN_DOCUMENTS)
    for item in items:
        item.name = " ".join(item.name.split())
        item.note = item.note.strip()
        if not item.name:
            raise ValueError("Enter a name for each document")
        if item.name.lower() in seen:
            raise ValueError(f"'{item.name}' is already on the checklist")
        seen.add(item.name.lower())
    return items


class PermitUseIn(BaseModel):
    permit_type_id: int
    name: str = Field(..., max_length=500)
    description: str = Field(default="", max_length=20000)
    fee_amount: str = Field(default="", max_length=500)
    requires_plans: bool = False
    requires_coi: bool = False
    requires_survey: bool = False
    extra_documents: list[ChecklistDocument] = Field(default_factory=list, max_length=30)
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


class PermitUsePatch(BaseModel):
    permit_type_id: int | None = None
    name: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    fee_amount: str | None = Field(default=None, max_length=500)
    requires_plans: bool | None = None
    requires_coi: bool | None = None
    requires_survey: bool | None = None
    extra_documents: list[ChecklistDocument] | None = Field(default=None, max_length=30)
    sort_order: int | None = None
    is_active: bool | None = None
    gl_account_code: str | None = Field(default=None, max_length=1000)
    upfront_fee_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    escrow_cents: int | None = Field(default=None, ge=0, le=100_000_000)

    @field_validator("extra_documents")
    @classmethod
    def _checklist(cls, v: list[ChecklistDocument] | None) -> list[ChecklistDocument] | None:
        return _clean_checklist(v)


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
    applicant_email: str = Field(default="", max_length=254)
    applicant_phone: str = Field(default="", max_length=40)
    property_address: str = Field(default="", max_length=500)
    building_name: str = Field(default="", max_length=500)
    suite_name: str = Field(default="", max_length=500)
    parcel_id: str = Field(default="", max_length=500)
    owner_name: str = Field(default="", max_length=500)
    contractor_id: int | None = None
    contractor_name: str = Field(default="", max_length=500)
    contractor_license: str = Field(default="", max_length=500)
    project_description: str = Field(default="", max_length=20000)
    estimated_value: str = Field(default="", max_length=500)
    accepted_terms: bool = False
    save_as_draft: bool = False
    project_name: str = Field(default="", max_length=500)
    custom_data: dict[str, Any] = Field(default_factory=dict, max_length=100)
    prerequisite_permit_id: int | None = None
    related_permit_id: int | None = None

    _validate_applicant_email = field_validator("applicant_email")(validate_email_field)
    _validate_applicant_phone = field_validator("applicant_phone")(validate_phone_field)
    _validate_estimated_value = field_validator("estimated_value")(validate_estimate)

    @field_validator("custom_data")
    @classmethod
    def validate_custom_data(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


class PermitDraftPatchIn(BaseModel):
    permit_type_id: int | None = None
    permit_use_id: int | None = None
    applicant_name: str | None = Field(default=None, max_length=500)
    applicant_email: str | None = Field(default=None, max_length=254)
    applicant_phone: str | None = Field(default=None, max_length=40)
    property_address: str | None = Field(default=None, max_length=500)
    building_name: str | None = Field(default=None, max_length=500)
    suite_name: str | None = Field(default=None, max_length=500)
    parcel_id: str | None = Field(default=None, max_length=500)
    owner_name: str | None = Field(default=None, max_length=500)
    contractor_id: int | None = None
    contractor_name: str | None = Field(default=None, max_length=500)
    contractor_license: str | None = Field(default=None, max_length=500)
    project_description: str | None = Field(default=None, max_length=20000)
    estimated_value: str | None = Field(default=None, max_length=500)
    accepted_terms: bool | None = None
    project_name: str | None = Field(default=None, max_length=500)
    prerequisite_permit_id: int | None = None  # sent only when it was changed; null removes it
    custom_data: dict[str, Any] | None = Field(default=None, max_length=100)

    _validate_applicant_email = field_validator("applicant_email")(validate_email_field)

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
    fee_amount: str | None = Field(default=None, max_length=500)
    payment_status: str | None = Field(default=None, max_length=1000)
    review_notes: str | None = Field(default=None, max_length=20000)
    assigned_to: str | None = Field(default=None, max_length=500)
    expires_at: str | None = Field(default=None, max_length=64)
    assessment_final_date: str | None = Field(default=None, max_length=64)
    applicant_name: str | None = Field(default=None, max_length=500)
    applicant_email: str | None = Field(default=None, max_length=254)
    applicant_phone: str | None = Field(default=None, max_length=40)
    property_address: str | None = Field(default=None, max_length=500)
    building_name: str | None = Field(default=None, max_length=500)
    suite_name: str | None = Field(default=None, max_length=500)
    parcel_id: str | None = Field(default=None, max_length=500)
    owner_name: str | None = Field(default=None, max_length=500)
    contractor_id: int | None = None
    contractor_name: str | None = Field(default=None, max_length=500)
    contractor_license: str | None = Field(default=None, max_length=500)
    project_description: str | None = Field(default=None, max_length=20000)
    estimated_value: str | None = Field(default=None, max_length=500)
    project_name: str | None = Field(default=None, max_length=500)
    custom_data: dict[str, Any] | None = Field(default=None, max_length=100)
    planning_data: dict[str, Any] | None = Field(default=None, max_length=50)
    override_compliance: bool = False
    override_gates: bool = False
    override_unpaid_balance: bool = False
    parcel_verified: bool | None = None

    _validate_applicant_email = field_validator("applicant_email")(validate_email_field)

    @field_validator("custom_data", "planning_data")
    @classmethod
    def _validate_jsonb(cls, v: Any) -> Any:
        return validate_jsonb_payload(v)


CONTRACTOR_STATUSES = ("active", "pending", "suspended", "expired")


class ContractorIn(BaseModel):
    license_number: str = Field(..., max_length=500)
    business_name: str = Field(..., max_length=500)
    license_type: str = Field(default="General Contractor", max_length=500)
    contact_name: str = Field(default="", max_length=500)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=500)
    license_expires_at: str = Field(default="", max_length=64)
    insurance_carrier: str = Field(default="", max_length=1000)
    insurance_policy_no: str = Field(default="", max_length=1000)
    insurance_expires_at: str = Field(default="", max_length=64)
    bond_amount: str = Field(default="", max_length=500)
    bond_expires_at: str = Field(default="", max_length=64)
    status: str = Field(default="active", max_length=120)
    notes: str = Field(default="", max_length=20000)

    _validate_phone = field_validator("phone")(validate_phone_field)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        return validate_optional_email(v)


class ContractorSelfRegisterIn(BaseModel):
    license_number: str = Field(..., max_length=500)
    business_name: str = Field(..., max_length=500)
    license_type: str = Field(default="General Contractor", max_length=500)
    contact_name: str = Field(default="", max_length=500)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=500)
    license_expires_at: str = Field(default="", max_length=64)
    insurance_carrier: str = Field(default="", max_length=1000)
    insurance_policy_no: str = Field(default="", max_length=1000)
    insurance_expires_at: str = Field(default="", max_length=64)
    bond_amount: str = Field(default="", max_length=500)
    bond_expires_at: str = Field(default="", max_length=64)

    _validate_phone = field_validator("phone")(validate_phone_field)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        return validate_optional_email(v)


class ContractorSelfPatchIn(BaseModel):
    license_number: str | None = Field(default=None, max_length=500)
    business_name: str | None = Field(default=None, max_length=500)
    license_type: str | None = Field(default=None, max_length=500)
    contact_name: str | None = Field(default=None, max_length=500)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=500)
    license_expires_at: str | None = Field(default=None, max_length=64)
    insurance_carrier: str | None = Field(default=None, max_length=1000)
    insurance_policy_no: str | None = Field(default=None, max_length=1000)
    insurance_expires_at: str | None = Field(default=None, max_length=64)
    bond_amount: str | None = Field(default=None, max_length=500)
    bond_expires_at: str | None = Field(default=None, max_length=64)

    _validate_phone = field_validator("phone")(validate_phone_field)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_optional_email(v)


class ContractorPatch(BaseModel):
    license_number: str | None = Field(default=None, max_length=500)
    business_name: str | None = Field(default=None, max_length=500)
    license_type: str | None = Field(default=None, max_length=500)
    contact_name: str | None = Field(default=None, max_length=500)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=500)
    license_expires_at: str | None = Field(default=None, max_length=64)
    insurance_carrier: str | None = Field(default=None, max_length=1000)
    insurance_policy_no: str | None = Field(default=None, max_length=1000)
    insurance_expires_at: str | None = Field(default=None, max_length=64)
    bond_amount: str | None = Field(default=None, max_length=500)
    bond_expires_at: str | None = Field(default=None, max_length=64)
    status: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=20000)

    _validate_phone = field_validator("phone")(validate_phone_field)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_optional_email(v)


class ParcelIn(BaseModel):
    parcel_id: str = Field(..., max_length=500)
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


class WorkflowStepIn(BaseModel):
    step_name: str = Field(..., max_length=500)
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
    inspection_type: str = Field(..., max_length=1000)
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


_INSPECTION_CHECKLIST_TEMPLATES: dict[str, list[str]] = {
    "footing": [
        "Property lines / setbacks verified against site plan",
        "Excavation depth below frost line & undisturbed soil",
        "Formwork, rebar size/spacing, and anchor bolts verified",
    ],
    "framing": [
        "Load-bearing headers, beams, and joist spans match approved plans",
        "Fireblocking, draftstopping, and hurricane ties installed",
        "Egress window dimensions & sill heights compliant",
    ],
    "electrical": [
        "Service panel grounding, bonding, and GFCI/AFCI protection",
        "Box fill, wire gauge, and nail-plate protection verified",
        "Smoke / CO interconnected detectors installed",
    ],
    "plumbing": [
        "DWV water/air pressure test holding without leaks",
        "Proper pipe slope, venting, and cleanout access",
        "Backflow preventer & water heater T&P relief installed",
    ],
    "erosion": [
        "Silt fence / perimeter sediment controls properly trenched",
        "Construction entrance stabilized & street free of sediment",
        "Stormwater/wetland buffer stakes intact",
    ],
    "final": [
        "All prior rough/trade inspections passed",
        "Address numbers visible from street",
        "Handrails, guardrails, and safety glazing compliant",
        "Site grading & erosion stabilization complete",
    ],
}


def default_checklist_for(inspection_type: str) -> list[dict[str, str]]:
    low = inspection_type.strip().lower()
    for key, items in _INSPECTION_CHECKLIST_TEMPLATES.items():
        if key in low:
            return [{"item": txt, "status": "pending", "note": ""} for txt in items]
    return [
        {"item": "Work matches approved permit plans & conditions", "status": "pending", "note": ""},
        {"item": "Safety & Municipal Code requirements verified", "status": "pending", "note": ""},
    ]


def clean_checklist(raw: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        item = str(entry.get("item") or "").strip()
        if not item:
            continue
        st = str(entry.get("status") or "pending").strip().lower()
        if st not in ("pending", "pass", "fail", "na"):
            st = "pending"
        out.append({"item": item, "status": st, "note": str(entry.get("note") or "").strip()})
    return out


class PermitMessageIn(BaseModel):
    body: str = Field(..., max_length=20000)
    is_internal: bool = False


FEE_ENTRY_TYPES = ("fee", "payment", "refund", "waiver", "escrow_deposit", "escrow_refund")
FEE_CATEGORIES = ("base_permit", "state_surcharge", "admin", "planner", "engineer", "consultant", "other")
FEE_ITEM_STATUSES = ("unpaid", "paid", "waived")


class FeeEntryIn(BaseModel):
    entry_type: str = Field(default="fee", max_length=1000)
    category: str = Field(default="other", max_length=120)
    description: str = Field(..., max_length=20000)
    amount_dollars: float = Field(..., ge=-100_000_000.0, le=100_000_000.0, allow_inf_nan=False)
    status: str = Field(default="", max_length=120)
    invoice_ref: str = Field(default="", max_length=1000)
    payment_method: str = Field(default="", max_length=1000)
    reference_number: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=20000)


class FeeEntryPatch(BaseModel):
    description: str | None = Field(default=None, max_length=20000)
    amount_dollars: float | None = Field(default=None, ge=-100_000_000.0, le=100_000_000.0, allow_inf_nan=False)
    category: str | None = Field(default=None, max_length=120)
    status: str | None = Field(default=None, max_length=120)
    invoice_ref: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=20000)


COMPLIANCE_PROGRAM_STATUSES = ("active", "non_compliant", "suspended", "inactive")
COMPLIANCE_RESULTS = ("pending", "passed", "failed", "conditional")


class AsBuiltReviewIn(BaseModel):
    action: Literal["approve", "request_revisions"]
    notes: str = Field(default="", max_length=20000)


class ComplianceProgramIn(BaseModel):
    program_type: str = Field(default="Rental Housing", max_length=1000)
    property_address: str = Field(..., max_length=500)
    parcel_id: str = Field(default="", max_length=500)
    unit_count: int = Field(default=1, ge=1, le=100_000)
    owner_name: str = Field(default="", max_length=500)
    local_agent_name: str = Field(default="", max_length=500)
    local_agent_phone: str = Field(default="", max_length=40)
    local_agent_email: str = Field(default="", max_length=254)
    cycle_months: int = Field(default=12, ge=1, le=600)
    last_inspected_date: str = Field(default="", max_length=64)
    next_inspection_date: str = Field(default="", max_length=64)
    last_result: str = Field(default="pending", max_length=1000)
    inspector: str = Field(default="", max_length=1000)
    certificate_number: str = Field(default="", max_length=500)
    status: str = Field(default="active", max_length=120)
    notes: str = Field(default="", max_length=20000)

    _validate_agent_email = field_validator("local_agent_email")(validate_email_field)
    _validate_agent_phone = field_validator("local_agent_phone")(validate_phone_field)


class ComplianceProgramPatch(BaseModel):
    program_type: str | None = Field(default=None, max_length=1000)
    property_address: str | None = Field(default=None, max_length=500)
    parcel_id: str | None = Field(default=None, max_length=500)
    unit_count: int | None = Field(default=None, ge=1, le=100_000)
    owner_name: str | None = Field(default=None, max_length=500)
    local_agent_name: str | None = Field(default=None, max_length=500)
    local_agent_phone: str | None = Field(default=None, max_length=40)
    local_agent_email: str | None = Field(default=None, max_length=254)
    cycle_months: int | None = Field(default=None, ge=1, le=600)
    last_inspected_date: str | None = Field(default=None, max_length=64)
    next_inspection_date: str | None = Field(default=None, max_length=64)
    last_result: str | None = Field(default=None, max_length=1000)
    inspector: str | None = Field(default=None, max_length=1000)
    certificate_number: str | None = Field(default=None, max_length=500)
    status: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=20000)

    _validate_agent_email = field_validator("local_agent_email")(validate_email_field)
    _validate_agent_phone = field_validator("local_agent_phone")(validate_phone_field)


class ComplianceRecordInspectionIn(BaseModel):
    result: str = Field(default="passed", max_length=1000)
    inspected_date: str = Field(default="", max_length=64)
    inspector: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=20000)

