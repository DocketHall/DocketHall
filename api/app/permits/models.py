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
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel


class PortalSettingsIn(BaseModel):
    general_instructions: str = ""
    required_documents_note: str = ""
    fee_schedule_url: str = ""
    fee_schedule_label: str = ""
    payment_instructions: str = ""
    payment_url: str = ""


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

def _clean_workflow_template(steps: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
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


_VALID_CUSTOM_FIELD_TYPES = {"text", "textarea", "number", "date", "yes_no_explain", "impervious_table"}


def _clean_custom_fields(fields: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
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
            if isinstance(raw_rows, list):
                rows = [str(r).strip() for r in raw_rows if str(r).strip()]
            else:
                rows = []
            item["rows"] = rows or [
                "Home Footprint",
                "Garage",
                "Deck / Porch / Patio",
                "Driveway / Parking",
                "Total Impervious Surface (sq ft)",
            ]
        out.append(item)
    return out


def _clean_custom_data(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if str(k).strip()}


def _validate_custom_data(custom_fields: list[dict[str, Any]], custom_data: dict[str, Any], type_name: str) -> None:
    for f in custom_fields:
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
                raise HTTPException(
                    status_code=400,
                    detail=f"'{label}' requires a Yes/No selection and explanation for {type_name}",
                )
        elif ftype == "impervious_table":
            has_any = False
            if isinstance(val, dict):
                for row_vals in val.values():
                    if isinstance(row_vals, dict) and any(str(row_vals.get(col) or "").strip() for col in ("existing", "proposed", "change")):
                        has_any = True
                        break
            if not has_any:
                raise HTTPException(
                    status_code=400,
                    detail=f"'{label}' requires at least one entry for {type_name}",
                )
        else:
            if not str(val or "").strip():
                raise HTTPException(
                    status_code=400,
                    detail=f"'{label}' is required for {type_name}",
                )


def _clean_required_fields(fields: list[str] | None) -> list[str] | None:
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
    name: str
    description: str = ""
    sort_order: int = 0
    is_active: bool = True
    kind: Literal["construction", "annual_license"] = "construction"
    expiration_rule: Literal["none", "calendar_year", "one_year"] = "none"
    required_fields: list[str] = ["property_address"]
    custom_fields: list[dict[str, Any]] = []
    workflow_template: list[dict[str, Any]] = []
    pricing_mode: Literal["fixed_instant", "base_plus_review", "quote_required"] = "quote_required"
    base_fee_cents: int | None = None
    state_surcharge_cents: int = 0
    auto_issue_on_payment: bool = False
    requires_as_built: bool = False
    as_built_requirements_text: str = ""
    as_built_approver_role: Literal["building_inspector", "city_engineer", "zoning_admin", "clerk"] = "city_engineer"


class PermitTypePatch(BaseModel):
    name: str | None = None
    description: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None
    kind: Literal["construction", "annual_license"] | None = None
    expiration_rule: Literal["none", "calendar_year", "one_year"] | None = None
    required_fields: list[str] | None = None
    custom_fields: list[dict[str, Any]] | None = None
    workflow_template: list[dict[str, Any]] | None = None
    pricing_mode: Literal["fixed_instant", "base_plus_review", "quote_required"] | None = None
    base_fee_cents: int | None = None
    state_surcharge_cents: int | None = None
    auto_issue_on_payment: bool | None = None
    requires_as_built: bool | None = None
    as_built_requirements_text: str | None = None
    as_built_approver_role: Literal["building_inspector", "city_engineer", "zoning_admin", "clerk"] | None = None


class PermitUseIn(BaseModel):
    permit_type_id: int
    name: str
    description: str = ""
    fee_amount: str = ""
    requires_plans: bool = False
    requires_coi: bool = False
    requires_survey: bool = False
    sort_order: int = 0
    is_active: bool = True
    gl_account_code: str = ""


class PermitUsePatch(BaseModel):
    permit_type_id: int | None = None
    name: str | None = None
    description: str | None = None
    fee_amount: str | None = None
    requires_plans: bool | None = None
    requires_coi: bool | None = None
    requires_survey: bool | None = None
    sort_order: int | None = None
    is_active: bool | None = None
    gl_account_code: str | None = None


class PermitCreateIn(BaseModel):
    permit_type_id: int
    permit_use_id: int
    applicant_name: str = ""
    applicant_email: str = ""
    applicant_phone: str = ""
    property_address: str = ""
    building_name: str = ""
    suite_name: str = ""
    parcel_id: str = ""
    owner_name: str = ""
    contractor_id: int | None = None
    contractor_name: str = ""
    contractor_license: str = ""
    project_description: str = ""
    estimated_value: str = ""
    accepted_terms: bool = False
    save_as_draft: bool = False
    project_name: str = ""
    custom_data: dict[str, Any] = {}
    prerequisite_permit_id: int | None = None
    related_permit_id: int | None = None


class PermitDraftPatchIn(BaseModel):
    permit_type_id: int | None = None
    permit_use_id: int | None = None
    applicant_name: str | None = None
    applicant_email: str | None = None
    applicant_phone: str | None = None
    property_address: str | None = None
    building_name: str | None = None
    suite_name: str | None = None
    parcel_id: str | None = None
    owner_name: str | None = None
    contractor_id: int | None = None
    contractor_name: str | None = None
    contractor_license: str | None = None
    project_description: str | None = None
    estimated_value: str | None = None
    accepted_terms: bool | None = None
    project_name: str | None = None
    custom_data: dict[str, Any] | None = None


class PermitLinkIn(BaseModel):
    related_permit_id: int
    relationship: Literal["enabled_by", "enables", "related"] = "enabled_by"
    notes: str = ""


class PermitPatchIn(BaseModel):
    status: str | None = None
    fee_amount: str | None = None
    payment_status: str | None = None
    review_notes: str | None = None
    assigned_to: str | None = None
    expires_at: str | None = None
    applicant_name: str | None = None
    applicant_email: str | None = None
    applicant_phone: str | None = None
    property_address: str | None = None
    building_name: str | None = None
    suite_name: str | None = None
    parcel_id: str | None = None
    owner_name: str | None = None
    contractor_id: int | None = None
    contractor_name: str | None = None
    contractor_license: str | None = None
    project_description: str | None = None
    estimated_value: str | None = None
    project_name: str | None = None
    custom_data: dict[str, Any] | None = None
    planning_data: dict[str, Any] | None = None
    override_compliance: bool = False
    override_gates: bool = False
    override_unpaid_balance: bool = False


CONTRACTOR_STATUSES = ("active", "pending", "suspended", "expired")


class ContractorIn(BaseModel):
    license_number: str
    business_name: str
    license_type: str = "General Contractor"
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    address: str = ""
    license_expires_at: str = ""
    insurance_carrier: str = ""
    insurance_policy_no: str = ""
    insurance_expires_at: str = ""
    bond_amount: str = ""
    bond_expires_at: str = ""
    status: str = "active"
    notes: str = ""


class ContractorSelfRegisterIn(BaseModel):
    license_number: str
    business_name: str
    license_type: str = "General Contractor"
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    address: str = ""
    license_expires_at: str = ""
    insurance_carrier: str = ""
    insurance_policy_no: str = ""
    insurance_expires_at: str = ""
    bond_amount: str = ""
    bond_expires_at: str = ""


class ContractorSelfPatchIn(BaseModel):
    license_number: str | None = None
    business_name: str | None = None
    license_type: str | None = None
    contact_name: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    license_expires_at: str | None = None
    insurance_carrier: str | None = None
    insurance_policy_no: str | None = None
    insurance_expires_at: str | None = None
    bond_amount: str | None = None
    bond_expires_at: str | None = None


class ContractorPatch(BaseModel):
    license_number: str | None = None
    business_name: str | None = None
    license_type: str | None = None
    contact_name: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    license_expires_at: str | None = None
    insurance_carrier: str | None = None
    insurance_policy_no: str | None = None
    insurance_expires_at: str | None = None
    bond_amount: str | None = None
    bond_expires_at: str | None = None
    status: str | None = None
    notes: str | None = None


class ParcelIn(BaseModel):
    parcel_id: str
    address: str = ""
    building_name: str = ""
    suite_name: str = ""
    owner_name: str = ""
    lot: str = ""
    block: str = ""
    section: str = ""
    notes: str = ""
    zoning_district: str = ""
    latitude: float | None = None
    longitude: float | None = None


class WorkflowStepIn(BaseModel):
    step_name: str
    department: str = ""
    assigned_to: str = ""
    status: str = "pending"
    notes: str = ""


class WorkflowStepPatch(BaseModel):
    status: str | None = None
    assigned_to: str | None = None
    notes: str | None = None


class InspectionIn(BaseModel):
    inspection_type: str
    scheduled_date: str = ""
    requested_window: str = ""
    inspector: str = ""
    result: str = "scheduled"
    notes: str = ""
    checklist: list[dict[str, Any]] | None = None


class InspectionPatch(BaseModel):
    scheduled_date: str | None = None
    requested_window: str | None = None
    inspector: str | None = None
    result: str | None = None
    notes: str | None = None
    checklist: list[dict[str, Any]] | None = None
    signature_data: str | None = None
    signed_by: str | None = None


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


def _default_checklist_for(inspection_type: str) -> list[dict[str, str]]:
    low = inspection_type.strip().lower()
    for key, items in _INSPECTION_CHECKLIST_TEMPLATES.items():
        if key in low:
            return [{"item": txt, "status": "pending", "note": ""} for txt in items]
    return [
        {"item": "Work matches approved permit plans & conditions", "status": "pending", "note": ""},
        {"item": "Safety & Municipal Code requirements verified", "status": "pending", "note": ""},
    ]


def _clean_checklist(raw: list[dict[str, Any]] | None) -> list[dict[str, str]]:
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
    body: str
    is_internal: bool = False


FEE_ENTRY_TYPES = ("fee", "payment", "waiver", "escrow_deposit", "escrow_refund")
FEE_CATEGORIES = ("base_permit", "state_surcharge", "admin", "planner", "engineer", "consultant", "other")
FEE_ITEM_STATUSES = ("unpaid", "paid", "waived")


class FeeEntryIn(BaseModel):
    entry_type: str = "fee"
    category: str = "other"
    description: str
    amount_dollars: float
    status: str = "unpaid"
    invoice_ref: str = ""
    payment_method: str = ""
    reference_number: str = ""
    notes: str = ""


class FeeEntryPatch(BaseModel):
    description: str | None = None
    amount_dollars: float | None = None
    category: str | None = None
    status: str | None = None
    invoice_ref: str | None = None
    notes: str | None = None


COMPLIANCE_PROGRAM_STATUSES = ("active", "non_compliant", "suspended", "inactive")
COMPLIANCE_RESULTS = ("pending", "passed", "failed", "conditional")


class AsBuiltReviewIn(BaseModel):
    action: Literal["approve", "request_revisions"]
    notes: str = ""


class ComplianceProgramIn(BaseModel):
    program_type: str = "Rental Housing"
    property_address: str
    parcel_id: str = ""
    unit_count: int = 1
    owner_name: str = ""
    local_agent_name: str = ""
    local_agent_phone: str = ""
    local_agent_email: str = ""
    cycle_months: int = 12
    last_inspected_date: str = ""
    next_inspection_date: str = ""
    last_result: str = "pending"
    inspector: str = ""
    certificate_number: str = ""
    status: str = "active"
    notes: str = ""


class ComplianceProgramPatch(BaseModel):
    program_type: str | None = None
    property_address: str | None = None
    parcel_id: str | None = None
    unit_count: int | None = None
    owner_name: str | None = None
    local_agent_name: str | None = None
    local_agent_phone: str | None = None
    local_agent_email: str | None = None
    cycle_months: int | None = None
    last_inspected_date: str | None = None
    next_inspection_date: str | None = None
    last_result: str | None = None
    inspector: str | None = None
    certificate_number: str | None = None
    status: str | None = None
    notes: str | None = None


class ComplianceRecordInspectionIn(BaseModel):
    result: str = "passed"
    inspected_date: str = ""
    inspector: str = ""
    notes: str = ""

