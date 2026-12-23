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

"""Contracts, Resolutions & Document Repository module definition."""
from ..module_parts import AlertTopic, RetentionRule, StoredFiles
from ..record_queries import delete_old_requests
from ..records import document_routes, request_routes, schema
from ..records.documents import is_file_public
from ..registry import CivicModule, StoredPdfKind
from . import records_parts as parts, records_tools

RECORDS_BACKUP_TABLES: list[tuple[str, list[str], set[str], bool]] = [
    (
        "repository_documents",
        [
            "id", "doc_number", "category", "title", "counterparty",
            "effective_date", "expiration_date", "renewal_notice_days",
            "auto_unpublish_on_expire", "status", "tags", "notes", "is_public", "created_by",
            "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "repository_files",
        [
            "id", "document_id", "title", "filename", "content_type",
            "size_bytes", "sha256", "object_key", "uploaded_by", "created_at",
        ],
        set(),
        True,
    ),
    (
        "public_records_requests",
        [
            "id", "request_number", "requester_name", "requester_email", "requester_phone",
            "subject", "description", "department", "status", "due_date", "assigned_to",
            "fee_estimate", "response_notes", "fulfillment_object_key", "fulfillment_filename",
            "fulfilled_at", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="records",
    position=50,
    public_cards=("records",),
    name="Public Documents & Contracts",
    description="Searchable archive of contracts, resolutions, easements, and insurance certificates with expiration tracking.",
    routers=[request_routes.router, document_routes.router],
    bootstrap=schema.bootstrap,
    stored_pdfs=[StoredPdfKind("record", "records", is_public=is_file_public)],
    permissions=[
        {"key": "records.manage", "label": "Manage Contracts, Resolutions & Public Documents"},
        {"key": "records.view", "label": "View Internal Contracts & Documents"},
    ],
    features=[
        {"key": "foia_requests", "label": "FOIA / Public Records Requests", "description": "Online FOIA intake, status tracking, and response file delivery.", "default": True, "routes": [r"^/api/records/requests(/|$)"]},
    ],
    nav_groups=[
        {
            "id": "records-staff",
            "label": "Documents",
            "section_title": "Staff",
            "permission": "records.view",
            "items": [
                {"section": "records-repo", "label": "Contracts & Resolutions", "permission": "records.view"},
                {"section": "records-repo/foia", "label": "FOIA / Public Records", "permission": "records.manage", "feature": "foia_requests"},
            ],
        },
    ],
    backup_tables=RECORDS_BACKUP_TABLES,
    search=parts.search,
    public_figures=parts.public_figures,
    performance=parts.PERFORMANCE,
    alert_topics=[AlertTopic("records", "Public Contracts & Records", "Get notified when new public contracts, resolutions, or records are published.", "records.manage")],
    account_lists={"records_requests": parts.account_requests},
    account_counts=parts.account_counts,
    action_items=parts.action_items,
    action_item_keys=("foia-",),
    alert_groups=("records",),
    own_events=("records_",),
    presets={
        "standard": {"foia_requests": True},
    },
    stored_files=[
        StoredFiles("repository_files", "object_key", "Records repository: {label}", "COALESCE(NULLIF(filename, ''), id::text)"),
        StoredFiles("public_records_requests", "fulfillment_object_key", "FOIA request #{label} fulfillment"),
    ],
    storage_folders={"records": "Records & FOIA", "foia": "Records & FOIA"},
    retention=[RetentionRule("retention_foia_years", "foia_pruned", delete_old_requests)],
    assistant_tools=records_tools.TOOLS,
)
