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

"""Extended AI Assistant tool declarations and handlers covering all DocketHall modules."""
from __future__ import annotations

import json


EXT_TOOL_DECLARATIONS: list[dict] = [
    # --- Agendas & Legislative ---
    {
        "name": "delete_agenda_item",
        "description": "Remove an item from an in-progress agenda by agenda_id and item_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Agenda item ID"},
            },
            "required": ["agenda_id", "item_id"],
        },
    },
    {
        "name": "merge_agenda_items",
        "description": "Merge two items on an in-progress agenda into a single item: updates keep_item_id with the combined content, moves any attachments, and deletes remove_item_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "keep_item_id": {"type": "INTEGER", "description": "Item ID to keep and update"},
                "remove_item_id": {"type": "INTEGER", "description": "Item ID to merge into keep_item_id and remove"},
                "title": {"type": "STRING", "description": "Combined item title"},
                "description": {"type": "STRING", "description": "Combined item description"},
                "recommended_motion": {"type": "STRING", "description": "Optional combined recommended motion"},
                "fiscal_impact": {"type": "STRING", "description": "Optional combined fiscal impact"},
            },
            "required": ["agenda_id", "keep_item_id", "remove_item_id", "title"],
        },
    },
    {
        "name": "update_todo",
        "description": "Update an agenda backlog todo item (title, todo_status, assigned_to, due_date, notes).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "todo_id": {"type": "INTEGER", "description": "Backlog todo item ID"},
                "title": {"type": "STRING", "description": "Updated title"},
                "todo_status": {"type": "STRING", "description": "Status: 'open', 'in_progress', or 'done'"},
                "assigned_to": {"type": "STRING", "description": "Assigned username"},
                "due_date": {"type": "STRING", "description": "Due date YYYY-MM-DD"},
                "notes": {"type": "STRING", "description": "Updated notes"},
            },
            "required": ["todo_id"],
        },
    },
    {
        "name": "assign_todo_to_agenda",
        "description": "Assign a backlog todo item onto a specific agenda.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "todo_id": {"type": "INTEGER", "description": "Backlog todo item ID"},
                "agenda_id": {"type": "INTEGER", "description": "Target agenda ID"},
                "section_name": {"type": "STRING", "description": "Agenda section (default 'New Business')"},
            },
            "required": ["todo_id", "agenda_id"],
        },
    },
    {
        "name": "list_council_submissions",
        "description": "List council/staff agenda item submissions (pending, accepted, or declined).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "status": {"type": "STRING", "description": "Optional status filter: 'pending', 'accepted', or 'declined'"},
                "limit": {"type": "INTEGER", "description": "Max items (default 12)"},
            },
        },
    },
    {
        "name": "propose_agenda_item",
        "description": "Submit a NEW agenda item proposal (council submission) for clerk/staff review. To revise an existing pending proposal, use update_council_submission instead.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Proposed agenda item title"},
                "description": {"type": "STRING", "description": "Background / justification"},
                "section": {"type": "STRING", "description": "Suggested section (default 'New Business')"},
                "recommended_motion": {"type": "STRING", "description": "Optional recommended motion"},
                "fiscal_impact": {"type": "STRING", "description": "Optional fiscal impact"},
                "target_date": {"type": "STRING", "description": "Optional target meeting date YYYY-MM-DD"},
                "target_note": {"type": "STRING", "description": "Optional note about target meeting"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "update_council_submission",
        "description": "Revise or update an existing pending agenda item proposal (council submission) in place instead of creating a duplicate.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "submission_id": {"type": "INTEGER", "description": "ID of the pending council submission to update"},
                "title": {"type": "STRING", "description": "Updated proposal title"},
                "description": {"type": "STRING", "description": "Updated background / justification"},
                "section": {"type": "STRING", "description": "Updated suggested section"},
                "recommended_motion": {"type": "STRING", "description": "Updated recommended motion"},
                "fiscal_impact": {"type": "STRING", "description": "Updated fiscal impact"},
                "target_date": {"type": "STRING", "description": "Updated target meeting date YYYY-MM-DD"},
                "target_note": {"type": "STRING", "description": "Updated note about target meeting"},
            },
            "required": ["submission_id"],
        },
    },
    {
        "name": "decide_council_submission",
        "description": "Accept a council submission onto an agenda or decline it.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "submission_id": {"type": "INTEGER", "description": "Submission ID"},
                "decision": {"type": "STRING", "description": "'accept' or 'decline'"},
                "agenda_id": {"type": "INTEGER", "description": "Required when decision is 'accept'"},
                "review_note": {"type": "STRING", "description": "Optional review note"},
            },
            "required": ["submission_id", "decision"],
        },
    },
    {
        "name": "archive_item_to_records",
        "description": "Archive an agenda item (and its attachments) into the Public Records repository.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Agenda item ID"},
                "category": {"type": "STRING", "description": "Record category (e.g. 'Resolution', 'Ordinance', 'Minutes')"},
                "is_public": {"type": "BOOLEAN", "description": "Whether the archived record should be publicly visible (defaults to false; requires finalized agenda if true)"},
            },
            "required": ["agenda_id", "item_id"],
        },
    },
    # --- Permits, Inspections, Parcels, Contractors & Compliance ---
    {
        "name": "update_inspection",
        "description": "Record an inspection result (passed, failed, partial, cancelled, scheduled) or reschedule an inspection.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "inspection_id": {"type": "INTEGER", "description": "Inspection ID from list_inspections"},
                "result": {"type": "STRING", "description": "Result: 'scheduled', 'passed', 'failed', 'partial', or 'cancelled'"},
                "inspector": {"type": "STRING", "description": "Inspector name"},
                "scheduled_date": {"type": "STRING", "description": "Optional rescheduled date YYYY-MM-DD"},
                "notes": {"type": "STRING", "description": "Inspection findings or notes"},
            },
            "required": ["inspection_id"],
        },
    },
    {
        "name": "add_permit_fee",
        "description": "Add a fee or payment entry to a permit.",
        "parameters": {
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
    },
    {
        "name": "send_permit_message",
        "description": "Post a staff comment or message on a permit application.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "body": {"type": "STRING", "description": "Message text"},
                "is_internal": {"type": "BOOLEAN", "description": "True for internal staff-only note, false for applicant-visible (default false)"},
            },
            "required": ["permit_number", "body"],
        },
    },
    {
        "name": "push_permit_to_agenda",
        "description": "Push a permit or variance application onto a meeting agenda for council/board review.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "agenda_id": {"type": "INTEGER", "description": "Target agenda ID"},
                "section_name": {"type": "STRING", "description": "Agenda section (default 'New Business')"},
            },
            "required": ["permit_number", "agenda_id"],
        },
    },
    {
        "name": "list_parcels",
        "description": "List or search municipal property parcels (address, parcel ID, owner, zoning).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional address, parcel_id, or owner search"},
                "limit": {"type": "INTEGER", "description": "Max parcels (default 15)"},
            },
        },
    },
    {
        "name": "create_parcel",
        "description": "Add a property parcel record to the municipal parcel registry.",
        "parameters": {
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
    },
    {
        "name": "update_contractor_license",
        "description": "Update a contractor license (status, email, phone, license_type).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "contractor_id": {"type": "INTEGER", "description": "Contractor ID"},
                "license_number": {"type": "STRING", "description": "License number if contractor_id is unknown"},
                "status": {"type": "STRING", "description": "Status: 'active', 'suspended', 'expired', or 'revoked'"},
                "email": {"type": "STRING", "description": "Updated email"},
                "phone": {"type": "STRING", "description": "Updated phone"},
            },
        },
    },
    {
        "name": "create_compliance_program",
        "description": "Register a recurring compliance inspection program (e.g. Rental, Fire, Health).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "program_type": {"type": "STRING", "description": "Program type (e.g. 'Rental Housing', 'Fire Safety', 'Health')"},
                "property_address": {"type": "STRING", "description": "Property address"},
                "owner_name": {"type": "STRING", "description": "Owner name"},
                "cycle_months": {"type": "INTEGER", "description": "Inspection cycle in months (default 12)"},
                "next_inspection_date": {"type": "STRING", "description": "Next inspection YYYY-MM-DD"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["program_type", "property_address"],
        },
    },
    {
        "name": "record_compliance_inspection",
        "description": "Record an inspection outcome on a recurring compliance program.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "program_id": {"type": "INTEGER", "description": "Compliance program ID"},
                "result": {"type": "STRING", "description": "Result: 'pass' or 'fail'"},
                "inspector": {"type": "STRING", "description": "Inspector name"},
                "notes": {"type": "STRING", "description": "Inspection notes"},
            },
            "required": ["program_id", "result"],
        },
    },
    # --- Complaints & 311 Work Orders ---
    {
        "name": "update_complaint",
        "description": "Update a code-enforcement complaint (status, assigned_to, enforcement_stage, investigation_report, final_resolution).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "complaint_number": {"type": "STRING", "description": "Complaint number (e.g. 'CMP-2026-0001')"},
                "status": {"type": "STRING", "description": "Status: 'submitted', 'investigating', 'informal_resolution', 'notice_of_violation', 'hearing_requested', 'council_review', 'resolved', or 'dismissed'"},
                "assigned_to": {"type": "STRING", "description": "Assigned staff username"},
                "enforcement_stage": {"type": "STRING", "description": "Optional enforcement stage"},
                "investigation_report": {"type": "STRING", "description": "Investigation findings"},
                "final_resolution": {"type": "STRING", "description": "Final resolution summary"},
            },
            "required": ["complaint_number"],
        },
    },
    {
        "name": "update_work_order",
        "description": "Update a 311 / Public Works work order (status, priority, assigned_crew, completion_notes).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "work_order_number": {"type": "STRING", "description": "Work order number (e.g. 'WO-2026-0001')"},
                "status": {"type": "STRING", "description": "Status: 'open', 'in_progress', 'completed', or 'cancelled'"},
                "priority": {"type": "STRING", "description": "Priority: 'low', 'normal', 'high', or 'emergency'"},
                "assigned_crew": {"type": "STRING", "description": "Assigned crew or technician"},
                "completion_notes": {"type": "STRING", "description": "Work or completion notes"},
            },
            "required": ["work_order_number"],
        },
    },
    # --- Public Records & FOIA ---
    {
        "name": "update_foia_request",
        "description": "Update a Public Records / FOIA request (status, assigned_to, response_notes, estimated_fee).",
        "parameters": {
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
    },
    {
        "name": "update_public_record",
        "description": "Update an existing Public Records repository document (title, category, is_public, notes).",
        "parameters": {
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
    },
    # --- Codification ---
    {
        "name": "create_code_chapter",
        "description": "Create a new Municipal City Code chapter/title.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "code_prefix": {"type": "STRING", "description": "Chapter/Title prefix (e.g. 'Title 6' or 'Ch. 12')"},
                "title": {"type": "STRING", "description": "Chapter title"},
                "description": {"type": "STRING", "description": "Optional chapter description"},
                "is_published": {"type": "BOOLEAN", "description": "Publish publicly. Only true when the user asked to publish it (default false)"},
            },
            "required": ["code_prefix", "title"],
        },
    },
    {
        "name": "create_code_section",
        "description": "Create a new Municipal City Code section inside a chapter.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "chapter_id": {"type": "INTEGER", "description": "Chapter ID"},
                "section_number": {"type": "STRING", "description": "Section number (e.g. '6.04.010')"},
                "title": {"type": "STRING", "description": "Section title"},
                "body": {"type": "STRING", "description": "Section legal text"},
                "summary": {"type": "STRING", "description": "Plain-language summary"},
                "ordinance_ref": {"type": "STRING", "description": "Adopting ordinance reference"},
                "is_published": {"type": "BOOLEAN", "description": "Publish publicly. Only true when the user asked to publish it (default false)"},
            },
            "required": ["chapter_id", "section_number", "title", "body"],
        },
    },
    {
        "name": "update_code_section",
        "description": "Amend or update an existing Municipal City Code section.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "section_id": {"type": "INTEGER", "description": "Code section ID"},
                "section_number": {"type": "STRING", "description": "Section number if section_id is unknown"},
                "title": {"type": "STRING", "description": "Updated title"},
                "body": {"type": "STRING", "description": "Updated legal text"},
                "summary": {"type": "STRING", "description": "Updated summary"},
                "ordinance_ref": {"type": "STRING", "description": "Amending ordinance reference"},
                "is_published": {"type": "BOOLEAN", "description": "Publish or unpublish"},
            },
        },
    },
    # --- Calendar & Reservations ---
    {
        "name": "update_calendar_event",
        "description": "Update an existing municipal calendar event by event_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "event_id": {"type": "INTEGER", "description": "Calendar event ID"},
                "title": {"type": "STRING", "description": "Updated title"},
                "event_date": {"type": "STRING", "description": "Updated date YYYY-MM-DD"},
                "start_time": {"type": "STRING", "description": "Updated start time"},
                "location": {"type": "STRING", "description": "Updated location"},
                "description": {"type": "STRING", "description": "Updated description"},
                "is_public": {"type": "BOOLEAN", "description": "Public visibility"},
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "delete_calendar_event",
        "description": "Delete a municipal calendar event by event_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "event_id": {"type": "INTEGER", "description": "Calendar event ID"},
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "decide_facility_reservation",
        "description": "Approve, decline, or cancel a facility reservation request.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "reservation_id": {"type": "INTEGER", "description": "Reservation ID from list_facility_reservations"},
                "status": {"type": "STRING", "description": "'approved', 'declined', or 'cancelled'"},
                "staff_notes": {"type": "STRING", "description": "Optional staff notes"},
            },
            "required": ["reservation_id", "status"],
        },
    },
    # --- Communications: Directory, FAQs, Form Submissions ---
    {
        "name": "update_directory_entry",
        "description": "Update a City Directory contact (staff, department, or official).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "entry_id": {"type": "INTEGER", "description": "Directory entry ID"},
                "name_match": {"type": "STRING", "description": "Contact name if entry_id is unknown"},
                "title_role": {"type": "STRING", "description": "Updated title/role"},
                "department": {"type": "STRING", "description": "Updated department"},
                "email": {"type": "STRING", "description": "Updated email"},
                "phone": {"type": "STRING", "description": "Updated phone"},
                "office_hours": {"type": "STRING", "description": "Updated office hours"},
                "is_public": {"type": "BOOLEAN", "description": "Public visibility"},
            },
        },
    },
    {
        "name": "list_faqs",
        "description": "List or search City Frequently Asked Questions.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword"},
                "limit": {"type": "INTEGER", "description": "Max FAQs (default 15)"},
            },
        },
    },
    {
        "name": "update_faq",
        "description": "Update an existing City FAQ by faq_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "faq_id": {"type": "INTEGER", "description": "FAQ ID"},
                "question": {"type": "STRING", "description": "Updated question"},
                "answer": {"type": "STRING", "description": "Updated answer"},
                "category": {"type": "STRING", "description": "Updated category"},
                "is_public": {"type": "BOOLEAN", "description": "Public visibility"},
            },
            "required": ["faq_id"],
        },
    },
    {
        "name": "list_form_submissions",
        "description": "List citizen submissions for a City Form or Poll.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "form_id": {"type": "INTEGER", "description": "Form ID from list_forms"},
                "limit": {"type": "INTEGER", "description": "Max submissions (default 15)"},
            },
            "required": ["form_id"],
        },
    },
    {
        "name": "update_form",
        "description": "Update an existing City Form or Poll (title, description, fields, forward_emails, visibility). Call list_forms first to inspect current fields before modifying.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "form_id": {"type": "INTEGER", "description": "Form ID from list_forms"},
                "slug": {"type": "STRING", "description": "Form slug if form_id is not known"},
                "title": {"type": "STRING", "description": "Updated form title"},
                "description": {"type": "STRING", "description": "Updated form description/instructions"},
                "fields": {"type": "ARRAY", "description": "Full updated list of form field objects (key, section, label, type, required, options)", "items": {"type": "OBJECT"}},
                "allow_anonymous": {"type": "BOOLEAN", "description": "Whether anonymous submissions are allowed"},
                "is_public": {"type": "BOOLEAN", "description": "Public visibility"},
                "forward_emails": {"type": "STRING", "description": "Comma-separated email addresses to forward submissions to"},
                "closes_at": {"type": "STRING", "description": "Optional closing date YYYY-MM-DD, or empty string to clear"},
            },
        },
    },
    # --- Utility Billing & Municipal Citations ---
    {
        "name": "record_bill_payment",
        "description": "Record an offline/check/cash/card payment on a utility bill or citation.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "reference_number": {"type": "STRING", "description": "Bill or citation reference number (e.g. 'UTL-2026-0001' or 'CIT-2026-0001')"},
                "amount_paid": {"type": "STRING", "description": "Amount paid (e.g. '85.50')"},
                "payment_method": {"type": "STRING", "description": "Method: 'check', 'cash', 'ach', or 'card' (default 'check')"},
                "payment_ref": {"type": "STRING", "description": "Check number or receipt reference"},
                "notes": {"type": "STRING", "description": "Optional payment notes"},
            },
            "required": ["reference_number", "amount_paid"],
        },
    },
    {
        "name": "update_bill",
        "description": "Update a utility bill or citation (amount_due, due_date, dispute_status, notes).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "reference_number": {"type": "STRING", "description": "Bill or citation reference number"},
                "amount_due": {"type": "STRING", "description": "Updated amount due"},
                "due_date": {"type": "STRING", "description": "Updated due date YYYY-MM-DD"},
                "dispute_status": {"type": "STRING", "description": "Dispute status: 'none', 'contested', 'upheld', or 'waived'"},
                "notes": {"type": "STRING", "description": "Updated notes"},
            },
            "required": ["reference_number"],
        },
    },
    # --- Admin: Users & Audit ---
    {
        "name": "list_users",
        "description": "List DocketHall user accounts (admin only).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Max users (default 25)"},
            },
        },
    },
    {
        "name": "update_user_role",
        "description": "Update a user's role or active status (admin only).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "username": {"type": "STRING", "description": "Username to update"},
                "role": {"type": "STRING", "description": "Role: 'admin', 'admin_staff', 'read_only', or 'applicant'"},
                "is_active": {"type": "BOOLEAN", "description": "True to enable, False to disable"},
            },
            "required": ["username"],
        },
    },
    {
        "name": "list_audit_log",
        "description": "View recent entries from the DocketHall admin audit log.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action_filter": {"type": "STRING", "description": "Optional action keyword filter"},
                "limit": {"type": "INTEGER", "description": "Max entries (default 20)"},
            },
        },
    },
]

EXT_TOOL_ACCESS: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "delete_agenda_item": ("agendas", ("agendas.manage",)),
    "merge_agenda_items": ("agendas", ("agendas.manage",)),
    "update_todo": ("agendas", ("agendas.manage",)),
    "assign_todo_to_agenda": ("agendas", ("agendas.manage",)),
    "list_council_submissions": ("agendas", ("agendas.manage", "agendas.submit")),
    "propose_agenda_item": ("agendas", ("agendas.submit", "agendas.manage")),
    "update_council_submission": ("agendas", ("agendas.submit", "agendas.manage")),
    "decide_council_submission": ("agendas", ("agendas.manage",)),
    "archive_item_to_records": ("agendas", ("agendas.manage",)),
    "update_inspection": ("permits", ("permits.manage",)),
    "add_permit_fee": ("permits", ("permits.manage",)),
    "send_permit_message": ("permits", ("permits.manage",)),
    "push_permit_to_agenda": ("permits", ("permits.manage",)),
    "list_parcels": ("permits", ("permits.manage",)),
    "create_parcel": ("permits", ("permits.manage",)),
    "update_contractor_license": ("licensing", ("licensing.manage",)),
    "create_compliance_program": ("licensing", ("licensing.manage",)),
    "record_compliance_inspection": ("licensing", ("licensing.manage",)),
    "update_complaint": ("complaints", ("complaints.manage",)),
    "update_work_order": ("complaints", ("complaints.manage",)),
    "update_foia_request": ("records", ("records.manage",)),
    "update_public_record": ("records", ("records.manage",)),
    "create_code_chapter": ("codification", ("codification.manage",)),
    "create_code_section": ("codification", ("codification.manage",)),
    "update_code_section": ("codification", ("codification.manage",)),
    "update_calendar_event": ("calendar", ("calendar.manage",)),
    "delete_calendar_event": ("calendar", ("calendar.manage",)),
    "decide_facility_reservation": ("reservations", ("calendar.manage",)),
    "update_directory_entry": ("communications", ("directory.manage",)),
    "list_faqs": ("communications", ()),
    "update_faq": ("communications", ("directory.manage",)),
    "list_form_submissions": ("communications", ("forms.manage",)),
    "update_form": ("communications", ("forms.manage",)),
    "record_bill_payment": (None, ("utilities.manage", "citations.manage")),
    "update_bill": (None, ("utilities.manage", "citations.manage")),
    "list_users": (None, ("__admin__",)),
    "update_user_role": (None, ("__admin__",)),
    "list_audit_log": (None, ("__admin__",)),
}

EXT_READ_ONLY_TOOLS: set[str] = {
    "list_council_submissions",
    "list_parcels",
    "list_faqs",
    "list_form_submissions",
    "list_users",
    "list_audit_log",
}


def action_value_text(value: object) -> str:
    """One argument as shown to the person confirming. It is never shortened."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def describe_action_values(args: dict) -> str:
    """List every argument of a proposed action, so the person confirming sees what will be written."""
    parts: list[str] = []
    for key, value in (args or {}).items():
        if value is None or value == "" or value == []:
            continue
        parts.append(f"{key.replace('_', ' ')}: {' '.join(action_value_text(value).split())}")
    return "; ".join(parts)


def describe_ext_action(name: str, args: dict) -> str | None:
    a = args or {}
    descriptions = {
        "delete_agenda_item": lambda: f"Delete agenda item #{a.get('item_id', '')} from agenda #{a.get('agenda_id', '')}",
        "merge_agenda_items": lambda: f"Merge item #{a.get('remove_item_id', '')} into item #{a.get('keep_item_id', '')} on agenda #{a.get('agenda_id', '')} ('{a.get('title', '')}')",
        "update_todo": lambda: f"Update backlog todo #{a.get('todo_id', '')}",
        "assign_todo_to_agenda": lambda: f"Assign todo #{a.get('todo_id', '')} to agenda #{a.get('agenda_id', '')}",
        "propose_agenda_item": lambda: f"Submit agenda proposal '{a.get('title', '')}'",
        "update_council_submission": lambda: f"Update agenda proposal #{a.get('submission_id', '')}" + (f" ('{a['title']}')" if a.get("title") else ""),
        "decide_council_submission": lambda: f"{str(a.get('decision', 'review')).capitalize()} council submission #{a.get('submission_id', '')}",
        "archive_item_to_records": lambda: f"Archive agenda #{a.get('agenda_id', '')} item #{a.get('item_id', '')} to Public Records",
        "update_inspection": lambda: f"Update inspection #{a.get('inspection_id', '')}" + (f" ({a['result']})" if a.get("result") else ""),
        "add_permit_fee": lambda: f"Add ${a.get('amount_dollars', '')} {a.get('entry_type', 'fee')} to permit {a.get('permit_number', '')}",
        "send_permit_message": lambda: f"Post message on permit {a.get('permit_number', '')}",
        "push_permit_to_agenda": lambda: f"Push permit {a.get('permit_number', '')} to agenda #{a.get('agenda_id', '')}",
        "create_parcel": lambda: f"Add parcel {a.get('parcel_id', '')} ({a.get('address', '')})",
        "update_contractor_license": lambda: f"Update contractor license {a.get('license_number') or '#' + str(a.get('contractor_id', ''))}",
        "create_compliance_program": lambda: f"Create {a.get('program_type', 'compliance')} program at {a.get('property_address', '')}",
        "record_compliance_inspection": lambda: f"Record {a.get('result', '')} inspection on compliance program #{a.get('program_id', '')}",
        "update_complaint": lambda: f"Update complaint {a.get('complaint_number', '')}",
        "update_work_order": lambda: f"Update work order {a.get('work_order_number', '')}",
        "update_foia_request": lambda: f"Update FOIA request {a.get('request_number', '')}",
        "update_public_record": lambda: f"Update public record #{a.get('doc_id', '')}",
        "create_code_chapter": lambda: f"Create code chapter {a.get('code_prefix', '')}: {a.get('title', '')}",
        "create_code_section": lambda: f"Create code section {a.get('section_number', '')}: {a.get('title', '')}",
        "update_code_section": lambda: f"Update code section {a.get('section_number') or '#' + str(a.get('section_id', ''))}",
        "update_calendar_event": lambda: f"Update calendar event #{a.get('event_id', '')}",
        "delete_calendar_event": lambda: f"Delete calendar event #{a.get('event_id', '')}",
        "decide_facility_reservation": lambda: f"Set reservation #{a.get('reservation_id', '')} to '{a.get('status', '')}'",
        "update_directory_entry": lambda: f"Update directory contact {a.get('name_match') or '#' + str(a.get('entry_id', ''))}",
        "update_faq": lambda: f"Update FAQ #{a.get('faq_id', '')}",
        "update_form": lambda: f"Update form {a.get('slug') or '#' + str(a.get('form_id', ''))}",
        "record_bill_payment": lambda: f"Record ${a.get('amount_paid', '')} payment on {a.get('reference_number', '')}",
        "update_bill": lambda: f"Update bill/citation {a.get('reference_number', '')}",
        "update_user_role": lambda: f"Update user '{a.get('username', '')}'",
    }
    fn = descriptions.get(name)
    return fn() if fn else None


