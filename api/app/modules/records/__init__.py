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
from ...registry.module_parts import (
    Account, AccountList, AlertTopic, Alerts, BackupTable, BellItems, Files, PublicCard, PublicSite, RetentionRule,
    StoredFiles, StoredPdfKind, StoredPdfTable,
)
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from .queries import delete_old_requests
from .documents import is_file_public
from . import archive, deadlines, document_routes, pages, performance, request_routes, schema, tools

BACKUP_TABLES: list[BackupTable] = [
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
            "size_bytes", "sha256", "object_key", "uploaded_by", "created_at", "file_stored_at",
        ],
        set(),
        True,
    ),
    (
        "public_records_requests",
        [
            "id", "request_number", "requester_name", "requester_email", "requester_phone",
            "subject", "description", "department", "status", "due_date", "assigned_to",
            "fee_estimate_cents", "response_notes", "fulfillment_object_key", "fulfillment_filename",
            "fulfilled_at", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="records",
    name="Public Documents & Contracts",
    description="Searchable archive of contracts, resolutions, easements, and insurance certificates with expiration tracking.",
    position=50,
    presets={
        "standard": {"foia_requests": True},
    },
    routers=[request_routes.router, document_routes.router],
    tables=schema.TABLES,
    folded=(Folded(("0001", "0002"), None),),
    backup_tables=BACKUP_TABLES,
    retention=[RetentionRule("retention_foia_years", "foia_pruned", "finished records requests", delete_old_requests)],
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
    rate_limits=[
        ("GET", "/api/records/public", 30, 60),
        ("POST", "/api/records/requests/public", 30, 60),
        ("GET", "/api/records/requests/public-lookup", 60, 60),
        ("GET", "/api/records/requests/public-download", 30, 60),
    ],
    public=PublicSite(
        cards=(PublicCard("records"),),
        search=pages.search,
        figures=pages.public_figures,
        performance=performance.PERFORMANCE,
    ),
    account=Account(lists=(AccountList("records_requests", pages.account_requests, pages.request_totals),)),
    alerts=Alerts(
        topics=(AlertTopic("records", "Public Contracts & Records", "Get notified when new public contracts, resolutions, or records are published.", "records.manage"),),
        groups=("records",),
        own_events=("records_",),
        bell=BellItems(pages.action_items),
        deadlines=(deadlines.DEADLINE,),
    ),
    files=Files(
        stored=(
            StoredFiles("repository_files", "object_key", "Records repository: {label}", "COALESCE(NULLIF(filename, ''), id::text)"),
            StoredFiles("public_records_requests", "fulfillment_object_key", "FOIA request #{label} fulfillment"),
        ),
        folders={"records": "Records & FOIA", "foia": "Records & FOIA"},
        pdfs=(
            StoredPdfKind(
                "record", "records", "records.manage", "Records", position=40,
                stored_in=StoredPdfTable(
                    "repository_files", "object_key",
                    title_sql="COALESCE(NULLIF(title, ''), filename)",
                    filename_sql="filename",
                    listed_sql="LOWER(filename) ~ '[.](pdf|docx?|xlsx?|pptx?)$'",
                    has_digest=True, stored_column="file_stored_at",
                ),
                public_url=lambda _conn, file_id: f"/api/records/public/files/{file_id}/download",
                is_public=is_file_public,
                can_be_web_only=True,
            ),
            StoredPdfKind(
                "records_response", "records", "records.manage", "Records Requests", position=70,
                stored_in=StoredPdfTable(
                    "public_records_requests", "fulfillment_object_key",
                    title_sql="request_number || ': ' || subject",
                    filename_sql="fulfillment_filename",
                    listed_sql="LOWER(fulfillment_filename) ~ '[.](pdf|docx?|xlsx?|pptx?)$'",
                    added_sql="fulfilled_at",
                ),
                public_url=lambda _conn, file_id: f"/api/records/requests/{file_id}/fulfillment-file",
                is_public=lambda _conn, _file_id: False,
                resident_facing=False,
                has_typed_title=False,
                check_only=True,
            ),
        ),
    ),
    assistant_tools=tools.TOOLS,
    offers=(archive.RECORDS_ARCHIVE,),
)
