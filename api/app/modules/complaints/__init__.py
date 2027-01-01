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

"""Administrative & Code Complaints module definition."""
from ...registry.module_parts import (
    Account, AccountList, Alerts, BackupTable, BellItems, Files, PublicCard, PublicSite, RetentionRule, StoredFiles,
    StoredPdfKind, StoredPdfTable, TableLink,
)
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from . import parts, routes, schema, tools
from .queries import CODE_CASES
from .retention import delete_old_complaints

BACKUP_TABLES: list[BackupTable] = [
    (
        "complaint_settings",
        [
            "id", "code_citation", "privacy_statute", "max_compliance_days", "ordinance_presets", "updated_at",
            "hearing_body", "hearing_request_days", "hearing_instructions",
        ],
        {"ordinance_presets"},
        False,
    ),
    (
        "complaints",
        [
            "id", "complaint_number", "intake_channel", "is_anonymous", "is_real_property_complaint",
            "complainant_user_id", "complainant_username", "complainant_name", "complainant_email",
            "complainant_phone", "complainant_address",
            "subject_property_address", "subject_person_name", "ordinance_section",
            "conduct_description", "date_observed",
            "status", "assigned_to", "assisting_agency", "investigation_report", "internal_notes",
            "nov_issued_at", "nov_issuing_official", "nov_violation_datetime",
            "nov_required_action", "nov_compliance_deadline", "hearing_requested_at",
            "council_meeting_date", "final_resolution", "resolved_at",
            "code_section_id", "enforcement_stage", "reinspection_date",
            "citation_amount_cents", "citation_issued_at",
            "created_at", "updated_at", "latitude", "longitude", "upload_token_hash",
            "nov_observed_violation", "nov_hearing_days",
        ],
        set(),
        True,
    ),
    (
        "complaint_reinspections",
        ["id", "complaint_id", "inspect_date", "inspector", "outcome", "notes", "created_at"],
        set(),
        True,
    ),
    (
        "complaint_documents",
        [
            "id", "complaint_id", "doc_category", "is_confidential", "pending_review", "title", "filename",
            "content_type", "size_bytes", "sha256", "object_key", "uploaded_by", "created_at",
        ],
        set(),
        True,
    ),
    (
        "complaint_activity_log",
        ["id", "complaint_id", "action", "actor_username", "is_internal", "note", "created_at"],
        set(),
        True,
    ),
    (
        "complaint_messages",
        ["id", "complaint_id", "sender_username", "sender_role", "is_internal", "body", "created_at"],
        set(),
        True,
    ),
    (
        "municipal_assets",
        [
            "id", "asset_tag", "name", "category", "location", "status", "condition",
            "manufacturer", "model_serial", "installed_date", "warranty_expires",
            "maintenance_interval_days", "last_maintained_at", "next_maintenance_due",
            "notes", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "public_works_orders",
        [
            "id", "work_order_number", "source_complaint_id", "category", "asset_id",
            "location", "description", "priority", "status", "assigned_crew",
            "estimated_cost_cents", "reporter_name", "reporter_email", "completion_notes",
            "completed_at", "created_at", "updated_at", "latitude", "longitude",
            "asset_record_id", "photo_object_key", "photo_filename",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="complaints",
    name="311 & Code Enforcement",
    description="Zero-fee complaint intake, 311 work orders, municipal asset inventory & PM, investigations, and Notices of Violation.",
    position=60,
    presets={
        "starter": {"work_orders": False, "nov_enforcement": False},
        "standard": {"work_orders": True, "nov_enforcement": False},
    },
    routers=[routes.router],
    tables=schema.TABLES,
    table_links=(TableLink("complaints", "code_section_id", "code_sections"),),
    add_demo_data=schema.add_demo_data,
    folded=(Folded(("0001", "0002"), None),),
    backup_tables=BACKUP_TABLES,
    retention=[RetentionRule("retention_complaints_years", "complaints_pruned", "closed complaints", delete_old_complaints)],
    permissions=[
        {"key": "complaints.manage", "label": "Investigate Complaints & Issue Notices"},
        {"key": "complaints.work_orders", "label": "Manage 311 Work Orders & Assets"},
        {"key": "complaints.delete", "label": "Permanently Delete Complaints, Work Orders & Assets"},
        {"key": "complaints.settings", "label": "Change 311 Settings & Who Gets 311 Alerts"},
        {"key": "complaints.view_private", "label": "View Confidential Complainant Identity & Private Data"},
        {"key": "complaints.submit", "label": "Report Issues & Track My Reports"},
        {"key": "complaints.log", "label": "View Public Complaint Log Book"},
    ],
    features=[
        {"key": "work_orders", "label": "311 Public Works Orders", "description": "Dispatch and track public works maintenance orders from 311 requests.", "default": True, "routes": [r"^/api/complaints/work-orders(/|$)"]},
        {"key": "nov_enforcement", "label": "Notices of Violation & Hearings", "description": "Formal NOV issuance, compliance deadlines, citations, and council hearings.", "default": True, "routes": [r"^/api/complaints/[^/]+/nov(-pdf)?$"]},
    ],
    nav_groups=[
        {
            "id": "complaints-staff",
            "label": "311 & Code Enforcement",
            "section_title": "Staff",
            "items": [
                {"section": "complaints-manage", "label": "Complaint Queue & Investigations", "permission": "complaints.manage"},
                {"section": "complaints-manage/work_orders", "label": "Work Orders", "permission": "complaints.work_orders", "icon": "work_orders_plus"},
                {"section": "complaints-manage/assets", "label": "Assets & Preventive Maintenance", "permission": "complaints.work_orders", "icon": "assets"},
                {"section": "preferences-complaints", "label": "311 & Code Preferences", "permission": "complaints.settings"},
            ],
        },
        {
            "id": "complaints-resident",
            "label": "Report an Issue",
            "section_title": "Report an Issue",
            "permission": "complaints.log",
            "items": [
                {"section": "complaints-file", "label": "File a Code Complaint", "permission": "complaints.submit"},
                {"section": "my-complaints", "label": "My Reports", "permission": "complaints.submit"},
                {"section": "complaints-log", "label": "Complaint Log Book", "permission": "complaints.log"},
            ],
        },
    ],
    rate_limits=[
        ("POST", "/api/complaints$", 30, 60),
        ("POST", "/api/complaints/public", 30, 60),
        ("GET", "/api/complaints/public-log", 30, 60),
        ("GET", "/api/complaints/public-lookup", 60, 60),
        ("POST", "/api/complaints/work-orders/public/photo", 15, 60),
        ("POST", "/api/complaints/work-orders/public", 30, 60),
        ("GET", "/api/complaints/work-orders/public-lookup", 60, 60),
        ("GET", "/api/complaints/documents/*/download", 30, 60),
        ("POST", "/api/complaints/*/messages", 20, 60),
        ("POST", "/api/complaints/*/documents", 15, 60),
    ],
    # Evidence, sent with a short-lived upload token (25 MB files).
    # A resident's photo with a 311 request (8 MB files).
    # harmless: a little more or less room for a body changes nothing, as each route refuses a file over its own limit
    public_uploads=[
        (r"^/api/complaints/[0-9]+/documents/?$", 26 * 1024 * 1024),
        (r"^/api/complaints/work-orders/public/photo/?$", 9 * 1024 * 1024),
    ],
    public=PublicSite(
        cards=(PublicCard("complaints", "/complaints"),),
        figures=parts.public_figures,
        performance=parts.PERFORMANCE,
    ),
    account=Account(
        lists=(AccountList("complaints", parts.account_complaints, parts.complaint_totals),),
        items=parts.account_orders,
        email_verified=parts.email_verified,
    ),
    alerts=Alerts(
        groups=("complaints",),
        chosen_with={"complaints": "complaints.settings"},
        everyone_unless_chosen={"complaints_submitted": "complaints.manage", "complaints_work_order": "complaints.work_orders"},
        webhooks={
            "complaint.created": "311 / Code Complaint Filed",
            "work_order.created": "Public Works Order Created",
            "work_order.completed": "Public Works Order Completed",
        },
        own_events=("complaints_", "complaint.", "work_order."),
        bell=BellItems(parts.action_items),
        deadlines=(parts.DEADLINE,),
    ),
    files=Files(
        stored=(
            StoredFiles("complaint_documents", "object_key", "Complaint {label}", "'#' || complaint_id::text || ' ' || COALESCE(NULLIF(filename, ''), id::text)"),
            StoredFiles("public_works_orders", "photo_object_key", "311 request {label}", "work_order_number"),
        ),
        folders={"complaints": "311 & Code Enforcement"},
        pdfs=(
            StoredPdfKind(
                "complaint_document", "complaints", "complaints.manage", "Complaints", position=60,
                stored_in=StoredPdfTable(
                    "complaint_documents", "object_key",
                    title_sql="(SELECT complaint_number FROM complaints c WHERE c.id = complaint_id) || ': ' || COALESCE(NULLIF(title, ''), filename)",
                    filename_sql="filename",
                    listed_sql="NOT is_confidential AND NOT pending_review AND LOWER(filename) ~ '[.](pdf|docx?|xlsx?|pptx?)$'",
                ),
                public_url=lambda _conn, file_id: f"/api/complaints/documents/{file_id}/download",
                is_public=lambda _conn, _file_id: False,
                resident_facing=False,
                has_typed_title=False,
                check_only=True,
            ),
        ),
    ),
    assistant_tools=tools.TOOLS,
    offers=(CODE_CASES,),
)
