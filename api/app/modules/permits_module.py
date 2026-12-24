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

"""City Permitting module definition."""
from .. import permits
from ..permits import schema
from ..permits.licensing_records import LICENSING_RECORDS
from ..permits.online_payments import PERMIT_PAYMENTS
from ..permits.reconciliation import PERMIT_FEE_LINES
from ..permits.sold_permits import PERMIT_SALES
from ..module_parts import StoredFiles
from ..registry import CivicModule
from . import permits_parts as parts, permits_reviews, permits_tools

PERMITS_BACKUP_TABLES: list[tuple[str, list[str], set[str], bool]] = [
    (
        "permit_portal_settings",
        [
            "id", "general_instructions", "required_documents_note",
            "fee_schedule_url", "fee_schedule_label",
            "payment_instructions", "payment_url", "ledger_config", "valuation_brackets", "updated_at",
        ],
        {"ledger_config", "valuation_brackets"},
        False,
    ),
    (
        "permit_types",
        [
            "id", "name", "description", "kind", "expiration_rule", "required_fields",
            "custom_fields", "workflow_template", "sort_order", "is_active",
            "pricing_mode", "base_fee_cents", "state_surcharge_cents", "auto_issue_on_payment",
            "requires_as_built", "as_built_requirements_text", "as_built_approver_role",
        ],
        {"required_fields", "custom_fields", "workflow_template"},
        True,
    ),
    (
        "permit_uses",
        [
            "id", "permit_type_id", "name", "description", "fee_amount",
            "requires_plans", "requires_coi", "requires_survey", "sort_order", "is_active", "gl_account_code",
            "upfront_fee_cents", "escrow_cents",
        ],
        set(),
        True,
    ),
    (
        "permits",
        [
            "id", "permit_number", "applicant_user_id", "applicant_username",
            "permit_type_id", "permit_use_id", "permit_type_name", "permit_use_name",
            "applicant_name", "applicant_email", "applicant_phone",
            "property_address", "building_name", "suite_name", "parcel_id", "owner_name",
            "contractor_id", "contractor_name", "contractor_license",
            "project_description", "estimated_value", "accepted_terms",
            "status", "fee_amount", "payment_status", "review_notes", "reviewed_by",
            "assigned_to", "permit_kind", "expires_at", "renewed_from_id",
            "project_name", "custom_data", "planning_data",
            "as_built_status", "as_built_approved_by", "as_built_approved_at",
            "parcel_verified_by", "applicant_email_set_by",
            "assessment_final_date", "escrow_required_cents",
            "created_at", "updated_at", "issued_at", "closed_at",
        ],
        {"custom_data", "planning_data"},
        True,
    ),
    (
        "permit_parcels",
        [
            "id", "parcel_id", "address", "building_name", "suite_name",
            "owner_name", "lot", "block", "section", "notes",
            "latitude", "longitude", "zoning_district", "created_at",
        ],
        set(),
        True,
    ),
    (
        "property_surveys",
        [
            "id", "property_id", "permit_id", "survey_type", "survey_date",
            "surveyor_name", "filename", "content_type", "size_bytes",
            "object_key", "notes", "uploaded_by", "created_at",
        ],
        set(),
        True,
    ),
    (
        "permit_workflow_steps",
        [
            "id", "permit_id", "step_name", "department", "assigned_to",
            "status", "notes", "completed_at", "created_at",
        ],
        set(),
        True,
    ),
    (
        "permit_inspections",
        [
            "id", "permit_id", "inspection_type", "scheduled_date", "requested_window",
            "inspector", "result", "notes", "checklist", "signature_data", "signed_by",
            "completed_at", "created_at",
        ],
        {"checklist"},
        True,
    ),
    (
        "permit_messages",
        ["id", "permit_id", "sender_username", "sender_role", "is_internal", "body", "created_at"],
        set(),
        True,
    ),
    (
        "permit_documents",
        [
            "id", "permit_id", "doc_category", "title", "filename",
            "content_type", "size_bytes", "sha256", "object_key",
            "uploaded_by", "inspection_id", "revision_round", "is_superseded", "created_at",
        ],
        set(),
        True,
    ),
    (
        "permit_watchers",
        ["permit_id", "user_id", "added_by", "created_at"],
        set(),
        False,
    ),
    (
        "permit_activity_log",
        ["id", "permit_id", "action", "actor_username", "note", "created_at"],
        set(),
        True,
    ),
    (
        "permit_links",
        ["id", "source_permit_id", "target_permit_id", "link_type", "notes", "created_at"],
        set(),
        True,
    ),
    (
        "permit_fee_entries",
        [
            "id", "permit_id", "entry_type", "description", "amount_cents",
            "payment_method", "reference_number", "recorded_by", "notes",
            "category", "status", "invoice_ref", "paid_at", "created_at",
        ],
        set(),
        True,
    ),
    (
        "permit_ai_reviews",
        ["id", "permit_id", "check_type", "model", "report", "created_by", "created_at"],
        set(),
        True,
    ),
    (
        "contractor_licenses",
        [
            "id", "license_number", "business_name", "license_type", "contact_name",
            "email", "phone", "address", "license_expires_at",
            "insurance_carrier", "insurance_policy_no", "insurance_expires_at",
            "bond_amount", "bond_expires_at", "status", "notes",
            "coi_filename", "coi_content_type", "coi_size_bytes", "coi_object_key",
            "user_id", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "contractor_documents",
        [
            "id", "contractor_id", "doc_category", "title", "filename",
            "content_type", "size_bytes", "object_key", "uploaded_by",
            "revision_round", "is_superseded", "created_at",
        ],
        set(),
        True,
    ),
    (
        "recurring_compliance_programs",
        [
            "id", "program_type", "property_address", "parcel_id", "unit_count",
            "owner_name", "local_agent_name", "local_agent_phone", "local_agent_email",
            "cycle_months", "last_inspected_date", "next_inspection_date",
            "last_result", "inspector", "certificate_number", "status", "notes",
            "created_at", "updated_at",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="permits",
    position=20,
    public_cards=("permits",),
    public_paths={"permits": "/permits"},
    name="City Permitting",
    description="Online permit catalog, applications, document uploads, field inspections, and staff review.",
    routers=[permits.router, permits_reviews.router],
    tables=schema.TABLES,
    add_defaults=schema.add_defaults,
    add_demo_data=schema.add_demo_data,
    payables=[PERMIT_PAYMENTS],
    fee_lines=PERMIT_FEE_LINES,
    payment_page=parts.payment_page,
    email_verified=parts.email_verified,
    offers=(PERMIT_SALES, LICENSING_RECORDS),
    permissions=[
        {"key": "permits.manage", "label": "Review Permits & Manage Permit Catalog"},
        {"key": "permits.submit", "label": "Apply for Permits & Track My Permits"},
    ],
    features=[
        {"key": "inspections", "label": "Permit Inspections", "description": "Schedule and record building/site inspections on permits and generate Certificates of Occupancy.", "default": True},
        {"key": "field_inspector", "label": "Field Inspector Mode", "description": "Mobile-friendly daily inspection queue and checklist interface for field inspectors.", "default": True},
        {"key": "property_360", "label": "Property & Parcel Profile", "description": "Unified parcel lookup linking permits, complaints, and inspections.", "default": True, "routes": [r"^/api/permits/parcels/profile$"]},
        {"key": "reports", "label": "Reports & Revenue Analytics", "description": "Permit volume, fee revenue, and turnaround reporting.", "default": True, "routes": [r"^/api/permits/reports(/|$)"]},
    ],
    nav_groups=[
        {
            "id": "permits-staff",
            "label": "Permitting Management",
            "section_title": "Staff",
            "permission": "permits.manage",
            "items": [
                {"section": "permits-review", "label": "Permit Review Queue", "permission": "permits.manage"},
                {"section": "field-inspector", "label": "Field Inspector Mode", "permission": "permits.manage", "feature": "field_inspector"},
                {"section": "properties", "label": "Property & Parcel Profile", "permission": "permits.manage", "feature": "property_360"},
                {"section": "permits-reports", "label": "Reports & Revenue", "permission": "permits.manage", "feature": "reports"},
                {"section": "preferences-permits", "label": "Permit Preferences", "permission": "permits.manage"},
            ],
        },
        {
            "id": "permits-applicant",
            "label": "Permits",
            "section_title": "Applicant",
            "permission": "permits.submit",
            "items": [
                {"section": "permits-apply", "label": "Apply for a Permit", "permission": "permits.submit"},
                {"section": "my-permits", "label": "My Permits", "permission": "permits.submit"},
            ],
        },
    ],
    backup_tables=PERMITS_BACKUP_TABLES,
    search=parts.search,
    public_figures=parts.public_figures,
    performance=parts.PERFORMANCE,
    deadlines=[parts.DEADLINE],
    account_lists={"permits": parts.account_permits, "inspections": parts.account_inspections},
    account_counts=parts.account_counts,
    webhook_events={"permit.created": "Permit Application Submitted", "permit.status_changed": "Permit Status Updated / Issued"},
    action_items=parts.action_items,
    action_item_keys=(
        "permit-pay-", "permit-info-", "permit-status-", "permit-res-msg-", "permit-step-", "permit-submitted-",
        "permit-as-built-", "permit-msg-",
    ),
    alert_groups=("permits",),
    presets={
        "standard": {"inspections": True, "field_inspector": True, "property_360": True, "reports": False},
    },
    stored_files=[
        StoredFiles("permit_documents", "object_key", "Permit {label}", "'#' || permit_id::text || ' ' || COALESCE(NULLIF(filename, ''), id::text)"),
        StoredFiles("property_surveys", "object_key", "Property survey: {label}", "COALESCE(NULLIF(filename, ''), id::text)"),
        StoredFiles("contractor_licenses", "coi_object_key", "Contractor #{label} active COI"),
        StoredFiles("contractor_documents", "object_key", "Contractor {label}", "'#' || contractor_id::text || ' ' || COALESCE(NULLIF(filename, ''), id::text)"),
    ],
    storage_folders={"permits": "Permits & Contractors", "surveys": "Permits & Contractors", "contractors": "Permits & Contractors"},
    content_tables={"permit_types": "permit_types"},
    daily_jobs={
        "compliance_digest": permits.run_daily_compliance_digest,
        "recurring_renewals": lambda: permits.run_recurring_renewals(days_ahead=60, send_emails=True),
    },
    daily_job_labels={"compliance_digest": "compliance_digest", "recurring_renewals": "recurring_renewals"},
    assistant_tools=permits_tools.TOOLS,
)
