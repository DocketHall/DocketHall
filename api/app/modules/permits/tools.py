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


"""What the assistant can do with this module. The work is in ``handlers.py``."""

from ...values.dates import in_words
from ...registry.module_parts import AssistantTool
from ...registry.tool_helpers import rest_action
from . import handlers
from ...text.words import in_sentence


def _create_permit_title(a: dict) -> str:
    verb = "Submit" if a.get("accepted_terms") else "Save draft"
    return f"{verb} {a.get('permit_type_name', 'permit')} application for {a.get('property_address', '')}"


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="create_permit",
        description="Start a permit or land-use application. It is saved as a draft unless the applicant has accepted the application terms (e.g., Variance Application, Building Permit, Zoning Permit, Conditional Use Permit, Mechanical/Plumbing Permit, Small Craft Permit).",
        action=rest_action("create_permit", handlers.create_permit_tool),
        permissions=("permits.manage", "permits.submit"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_type_name": {"type": "STRING", "description": "Exact permit type name (e.g. 'Variance Application', 'Building Permit', 'Zoning Permit', 'Conditional Use Permit')"},
                "permit_use_name": {"type": "STRING", "description": "Exact name of the specific use; required when the type has more than one (e.g. 'New Home', 'Reroof', 'Fence (over 7 feet)')"},
                "property_address": {"type": "STRING", "description": "Street address for the permit/variance"},
                "applicant_name": {"type": "STRING", "description": "Applicant name (required to submit)"},
                "applicant_email": {"type": "STRING", "description": "Optional applicant email"},
                "applicant_phone": {"type": "STRING", "description": "Optional applicant phone"},
                "description": {"type": "STRING", "description": "Project or variance description"},
                "accepted_terms": {"type": "BOOLEAN", "description": "True only when the user states that the applicant has accepted the application terms; the application is then submitted (default false = saved as a draft)"},
            },
            "required": ["permit_type_name", "property_address"],
        },
        open_in_demo=True,
        title=_create_permit_title,
        defaults={"accepted_terms": False},
        audience=lambda a: "" if a.get("accepted_terms") else "Saved as a draft. It is not submitted until the application terms are accepted in My Permits.",
        prepare=handlers.name_permit_choice,
    ),
    AssistantTool(
        name="update_permit_status",
        description="Update the status of an existing permit by permit_number (e.g. PRM-2026-0001). It cannot revoke or reinstate a permit.",
        action=rest_action("update_permit_status", handlers.update_permit_status_tool),
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "status": {"type": "STRING", "description": "New status: submitted, under_review, needs_info, approved, issued, denied, closed, withdrawn"},
                "notes": {"type": "STRING", "description": "Optional review notes"},
            },
            "required": ["permit_number", "status"],
        },
        open_in_demo=True,
        title=lambda a: f"Update permit {a.get('permit_number', '')} status to {in_sentence('permit_status', a.get('status'))}",
        prepare=handlers.check_status_change,
        audience=lambda _a: "The applicant can see the new status and the notes, and may be emailed them.",
    ),
    AssistantTool(
        name="schedule_inspection",
        description="Schedule an inspection for an existing permit by permit_number.",
        action=rest_action("schedule_inspection", handlers.schedule_inspection_tool),
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "inspection_type": {"type": "STRING", "description": "Inspection type (e.g. 'Framing', 'Final', 'Footing', 'Plumbing', 'Site')"},
                "scheduled_date": {"type": "STRING", "description": "Date YYYY-MM-DD"},
                "inspector": {"type": "STRING", "description": "Optional inspector name"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["permit_number", "inspection_type", "scheduled_date"],
        },
        features=("inspections",),
        open_in_demo=True,
        title=lambda a: f"Schedule {a.get('inspection_type', 'inspection')} for permit {a.get('permit_number', '')} on {in_words(a.get('scheduled_date'))}",
        defaults={"inspection_type": "Site Inspection"},
    ),
    AssistantTool(
        name="list_permits",
        description="List or search existing permits and variance applications. Drafts that were never submitted are left out unless status is 'draft'.",
        handler=handlers.list_permits_tool,
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by address, permit number, or type"},
                "status": {"type": "STRING", "description": "Optional status filter"},
                "oldest_first": {"type": "BOOLEAN", "description": "Sort by the date submitted, longest waiting first. Set it to find who has waited longest."},
            },
        },
        changes_data=False,
    ),
    AssistantTool(
        name="get_permit_details",
        description="Fetch full details, custom/planning fields, fee payment status, and attached documents for a specific permit or variance application.",
        handler=handlers.get_permit_details_tool,
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number (e.g. 'PRM-2026-0001')"},
            },
            "required": ["permit_number"],
        },
        changes_data=False,
    ),
    AssistantTool(
        name="read_permit_document",
        description="Extract and read the text contents of uploaded PDF, Word (.docx), or plain-text documents attached to a permit (when enabled in Modules -> Ask City Hall (AI)).",
        action=lambda args, _user: handlers.read_permit_document_tool(args),
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number (e.g. 'PRM-2026-0001')"},
                "document_id": {"type": "INTEGER", "description": "Optional specific document ID from get_permit_details; if omitted, reads all active (non-superseded) attachments"},
            },
            "required": ["permit_number"],
        },
        changes_data=False,
        unavailable=handlers.document_reading_off,
    ),
    AssistantTool(
        name="list_inspections",
        description="List or search permit inspections by permit number or result.",
        handler=handlers.list_inspections_tool,
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Optional permit number filter"},
                "result": {"type": "STRING", "description": "Optional result filter ('scheduled', 'passed', 'failed')"},
            },
        },
        changes_data=False,
        features=("inspections", "field_inspector"),
    ),
    AssistantTool(
        name="update_inspection",
        description="Record an inspection result (passed, failed, partial, cancelled, scheduled) or reschedule an inspection.",
        action=rest_action("update_inspection", handlers.update_inspection_tool),
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "inspection_id": {"type": "INTEGER", "description": "Inspection ID from list_inspections"},
                "result": {"type": "STRING", "description": "Result: 'scheduled', 'passed', 'failed', 'partial', or 'cancelled'"},
                "inspector": {"type": "STRING", "description": "Inspector name"},
                "scheduled_date": {"type": "STRING", "description": "Optional rescheduled date YYYY-MM-DD"},
                "notes": {"type": "STRING", "description": "Inspection findings or notes. Required with 'failed' or 'partial': what must be corrected"},
            },
            "required": ["inspection_id"],
        },
        features=("inspections",),
        open_in_demo=True,
        title=lambda a: f"Update inspection #{a.get('inspection_id', '')}" + (f" ({in_sentence('inspection_result', a['result'])})" if a.get("result") else ""),
    ),
    AssistantTool(
        name="add_permit_fee",
        description="Add a fee or payment entry to a permit.",
        action=rest_action("add_permit_fee", handlers.add_permit_fee_tool),
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number (e.g. 'PRM-2026-0001')"},
                "description": {"type": "STRING", "description": "Fee description"},
                "amount_dollars": {"type": "NUMBER", "description": "Amount in USD (e.g. 75.00)"},
                "entry_type": {"type": "STRING", "description": "'fee', 'payment', or 'adjustment' (default 'fee')"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["permit_number", "description", "amount_dollars"],
        },
        open_in_demo=True,
        title=lambda a: f"Add ${a.get('amount_dollars', '')} {a.get('entry_type', 'fee')} to permit {a.get('permit_number', '')}",
        defaults={"entry_type": "fee"},
    ),
    AssistantTool(
        name="send_permit_message",
        description="Post a staff comment or message on a permit application.",
        action=rest_action("send_permit_message", handlers.send_permit_message_tool),
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "body": {"type": "STRING", "description": "Message text"},
                "is_internal": {"type": "BOOLEAN", "description": "True for internal staff-only note, false for applicant-visible (default false)"},
            },
            "required": ["permit_number", "body"],
        },
        open_in_demo=True,
        title=lambda a: f"Post message on permit {a.get('permit_number', '')}",
        defaults={"is_internal": False},
        audience=lambda a: "Internal note: only staff can see this." if a.get("is_internal") else "The applicant will see this message and may be emailed a copy.",
    ),
    AssistantTool(
        name="push_permit_to_agenda",
        description="Push a permit or variance application onto a meeting agenda for council/board review.",
        action=rest_action("push_permit_to_agenda", handlers.push_permit_to_agenda_tool),
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "agenda_id": {"type": "INTEGER", "description": "Target agenda ID"},
                "section_name": {"type": "STRING", "description": "Agenda section (default 'New Business')"},
            },
            "required": ["permit_number", "agenda_id"],
        },
        also_needs=("agendas", "agendas.manage"),
        open_in_demo=True,
        title=lambda a: f"Push permit {a.get('permit_number', '')} to agenda #{a.get('agenda_id', '')}",
        defaults={"section_name": "New Business"},
        prepare=handlers.check_submitted,
        audience=lambda _a: "The applicant's name and the property address go on the agenda, which anyone can read once it is published.",
    ),
    AssistantTool(
        name="list_parcels",
        description="List or search municipal property parcels (address, parcel ID, owner, zoning).",
        handler=handlers.list_parcels_tool,
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional address, parcel_id, or owner search"},
                "limit": {"type": "INTEGER", "description": "Max parcels (default 15)"},
            },
        },
        changes_data=False,
    ),
    AssistantTool(
        name="create_parcel",
        description="Add a property parcel record to the municipal parcel registry.",
        action=rest_action("create_parcel", handlers.create_parcel_tool),
        permissions=("permits.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "parcel_id": {"type": "STRING", "description": "Parcel / APN identifier"},
                "address": {"type": "STRING", "description": "Street address"},
                "owner_name": {"type": "STRING", "description": "Property owner name"},
                "zoning_district": {"type": "STRING", "description": "Zoning district (e.g. 'R-1')"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["parcel_id", "address"],
        },
        open_in_demo=True,
        title=lambda a: f"Add parcel {a.get('parcel_id', '')} ({a.get('address', '')})",
    ),
]
