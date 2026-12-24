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


"""What the assistant can do with this module. The work is in ``records_handlers.py``."""

from ..module_parts import AssistantTool, PublicSection, RecordToChange
from ..tool_helpers import rest_action
from . import records_handlers as handlers

TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="create_public_record",
        description="Add a document to the Public Records repository (Policy, Contract, Resolution, Ordinance, Agreement, Guide).",
        action=rest_action("create_public_record", handlers.create_public_record_tool),
        permissions=("records.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Document title"},
                "category": {"type": "STRING", "description": "Policy, Contract, Resolution, Ordinance, Agreement, or Guide"},
                "counterparty": {"type": "STRING", "description": "Optional counterparty or department"},
                "notes": {"type": "STRING", "description": "Optional summary/notes"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["title", "category"],
        },
        title=lambda a: f"Create {a.get('category', 'Record')}: '{a.get('title', '')}'",
        publishes="is_public",
        defaults={"category": "Policy"},
    ),
    AssistantTool(
        name="search_records",
        description="Search Public Records / City Documents (policies, guides, ordinances, forms) by keyword and list their attached files.",
        handler=handlers.search_records_tool,
        permissions=("records.manage", "records.view"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keyword(s)"},
            },
            "required": ["query"],
        },
        changes_data=False,
        public=True,
        public_section=PublicSection("records", staff=("records.manage", "records.view")),
    ),
    AssistantTool(
        name="read_record_file",
        description="Extract and read the text content of an attached file (PDF, DOCX, TXT, etc.) from Public Records using its file_id from search_records.",
        action=handlers.read_record_file_tool,
        permissions=("records.manage", "records.view"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "file_id": {"type": "INTEGER", "description": "File ID returned by search_records"},
            },
            "required": ["file_id"],
        },
        changes_data=False,
    ),
    AssistantTool(
        name="list_foia_requests",
        description="List or search Public Records / FOIA requests.",
        handler=handlers.list_foia_requests_tool,
        permissions=("records.manage", "records.view"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by request number, subject, or requester"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
        changes_data=False,
        features=("foia_requests",),
    ),
    AssistantTool(
        name="update_foia_request",
        description="Update a Public Records / FOIA request (status, assigned_to, response_notes, estimated_fee).",
        action=rest_action("update_foia_request", handlers.update_foia_request_tool),
        permissions=("records.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "request_number": {"type": "STRING", "description": "FOIA request number (e.g. 'FOIA-2026-0001')"},
                "status": {"type": "STRING", "description": "Status: 'submitted', 'in_review', 'fulfilled', or 'denied'"},
                "assigned_to": {"type": "STRING", "description": "Assigned staff username"},
                "response_notes": {"type": "STRING", "description": "Response or fulfillment notes"},
                "estimated_fee": {"type": "STRING", "description": "Optional estimated fee (e.g. '$0.00')"},
            },
            "required": ["request_number"],
        },
        features=("foia_requests",),
        title=lambda a: f"Update FOIA request {a.get('request_number', '')}",
    ),
    AssistantTool(
        name="update_public_record",
        description="Update an existing Public Records repository document (title, category, is_public, notes).",
        action=rest_action("update_public_record", handlers.update_public_record_tool),
        permissions=("records.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "doc_id": {"type": "INTEGER", "description": "Repository document ID"},
                "title": {"type": "STRING", "description": "Updated title"},
                "category": {"type": "STRING", "description": "Updated category"},
                "is_public": {"type": "BOOLEAN", "description": "Whether publicly visible"},
                "notes": {"type": "STRING", "description": "Updated notes"},
            },
            "required": ["doc_id"],
        },
        title=lambda a: f"Update public record #{a.get('doc_id', '')}",
        changes=RecordToChange("repository_documents", "doc_id", "title", "is_public", "is_public"),
    ),
]
