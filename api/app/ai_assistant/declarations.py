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

"""AI Assistant model config, provider helpers, and Gemini tool declarations."""
from __future__ import annotations



from ..ai_tools_ext.declarations import (
    EXT_READ_ONLY_TOOLS,
    EXT_TOOL_ACCESS,
    EXT_TOOL_DECLARATIONS,
)


from .providers import (
    DEFAULT_DAILY_SPEND_LIMIT_USD,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_MUSE_MODEL,
    DEMO_DAILY_SPEND_LIMIT_USD,
    DEMO_GEMINI_MODEL,
    META_AI_API_URL,
    _ALLOWED_MODELS,
    _MODEL_RATES_PER_M,
    _call_gemini,
    _call_meta,
    _default_daily_limit_usd,
    _enforce_daily_budget,
    _ensure_ai_daily_usage_table,
    _estimate_call_cost_usd,
    _gemini_payload_to_openai,
    _get_today_usage,
    _is_muse_model,
    _load_external_search_urls,
    _load_gemini_config,
    _load_gemini_settings,
    _load_provider_keys,
    _lowercase_schema_types,
    _openai_response_to_gemini,
    _parse_daily_limit,
    _record_gemini_usage,
    _record_token_usage,
)


_TOOL_DECLARATIONS = [
    {
        "name": "create_agenda",
        "description": "Create a new meeting agenda (draft) in DocketHall.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Agenda title, e.g. 'Special Meeting' or 'Regular City Council Meeting'"},
                "body": {"type": "STRING", "description": "Governing body name, e.g. 'City Council', 'Planning Commission'. Defaults to 'City Council'."},
                "meeting_date": {"type": "STRING", "description": "ISO date YYYY-MM-DD (e.g. '2026-12-01')"},
                "meeting_time": {"type": "STRING", "description": "Time string, e.g. '6:00 PM'"},
            },
            "required": ["title", "meeting_date"],
        },
    },
    {
        "name": "add_agenda_item",
        "description": "Add an agenda item to an existing agenda by agenda_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Numeric ID of the target agenda"},
                "title": {"type": "STRING", "description": "Agenda item title"},
                "section_name": {"type": "STRING", "description": "Agenda section (e.g. 'New Business', 'Consent Agenda', 'Public Hearings')"},
                "description": {"type": "STRING", "description": "Optional summary/notes for the item"},
            },
            "required": ["agenda_id", "title"],
        },
    },
    {
        "name": "create_todo",
        "description": "Create an item in Agenda Todos & Item Backlog for future meetings.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Todo / backlog item title"},
                "due_date": {"type": "STRING", "description": "Optional due date YYYY-MM-DD"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "update_agenda_item",
        "description": "Update an existing item on an in-progress agenda (title, description, section, presenter, recommended_motion, fiscal_impact). Use get_agenda_details first to find item_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Existing agenda item ID from get_agenda_details"},
                "title": {"type": "STRING", "description": "Optional updated title"},
                "description": {"type": "STRING", "description": "Optional updated description / background"},
                "section_name": {"type": "STRING", "description": "Optional updated section"},
                "presenter": {"type": "STRING", "description": "Optional presenter"},
                "recommended_motion": {"type": "STRING", "description": "Optional recommended motion"},
                "fiscal_impact": {"type": "STRING", "description": "Optional fiscal impact"},
            },
            "required": ["agenda_id", "item_id"],
        },
    },
    {
        "name": "add_agenda_item_attachment",
        "description": "Attach a text document, memo, or code-research note to an agenda item (creates a downloadable text attachment on the item).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Optional agenda item ID (defaults to the latest item on the agenda)"},
                "title": {"type": "STRING", "description": "Attachment title (e.g. 'City Code Summary: Llamas')"},
                "content": {"type": "STRING", "description": "Full text content of the attachment"},
            },
            "required": ["agenda_id", "title", "content"],
        },
    },
    {
        "name": "create_notice",
        "description": "Create a NEW public notice, news item, bid, or job posting. Do not use to edit or publish an existing notice; use update_notice instead.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Notice title"},
                "category": {"type": "STRING", "description": "One of: 'Notice', 'News', 'Bid / RFP', 'Job Posting'"},
                "summary": {"type": "STRING", "description": "Short summary"},
                "body": {"type": "STRING", "description": "Full notice text"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "list_notices",
        "description": "List or search existing City Notices, News, Bids/RFPs, and Job Postings (including drafts).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "status": {"type": "STRING", "description": "Optional filter: 'all', 'draft', or 'published'"},
                "limit": {"type": "INTEGER", "description": "Max notices to return (default 10)"},
            },
        },
    },
    {
        "name": "update_notice",
        "description": "Update, publish, or unpublish an existing City Notice by notice_id or title_match.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "notice_id": {"type": "INTEGER", "description": "Numeric ID of the notice"},
                "title_match": {"type": "STRING", "description": "Exact current title if notice_id is unknown"},
                "title": {"type": "STRING", "description": "Updated title"},
                "category": {"type": "STRING", "description": "Updated category: 'Notice', 'News', 'Bid / RFP', or 'Job Posting'"},
                "summary": {"type": "STRING", "description": "Updated summary"},
                "body": {"type": "STRING", "description": "Updated body text"},
                "is_public": {"type": "BOOLEAN", "description": "Set true to publish or false to unpublish to draft"},
            },
        },
    },
    {
        "name": "create_blog_post",
        "description": "Create a NEW City Blog article (draft or published). Do not use to publish or edit an existing post; use list_blog_posts and update_blog_post instead.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Blog post title"},
                "summary": {"type": "STRING", "description": "Short excerpt"},
                "body": {"type": "STRING", "description": "Article body text"},
                "is_published": {"type": "BOOLEAN", "description": "Publish immediately (default false = draft)"},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "list_blog_posts",
        "description": "List or search existing City Blog posts (including drafts and published articles).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "status": {"type": "STRING", "description": "Optional filter: 'all', 'draft', or 'published'"},
                "limit": {"type": "INTEGER", "description": "Max posts to return (default 10)"},
            },
        },
    },
    {
        "name": "update_blog_post",
        "description": "Update, publish, or unpublish an existing City Blog post by post_id or title_match.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "post_id": {"type": "INTEGER", "description": "Numeric ID of the blog post"},
                "title_match": {"type": "STRING", "description": "Exact current title or slug if post_id is unknown"},
                "title": {"type": "STRING", "description": "Updated post title"},
                "summary": {"type": "STRING", "description": "Updated excerpt / lead-in"},
                "body": {"type": "STRING", "description": "Updated article body"},
                "is_published": {"type": "BOOLEAN", "description": "Set true to publish or false to revert to draft"},
            },
        },
    },
    {
        "name": "create_calendar_event",
        "description": "Add an event or meeting to the municipal calendar.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Event title"},
                "event_date": {"type": "STRING", "description": "Date YYYY-MM-DD"},
                "start_time": {"type": "STRING", "description": "Start time, e.g. '6:00 PM'"},
                "location": {"type": "STRING", "description": "Event location"},
                "description": {"type": "STRING", "description": "Event details"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["title", "event_date"],
        },
    },
    {
        "name": "update_urgent_alert",
        "description": "Enable, update, or clear the site-wide urgent alert banner on the public portal.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "enabled": {"type": "BOOLEAN", "description": "True to show the banner, False to hide it"},
                "message": {"type": "STRING", "description": "Banner message text"},
            },
            "required": ["enabled"],
        },
    },
    {
        "name": "list_agendas",
        "description": "List recent or upcoming agendas in DocketHall.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Max agendas to return (default 8)"},
            },
        },
    },
    {
        "name": "search_agendas",
        "description": (
            "Search municipal meeting agendas, agenda items, uploaded PDF agenda packets, and uploaded PDF minutes "
            "by keyword or phrase. Returns matching agendas with text excerpts."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Keywords or phrase to search for in agendas, packets, or minutes"},
                "limit": {"type": "INTEGER", "description": "Max matching agendas to return (default 6, max 15)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "finalize_agenda",
        "description": "Finalize and publish an agenda by agenda_id so it appears on the public portal.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Numeric ID of the agenda to finalize"},
            },
            "required": ["agenda_id"],
        },
    },
    {
        "name": "create_permit",
        "description": "Start a permit or land-use application. It is saved as a draft unless the applicant has accepted the application terms (e.g., Variance Application, Building Permit, Zoning Permit, Conditional Use Permit, Mechanical/Plumbing Permit, Small Craft Permit).",
        "parameters": {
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
    },
    {
        "name": "update_permit_status",
        "description": "Update the status of an existing permit by permit_number (e.g. PRM-2026-0001).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "status": {"type": "STRING", "description": "New status: submitted, in_review, approved, issued, denied, closed"},
                "notes": {"type": "STRING", "description": "Optional review notes"},
            },
            "required": ["permit_number", "status"],
        },
    },
    {
        "name": "schedule_inspection",
        "description": "Schedule an inspection for an existing permit by permit_number.",
        "parameters": {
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
    },
    {
        "name": "list_permits",
        "description": "List or search existing permits and variance applications.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by address, permit number, or type"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
    },
    {
        "name": "get_permit_details",
        "description": "Fetch full details, custom/planning fields, fee payment status, and attached documents for a specific permit or variance application.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number (e.g. 'PRM-2026-0001')"},
            },
            "required": ["permit_number"],
        },
    },
    {
        "name": "read_permit_document",
        "description": "Extract and read the text contents of uploaded PDF, Word (.docx), or plain-text documents attached to a permit (when enabled in Modules -> Ask City Hall (AI)).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number (e.g. 'PRM-2026-0001')"},
                "document_id": {"type": "INTEGER", "description": "Optional specific document ID from get_permit_details; if omitted, reads all active (non-superseded) attachments"},
            },
            "required": ["permit_number"],
        },
    },
    {
        "name": "list_complaints",
        "description": "List or search code-enforcement complaints by complaint number, property address, ordinance section, or description.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by complaint number, address, or keyword"},
                "status": {"type": "STRING", "description": "Optional status filter (e.g. 'submitted', 'investigating', 'resolved')"},
            },
        },
    },
    {
        "name": "get_complaint_details",
        "description": "Fetch full details, alleged conduct, ordinance section, investigation report, and non-confidential documents for a specific complaint (e.g. 'CMP-2026-0002').",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "complaint_number": {"type": "STRING", "description": "Complaint number (e.g. 'CMP-2026-0002')"},
            },
            "required": ["complaint_number"],
        },
    },
    {
        "name": "create_complaint",
        "description": "Log a code-enforcement or administrative complaint.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "property_address": {"type": "STRING", "description": "Subject property address"},
                "description": {"type": "STRING", "description": "Complaint / conduct description"},
                "ordinance_section": {"type": "STRING", "description": "Optional city code section (e.g. '605.020')"},
                "complainant_name": {"type": "STRING", "description": "Optional complainant name"},
                "is_anonymous": {"type": "BOOLEAN", "description": "True if anonymous"},
            },
            "required": ["description"],
        },
    },
    {
        "name": "create_work_order",
        "description": "Create a 311 / Public Works work order (e.g. pothole, streetlight, snowplow, tree, water leak).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "category": {"type": "STRING", "description": "Category (e.g. 'Pothole / Street', 'Snow / Ice', 'Tree / Parks', 'Water / Sewer', 'Streetlight')"},
                "location": {"type": "STRING", "description": "Street address or intersection"},
                "description": {"type": "STRING", "description": "Work order description"},
                "priority": {"type": "STRING", "description": "low, normal, high, or emergency"},
            },
            "required": ["location", "description"],
        },
    },
    {
        "name": "create_public_record",
        "description": "Add a document to the Public Records repository (Policy, Contract, Resolution, Ordinance, Agreement, Guide).",
        "parameters": {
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
    },
    {
        "name": "search_help",
        "description": "Search the DocketHall help guides for how to do something in the app. Use this for any 'how do I' question about using DocketHall.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "What the person wants to do, in a few words"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "search_records",
        "description": "Search Public Records / City Documents (policies, guides, ordinances, forms) by keyword and list their attached files.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keyword(s)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_record_file",
        "description": "Extract and read the text content of an attached file (PDF, DOCX, TXT, etc.) from Public Records using its file_id from search_records.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "file_id": {"type": "INTEGER", "description": "File ID returned by search_records"},
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "search_city_code",
        "description": "Search the Municipal City Code by keyword(s) or section number. Returns matching sections with their chapter, parent topic, and text. Always check the chapter/parent to ensure a section applies (e.g. don't cite Floodplain § 405 for general zoning unless floodplain is relevant), and cite the exact section_number returned.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Keyword(s) or section number (e.g. '605.020', 'dogs', 'fence')"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_city_code_section",
        "description": "Fetch the full text of a specific Municipal City Code section by section_number.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "section_number": {"type": "STRING", "description": "Exact section number (e.g. '605.020')"},
            },
            "required": ["section_number"],
        },
    },
    {
        "name": "search_portal_info",
        "description": "Search City Info Pages, FAQs, Public Notices, Blog Posts, and Forms for answers to resident or admin questions.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keyword(s)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "create_directory_entry",
        "description": "Add a staff member, department, or elected official to the City Directory.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "Full name or office name"},
                "title_role": {"type": "STRING", "description": "Title or role (e.g. 'City Clerk', 'Councilmember')"},
                "department": {"type": "STRING", "description": "Department"},
                "email": {"type": "STRING", "description": "Email address"},
                "phone": {"type": "STRING", "description": "Phone number"},
                "is_elected": {"type": "BOOLEAN", "description": "True for elected officials"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "create_faq",
        "description": "Add a Frequently Asked Question to the City Directory / FAQ section.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "question": {"type": "STRING", "description": "FAQ question"},
                "answer": {"type": "STRING", "description": "FAQ answer"},
                "category": {"type": "STRING", "description": "Category (e.g. 'General', 'Permits', 'Utilities')"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["question", "answer"],
        },
    },
    {
        "name": "create_page",
        "description": "Create a NEW custom City Information Page. Do not use to publish or edit an existing page; use list_pages and update_page instead.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Page title"},
                "summary": {"type": "STRING", "description": "Short summary"},
                "body": {"type": "STRING", "description": "Page content"},
                "is_public": {"type": "BOOLEAN", "description": "Only true when the user asked to make it public (default false = private draft)"},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "list_pages",
        "description": "List or search existing City Information Pages (including unpublished drafts).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "limit": {"type": "INTEGER", "description": "Max pages to return (default 10)"},
            },
        },
    },
    {
        "name": "update_page",
        "description": "Update, publish, or unpublish an existing City Information Page by page_id or title_match.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "page_id": {"type": "INTEGER", "description": "Numeric ID of the page"},
                "title_match": {"type": "STRING", "description": "Exact current title or slug if page_id is unknown"},
                "title": {"type": "STRING", "description": "Updated page title"},
                "summary": {"type": "STRING", "description": "Updated summary"},
                "body": {"type": "STRING", "description": "Updated page content"},
                "is_public": {"type": "BOOLEAN", "description": "Set true to publish or false to unpublish"},
            },
        },
    },
    {
        "name": "add_contractor_license",
        "description": "Add a contractor license record.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "business_name": {"type": "STRING", "description": "Contractor business name"},
                "license_number": {"type": "STRING", "description": "License number"},
                "license_type": {"type": "STRING", "description": "e.g. 'General Contractor', 'Plumbing', 'Mechanical', 'Electrical'"},
                "email": {"type": "STRING", "description": "Contact email"},
                "phone": {"type": "STRING", "description": "Contact phone"},
            },
            "required": ["business_name", "license_number"],
        },
    },
    {
        "name": "create_utility_bill",
        "description": "Create a municipal utility bill (water/sewer/trash).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "account_number": {"type": "STRING", "description": "Utility account number"},
                "payer_name": {"type": "STRING", "description": "Resident / customer name"},
                "service_address": {"type": "STRING", "description": "Service address"},
                "amount_due": {"type": "STRING", "description": "Amount due (e.g. '85.50')"},
                "due_date": {"type": "STRING", "description": "Due date YYYY-MM-DD"},
                "description": {"type": "STRING", "description": "Optional billing period description"},
            },
            "required": ["payer_name", "service_address", "amount_due"],
        },
    },
    {
        "name": "create_citation",
        "description": "Create a municipal code or parking citation.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "payer_name": {"type": "STRING", "description": "Respondent name"},
                "service_address": {"type": "STRING", "description": "Property or location"},
                "description": {"type": "STRING", "description": "Violation description"},
                "amount_due": {"type": "STRING", "description": "Fine amount (e.g. '100.00')"},
                "due_date": {"type": "STRING", "description": "Due date YYYY-MM-DD"},
            },
            "required": ["payer_name", "description", "amount_due"],
        },
    },
    {
        "name": "toggle_module",
        "description": "Enable or disable a DocketHall module (agendas, permits, codification, records, complaints, calendar, reservations, communications, licensing, citations, utilities).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "module_id": {"type": "STRING", "description": "Module ID"},
                "enabled": {"type": "BOOLEAN", "description": "True to enable, False to disable"},
            },
            "required": ["module_id", "enabled"],
        },
    },
    {
        "name": "update_branding",
        "description": "Update general city preferences (city title, default meeting time, meeting location, footer text).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "city_title": {"type": "STRING", "description": "City title"},
                "meeting_time": {"type": "STRING", "description": "Default meeting time"},
                "meeting_location": {"type": "STRING", "description": "Default meeting location"},
                "footer_text": {"type": "STRING", "description": "Footer contact/hours text"},
            },
        },
    },
    {
        "name": "get_agenda_details",
        "description": "Fetch full details and agenda items for a specific meeting agenda by agenda_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
            },
            "required": ["agenda_id"],
        },
    },
    {
        "name": "list_backlog_todos",
        "description": "List or search agenda backlog / todo items.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search keyword"},
                "status": {"type": "STRING", "description": "Optional status ('open' or 'done')"},
            },
        },
    },
    {
        "name": "list_inspections",
        "description": "List or search permit inspections by permit number or result.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Optional permit number filter"},
                "result": {"type": "STRING", "description": "Optional result filter ('scheduled', 'passed', 'failed')"},
            },
        },
    },
    {
        "name": "list_work_orders",
        "description": "List or search 311 / Public Works work orders.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by work order number, location, or description"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
    },
    {
        "name": "list_foia_requests",
        "description": "List or search Public Records / FOIA requests.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by request number, subject, or requester"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
    },
    {
        "name": "list_calendar_events",
        "description": "List or search upcoming municipal calendar events.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional keyword"},
                "from_date": {"type": "STRING", "description": "Optional start date YYYY-MM-DD"},
            },
        },
    },
    {
        "name": "search_directory",
        "description": "Search City Directory contacts (staff, departments, elected officials).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional name, role, or department"},
            },
        },
    },
    {
        "name": "list_forms",
        "description": "List or search published City Forms and Polls.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional keyword"},
            },
        },
    },
    {
        "name": "list_contractor_licenses",
        "description": "List or search licensed contractors.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional business name or license number"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
    },
    {
        "name": "list_utility_bills",
        "description": "List or search municipal utility billing statements.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional reference, account number, payer name, or address"},
                "payment_status": {"type": "STRING", "description": "Optional status ('unpaid', 'paid')"},
            },
        },
    },
    {
        "name": "list_citations",
        "description": "List or search municipal citations.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional reference number, payer name, or address"},
                "payment_status": {"type": "STRING", "description": "Optional status ('unpaid', 'paid')"},
            },
        },
    },
    {
        "name": "list_compliance_programs",
        "description": "List or search Rental & Fire Recurring Compliance Programs by property address, owner, parcel ID, certificate number, or program type.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional property address, owner name, parcel ID, or certificate number"},
                "program_type": {"type": "STRING", "description": "Optional program type (e.g. 'Rental Housing', 'Fire Inspection')"},
                "status": {"type": "STRING", "description": "Optional status ('active', 'inactive', 'suspended')"},
            },
        },
    },
    {
        "name": "list_facility_reservations",
        "description": "List or search municipal facility reservations by reservation number, facility name, event title, or requester.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search keyword"},
                "status": {"type": "STRING", "description": "Optional status ('pending', 'approved', 'denied', 'cancelled')"},
            },
        },
    },
    {
        "name": "list_facilities",
        "description": "List available reservable municipal facilities (parks, pavilions, halls) and their fees.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "create_facility",
        "description": "Add a new reservable municipal facility (only after the user confirms they want to create it).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "Facility name (e.g. 'Tighe-Schmitz Park Pavilion')"},
                "description": {"type": "STRING", "description": "Optional description"},
                "daily_fee": {"type": "STRING", "description": "Optional daily fee (e.g. '$50.00')"},
                "hourly_fee": {"type": "STRING", "description": "Optional hourly fee"},
                "capacity": {"type": "STRING", "description": "Optional capacity"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "create_facility_reservation",
        "description": "Create a municipal facility reservation request (e.g. park pavilion or hall booking).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "facility_name": {"type": "STRING", "description": "Exact facility name from list_facilities (e.g. 'Tighe-Schmitz Park Pavilion')"},
                "event_date": {"type": "STRING", "description": "Event date YYYY-MM-DD"},
                "event_title": {"type": "STRING", "description": "Event title or purpose (default 'Park Pavilion Reservation')"},
                "requester_name": {"type": "STRING", "description": "Requester name (defaults to current user)"},
                "start_time": {"type": "STRING", "description": "Optional start time (e.g. '3:00 PM')"},
                "end_time": {"type": "STRING", "description": "Optional end time (e.g. '5:00 PM')"},
                "requester_email": {"type": "STRING", "description": "Optional email"},
                "requester_phone": {"type": "STRING", "description": "Optional phone"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["facility_name", "event_date"],
        },
    },
    {
        "name": "search_external_website",
        "description": (
            "Search the configured external municipal website(s) for information not found in DocketHall "
            "(such as services, forms, contacts, or notices hosted on the city's main website)."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keywords or topic"},
                "site_url": {"type": "STRING", "description": "Optional specific configured website URL to search"},
            },
            "required": ["query"],
        },
    },
] + EXT_TOOL_DECLARATIONS


_TOOL_ACCESS: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "create_agenda": ("agendas", ("agendas.manage",)),
    "add_agenda_item": ("agendas", ("agendas.manage",)),
    "update_agenda_item": ("agendas", ("agendas.manage",)),
    "add_agenda_item_attachment": ("agendas", ("agendas.manage",)),
    "create_todo": ("agendas", ("agendas.manage",)),
    "list_agendas": ("agendas", ("agendas.manage", "agendas.view")),
    "finalize_agenda": ("agendas", ("agendas.manage",)),
    "create_notice": ("communications", ("notices.manage",)),
    "list_notices": ("communications", ("notices.manage",)),
    "update_notice": ("communications", ("notices.manage",)),
    "create_blog_post": ("communications", ("blog.manage",)),
    "list_blog_posts": ("communications", ("blog.manage",)),
    "update_blog_post": ("communications", ("blog.manage",)),
    "update_urgent_alert": ("communications", ("settings.manage",)),
    "create_directory_entry": ("communications", ("directory.manage",)),
    "create_faq": ("communications", ("directory.manage",)),
    "create_page": ("communications", ("pages.manage",)),
    "list_pages": ("communications", ("pages.manage",)),
    "update_page": ("communications", ("pages.manage",)),
    "search_portal_info": ("communications", ()),
    "create_calendar_event": ("calendar", ("calendar.manage",)),
    "create_permit": ("permits", ("permits.manage", "permits.submit")),
    "update_permit_status": ("permits", ("permits.manage",)),
    "schedule_inspection": ("permits", ("permits.manage",)),
    "list_permits": ("permits", ("permits.manage",)),
    "get_permit_details": ("permits", ("permits.manage",)),
    "read_permit_document": ("permits", ("permits.manage",)),
    "create_complaint": ("complaints", ("complaints.manage", "complaints.submit")),
    "list_complaints": ("complaints", ("complaints.manage", "complaints.log")),
    "get_complaint_details": ("complaints", ("complaints.manage", "complaints.log")),
    "create_work_order": ("complaints", ("complaints.manage",)),
    "create_public_record": ("records", ("records.manage",)),
    "search_records": ("records", ("records.manage", "records.view")),
    "read_record_file": ("records", ("records.manage", "records.view")),
    "search_agendas": ("agendas", ()),
    "search_city_code": ("codification", ()),
    "get_city_code_section": ("codification", ()),
    "add_contractor_license": ("licensing", ("licensing.manage",)),
    "create_utility_bill": ("utilities", ("utilities.manage",)),
    "create_citation": ("citations", ("citations.manage",)),
    "toggle_module": (None, ("__admin__",)),
    "update_branding": (None, ("__admin__",)),
    "get_agenda_details": ("agendas", ("agendas.manage", "agendas.view")),
    "list_backlog_todos": ("agendas", ("agendas.manage",)),
    "list_inspections": ("permits", ("permits.manage",)),
    "list_work_orders": ("complaints", ("complaints.manage",)),
    "list_foia_requests": ("records", ("records.manage", "records.view")),
    "list_calendar_events": ("calendar", ()),
    "search_directory": ("communications", ()),
    "list_forms": ("communications", ()),
    "list_contractor_licenses": ("licensing", ("licensing.manage",)),
    "list_utility_bills": ("utilities", ("utilities.manage",)),
    "list_citations": ("citations", ("citations.manage",)),
    "list_compliance_programs": ("licensing", ("licensing.manage",)),
    "list_facility_reservations": ("reservations", ("calendar.manage",)),
    "list_facilities": ("reservations", ()),
    "create_facility": ("reservations", ("calendar.manage",)),
    "create_facility_reservation": ("reservations", ("calendar.manage",)),
    "search_external_website": ("ai_assistant", ()),
    "search_help": (None, ()),
    **EXT_TOOL_ACCESS,
}


_PUBLIC_USER: dict = {"id": 0, "username": "public", "role": "public", "permissions": []}

_PUBLIC_TOOL_NAMES: frozenset[str] = frozenset({
    "search_help",
    "search_city_code",
    "get_city_code_section",
    "search_portal_info",
    "search_directory",
    "list_faqs",
    "list_calendar_events",
    "list_facilities",
    "list_forms",
    "list_agendas",
    "search_agendas",
    "get_agenda_details",
    "list_notices",
    "list_blog_posts",
    "list_pages",
    "search_records",
    "search_external_website",
})


__all__ = [
    "DEFAULT_DAILY_SPEND_LIMIT_USD",
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_MUSE_MODEL",
    "DEMO_DAILY_SPEND_LIMIT_USD",
    "DEMO_GEMINI_MODEL",
    "EXT_READ_ONLY_TOOLS",
    "EXT_TOOL_ACCESS",
    "EXT_TOOL_DECLARATIONS",
    "META_AI_API_URL",
    "_ALLOWED_MODELS",
    "_MODEL_RATES_PER_M",
    "_PUBLIC_TOOL_NAMES",
    "_PUBLIC_USER",
    "_TOOL_ACCESS",
    "_TOOL_DECLARATIONS",
    "_call_gemini",
    "_call_meta",
    "_default_daily_limit_usd",
    "_enforce_daily_budget",
    "_ensure_ai_daily_usage_table",
    "_estimate_call_cost_usd",
    "_gemini_payload_to_openai",
    "_get_today_usage",
    "_is_muse_model",
    "_load_external_search_urls",
    "_load_gemini_config",
    "_load_gemini_settings",
    "_load_provider_keys",
    "_lowercase_schema_types",
    "_openai_response_to_gemini",
    "_parse_daily_limit",
    "_record_gemini_usage",
    "_record_token_usage",
]
