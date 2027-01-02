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
from ...registry.module_parts import (
    Account, AccountList, Alerts, BackupTable, BellItems, Billing, Files, Jobs, PublicCard, PublicSite, StoredFiles,
    StoredPdfKind, StoredPdfTable,
)
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from . import all_routes, fee_lines, licensing_tools, migrations, pages, schema, tools
from .review import ai_review_routes
from .parcels.address_records import ADDRESS_RECORDS
from .reports.operational import run_daily_compliance_digest
from .fees.online_payments import PERMIT_PAYMENTS
from .fees.reconciliation import PERMIT_FEE_LINES
from .renewals.renewing import run_recurring_renewals
from .status.sold_permits import PERMIT_SALES
from .renewals.bills import lock_renewals_charged_on
from .status.changes import go_on_when_bill_is_paid
from ...registry.offers import PaidBills
from ...registry.payable import BillKind

BACKUP_TABLES: list[BackupTable] = [
    (
        "permit_portal_settings",
        [
            "id", "general_instructions", "required_documents_note",
            "fee_schedule_url", "fee_schedule_label",
            "payment_instructions", "payment_url", "ledger_config", "valuation_brackets", "outside_agencies", "updated_at",
        ],
        {"ledger_config", "valuation_brackets", "outside_agencies"},
        False,
    ),
    (
        "permit_types",
        [
            "id", "name", "description", "kind", "expiration_rule", "required_fields",
            "custom_fields", "workflow_template", "sort_order", "is_active",
            "pricing_mode", "base_fee_cents", "state_surcharge_cents", "auto_issue_on_payment",
            "requires_as_built", "as_built_criteria", "as_built_requirements_text", "as_built_approver_role",
            "contractor_registration",
            "decision_days", "decision_days_extended",
        ],
        {"required_fields", "custom_fields", "workflow_template", "as_built_criteria"},
        True,
    ),
    (
        "permit_uses",
        [
            "id", "permit_type_id", "name", "description", "fee_amount_cents", "fee_is_yearly", "fee_note", "fee_formula",
            "requires_plans", "requires_coi", "requires_survey", "gives_occupancy", "extra_documents", "custom_fields", "sort_order", "is_active", "gl_account_code",
            "upfront_fee_cents", "escrow_cents",
        ],
        {"extra_documents", "custom_fields"},
        True,
    ),
    (
        "permits",
        [
            "id", "permit_number", "applicant_user_id", "applicant_username",
            "permit_type_id", "permit_use_id", "permit_type_name", "permit_use_name",
            "applicant_name", "applicant_email", "applicant_phone",
            "property_address", "building_name", "suite_name", "parcel_id", "property_id", "owner_name",
            "contractor_id", "contractor_name", "contractor_license", "performed_by",
            "project_description", "estimated_value_cents", "accepted_terms",
            "status", "fee_amount_cents", "payment_status", "review_notes", "reviewed_by",
            "assigned_to", "permit_kind", "expires_at", "renewed_from_id",
            "project_name", "custom_data", "planning_data",
            "as_built_status", "as_built_criteria_met", "as_built_approved_by", "as_built_approved_at",
            "parcel_verified_by", "applicant_email_set_by",
            "assessment_final_date", "escrow_required_cents",
            "created_at", "updated_at", "issued_at", "closed_at",
            "certificate_override_reason", "certificate_override_by", "certificate_override_at", "verify_code",
            "revocation_reason", "revoked_from_status",
        ],
        {"custom_data", "planning_data", "as_built_criteria_met"},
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
        "permit_agency_approvals",
        ["id", "permit_id", "agency", "is_required", "received_on", "approval_number", "expires_on", "created_at"],
        set(),
        True,
    ),
    (
        "permit_conditions",
        ["id", "permit_id", "kind", "description", "hold_step", "met_on", "document_number", "created_at"],
        set(),
        True,
    ),
    (
        "permit_inspections",
        [
            "id", "permit_id", "inspection_type", "scheduled_date", "requested_window",
            "inspector", "result", "notes", "checklist", "signature_data", "signed_by",
            "completed_at", "created_at", "awaiting_confirmation",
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
            "uploaded_by", "checklist_item", "inspection_id", "revision_round", "is_superseded", "created_at",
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
            "category", "status", "invoice_ref", "invoice_date", "paid_at", "created_at", "paid_fee_id",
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
            "bond_amount_cents", "bond_expires_at", "status", "license_checked", "notes",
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
            "revision_round", "is_superseded", "checklist_item", "created_at",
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
            "created_at", "updated_at", "verify_code",
            "certificate_override_reason", "certificate_override_by", "certificate_override_at",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="permits",
    name="City Permitting",
    description="Online permit catalog, applications, document uploads, field inspections, staff review, contractor licenses, rental and fire inspections, and renewals.",
    position=20,
    presets={
        "standard": {
            "inspections": True, "field_inspector": True, "property_360": True, "reports": False,
            "contractors": False, "compliance_programs": False, "renewals": False,
        },
    },
    routers=[all_routes.router, ai_review_routes.router],
    tables=schema.TABLES,
    add_defaults=schema.add_defaults,
    add_demo_data=schema.add_demo_data,
    migrations=migrations.MIGRATIONS,
    folded=(Folded(("0001", "0002", "0003", "0004", "0005", "0006", "0007"), None),),
    backup_tables=BACKUP_TABLES,
    permissions=[
        {"key": "permits.manage", "label": "Review Permits & Manage Permit Catalog"},
        {"key": "permits.submit", "label": "Apply for Permits & Track My Permits"},
        {"key": "licensing.manage", "label": "Manage Contractors, Compliance Programs & Renewals"},
    ],
    features=[
        {"key": "inspections", "label": "Permit Inspections", "description": "Schedule and record building/site inspections on permits and generate Certificates of Occupancy.", "default": True},
        {"key": "field_inspector", "label": "Field Inspector Mode", "description": "Mobile-friendly daily inspection queue and checklist interface for field inspectors.", "default": True},
        {"key": "property_360", "label": "Property & Parcel Profile", "description": "Unified parcel lookup linking permits, complaints, and inspections.", "default": True, "routes": [r"^/api/permits/parcels/profile$"]},
        {"key": "reports", "label": "Reports & Revenue Analytics", "description": "Permit volume, fee revenue, and turnaround reporting.", "default": True, "routes": [r"^/api/permits/reports(/|$)"]},
        {"key": "contractors", "label": "Contractor Licensing & Registry", "description": "Track contractor licenses, insurance, and bond expirations.", "default": True, "routes": [r"^/api/permits/contractors(/|$)"]},
        {"key": "compliance_programs", "label": "Rental & Fire Compliance Programs", "description": "Recurring inspection cycles for rental properties and businesses.", "default": True, "routes": [r"^/api/permits/compliance-programs(/|$)"]},
        {"key": "renewals", "label": "Recurring Renewals & License Fees", "description": "The pages for renewal bills, and for license and other fees. Annual permits are still billed for renewal when this is off.", "default": True},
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
        {
            "id": "licensing-staff",
            "label": "Licensing & Compliance",
            "section_title": "Staff",
            "permission": "licensing.manage",
            "items": [
                {"section": "contractors", "label": "Contractors & Licenses", "permission": "licensing.manage", "feature": "contractors"},
                {"section": "compliance-programs", "label": "Rental & Fire Compliance", "permission": "licensing.manage", "feature": "compliance_programs"},
                {"section": "renewals", "label": "Recurring Renewals", "permission": "licensing.manage", "feature": "renewals"},
                {"section": "license-fees", "label": "License & Other Fees", "permission": "licensing.manage", "feature": "renewals", "icon": "pay"},
            ],
        },
        {
            "id": "licensing-resident",
            "label": "Licensing & Contractors",
            "section_title": "Applicant",
            "permission": "permits.submit",
            "items": [
                {"section": "my-account/contractor", "label": "Contractor Registration", "permission": "permits.submit", "feature": "contractors", "icon": "contractors"},
            ],
        },
    ],
    rate_limits=[
        ("GET", "/api/permits/public/catalog", 60, 60),
        ("GET", "/api/permits/public/lookup", 60, 60),
        ("GET", "/api/permits/public/verify", 60, 60),
        ("POST", "/api/permits$", 10, 60),
        ("POST", "/api/permits/contractors/mine$", 10, 300),
        ("PATCH", "/api/permits/contractors/mine$", 10, 300),
        ("POST", "/api/permits/contractors/mine/coi$", 5, 600),
        ("POST", "/api/permits/*/submit$", 10, 60),
        ("POST", "/api/permits/*/documents$", 20, 60),
        ("POST", "/api/permits/contractors/*/documents$", 20, 60),
        ("POST", "/api/permits/*/inspections$", 15, 60),
        ("POST", "/api/permits/*/messages$", 20, 60),
        ("POST", "/api/permits/*/renew$", 10, 60),
        ("POST", "/api/permits/*/links$", 20, 60),
    ],
    public=PublicSite(
        cards=(PublicCard("permits", "/permits"),),
        search=pages.search,
        figures=pages.public_figures,
        fees=fee_lines.fees,
        performance=pages.PERFORMANCE,
    ),
    account=Account(
        lists=(
            AccountList("permits", pages.account_permits, pages.permit_totals),
            AccountList("inspections", pages.account_inspections, pages.inspection_totals),
        ),
        email_verified=pages.email_verified,
    ),
    alerts=Alerts(
        groups=("permits",),
        webhooks={"permit.created": "Permit Application Submitted", "permit.status_changed": "Permit Status Updated / Issued"},
        bell=BellItems(pages.action_items),
        deadlines=(pages.DEADLINE, pages.DECISION_DEADLINE),
    ),
    billing=Billing(
        payables=(PERMIT_PAYMENTS,), fee_lines=PERMIT_FEE_LINES, payment_page=pages.payment_page,
        bill_kinds=(
            BillKind(
                "license", module="permits", label="License", number_prefix="LIC",
                permission="licensing.manage", ledger_route="license-fees", account_in_reference=True,
            ),
        ),
    ),
    files=Files(
        stored=(
            StoredFiles("permit_documents", "object_key", "Permit {label}", "'#' || permit_id::text || ' ' || COALESCE(NULLIF(filename, ''), id::text)"),
            StoredFiles("property_surveys", "object_key", "Property survey: {label}", "COALESCE(NULLIF(filename, ''), id::text)"),
            StoredFiles("contractor_licenses", "coi_object_key", "Contractor #{label} active COI"),
            StoredFiles("contractor_documents", "object_key", "Contractor {label}", "'#' || contractor_id::text || ' ' || COALESCE(NULLIF(filename, ''), id::text)"),
        ),
        folders={"permits": "Permits & Contractors", "surveys": "Permits & Contractors", "contractors": "Permits & Contractors"},
        pdfs=(
            StoredPdfKind(
                "permit_document", "permits", "permits.manage", "Permits", position=50,
                stored_in=StoredPdfTable(
                    "permit_documents", "object_key",
                    title_sql="'Permit ' || (SELECT permit_number FROM permits p WHERE p.id = permit_id) || ': ' || COALESCE(NULLIF(title, ''), filename)",
                    filename_sql="filename",
                    listed_sql="LOWER(filename) ~ '[.](pdf|docx?|xlsx?|pptx?)$'",
                ),
                public_url=lambda _conn, _file_id: "/app#permits-review",
                is_public=lambda _conn, _file_id: False,
                resident_facing=False,
                has_typed_title=False,
                check_only=True,
            ),
            StoredPdfKind(
                "property_survey", "permits", "permits.manage", "Permits", position=50,
                stored_in=StoredPdfTable(
                    "property_surveys", "object_key",
                    title_sql="'Property survey: ' || filename",
                    filename_sql="filename",
                    listed_sql="LOWER(filename) ~ '[.](pdf|docx?|xlsx?|pptx?)$' AND NOT EXISTS (SELECT 1 FROM permit_documents d WHERE d.object_key = property_surveys.object_key)",
                ),
                public_url=lambda _conn, file_id: f"/api/permits/surveys/{file_id}/download",
                is_public=lambda _conn, _file_id: False,
                resident_facing=False,
                has_typed_title=False,
                check_only=True,
            ),
            StoredPdfKind(
                "contractor_document", "permits", "permits.manage", "Permits", position=50,
                stored_in=StoredPdfTable(
                    "contractor_documents", "object_key",
                    title_sql="(SELECT business_name FROM contractor_licenses c WHERE c.id = contractor_id) || ': ' || doc_category",
                    filename_sql="filename",
                    listed_sql="LOWER(filename) ~ '[.](pdf|docx?|xlsx?|pptx?)$'",
                ),
                public_url=lambda _conn, _file_id: "/app#contractors",
                is_public=lambda _conn, _file_id: False,
                resident_facing=False,
                has_typed_title=False,
                check_only=True,
            ),
        ),
    ),
    jobs=Jobs(
        daily={
            "compliance_digest": run_daily_compliance_digest,
            "recurring_renewals": lambda: run_recurring_renewals(days_ahead=60, send_emails=True),
        },
    ),
    content_tables=("permit_types",),
    assistant_tools=[*tools.TOOLS, *licensing_tools.TOOLS],
    offers=(ADDRESS_RECORDS, PERMIT_SALES, PaidBills(go_on_when_bill_is_paid, lock_renewals_charged_on)),
)
