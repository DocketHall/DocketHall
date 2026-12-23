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


"""What the assistant can do with this module. The work is in ``ai_assistant/``."""

from ..ai_assistant import agenda_tools, records_tools
from ..ai_assistant.rest_actions import rest_action
from ..module_parts import AssistantTool


def _create_todo_title(a: dict) -> str:
    due = f" (due {a['due_date']})" if a.get("due_date") else ""
    return f"Add backlog todo '{a.get('title', '')}'{due}"


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="create_agenda",
        description="Create a new meeting agenda (draft) in DocketHall.",
        handler=agenda_tools.TOOLS["create_agenda"],
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Agenda title, e.g. 'Special Meeting' or 'Regular City Council Meeting'"},
                "body": {"type": "STRING", "description": "Governing body name, e.g. 'City Council', 'Planning Commission'. Defaults to 'City Council'."},
                "meeting_date": {"type": "STRING", "description": "ISO date YYYY-MM-DD (e.g. '2026-12-01')"},
                "meeting_time": {"type": "STRING", "description": "Time string, e.g. '6:00 PM'"},
            },
            "required": ["title", "meeting_date"],
        },
        open_in_demo=True,
        title=lambda a: f"Create agenda '{a.get('title') or 'Meeting Agenda'}' on {a.get('meeting_date', '')} at {a.get('meeting_time') or '6:30 PM'}",
    ),
    AssistantTool(
        name="add_agenda_item",
        description="Add an agenda item to an existing agenda by agenda_id.",
        handler=agenda_tools.TOOLS["add_agenda_item"],
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Numeric ID of the target agenda"},
                "title": {"type": "STRING", "description": "Agenda item title"},
                "section_name": {"type": "STRING", "description": "Agenda section (e.g. 'New Business', 'Consent Agenda', 'Public Hearings')"},
                "description": {"type": "STRING", "description": "Optional summary/notes for the item"},
            },
            "required": ["agenda_id", "title"],
        },
        open_in_demo=True,
        title=lambda a: f"Add agenda item '{a.get('title', '')}' to agenda #{a.get('agenda_id', '')} ({a.get('section_name') or 'New Business'})",
    ),
    AssistantTool(
        name="create_todo",
        description="Create an item in Agenda Todos & Item Backlog for future meetings.",
        handler=agenda_tools.TOOLS["create_todo"],
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Todo / backlog item title"},
                "due_date": {"type": "STRING", "description": "Optional due date YYYY-MM-DD"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["title"],
        },
        features=("backlog",),
        open_in_demo=True,
        title=_create_todo_title,
    ),
    AssistantTool(
        name="update_agenda_item",
        description="Update an existing item on an in-progress agenda (title, description, section, presenter, recommended_motion, fiscal_impact). Use get_agenda_details first to find item_id.",
        handler=agenda_tools.TOOLS["update_agenda_item"],
        permissions=("agendas.manage",),
        parameters={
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
        open_in_demo=True,
        title=lambda a: f"Update agenda item #{a.get('item_id', '')} on agenda #{a.get('agenda_id', '')}" + (f" ('{a['title']}')" if a.get("title") else ""),
    ),
    AssistantTool(
        name="add_agenda_item_attachment",
        description="Attach a text document, memo, or code-research note to an agenda item (creates a downloadable text attachment on the item).",
        action=agenda_tools.add_agenda_item_attachment_tool,
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Optional agenda item ID (defaults to the latest item on the agenda)"},
                "title": {"type": "STRING", "description": "Attachment title (e.g. 'City Code Summary: Llamas')"},
                "content": {"type": "STRING", "description": "Full text content of the attachment"},
            },
            "required": ["agenda_id", "title", "content"],
        },
        title=lambda a: f"Attach '{a.get('title', '')}' to agenda #{a.get('agenda_id', '')}",
    ),
    AssistantTool(
        name="list_agendas",
        description="List recent or upcoming agendas in DocketHall.",
        handler=agenda_tools.TOOLS["list_agendas"],
        permissions=("agendas.manage", "agendas.view"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Max agendas to return (default 8)"},
            },
        },
        changes_data=False,
        public=True,
        public_card="agendas",
    ),
    AssistantTool(
        name="search_agendas",
        description="Search municipal meeting agendas, agenda items, uploaded PDF agenda packets, and uploaded PDF minutes "
                    "by keyword or phrase. Returns matching agendas with text excerpts.",
        handler=agenda_tools.TOOLS["search_agendas"],
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Keywords or phrase to search for in agendas, packets, or minutes"},
                "limit": {"type": "INTEGER", "description": "Max matching agendas to return (default 6, max 15)"},
            },
            "required": ["query"],
        },
        changes_data=False,
        public=True,
        public_card="agendas",
    ),
    AssistantTool(
        name="finalize_agenda",
        description="Finalize and publish an agenda by agenda_id so it appears on the public portal.",
        action=rest_action("finalize_agenda"),
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Numeric ID of the agenda to finalize"},
            },
            "required": ["agenda_id"],
        },
        open_in_demo=True,
        title=lambda a: f"Finalize agenda #{a.get('agenda_id', '')}",
    ),
    AssistantTool(
        name="get_agenda_details",
        description="Fetch full details and agenda items for a specific meeting agenda by agenda_id.",
        handler=agenda_tools.TOOLS["get_agenda_details"],
        permissions=("agendas.manage", "agendas.view"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
            },
            "required": ["agenda_id"],
        },
        changes_data=False,
        public=True,
        public_card="agendas",
    ),
    AssistantTool(
        name="list_backlog_todos",
        description="List or search agenda backlog / todo items.",
        handler=agenda_tools.TOOLS["list_backlog_todos"],
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search keyword"},
                "status": {"type": "STRING", "description": "Optional status ('open' or 'done')"},
            },
        },
        changes_data=False,
        features=("backlog",),
    ),
    AssistantTool(
        name="delete_agenda_item",
        description="Remove an item from an in-progress agenda by agenda_id and item_id.",
        action=agenda_tools.delete_agenda_item_tool,
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Agenda item ID"},
            },
            "required": ["agenda_id", "item_id"],
        },
        title=lambda a: f"Delete agenda item #{a.get('item_id', '')} from agenda #{a.get('agenda_id', '')}",
    ),
    AssistantTool(
        name="merge_agenda_items",
        description="Merge two items on an in-progress agenda into a single item: updates keep_item_id with the combined content, moves any attachments, and deletes remove_item_id.",
        handler=agenda_tools.TOOLS["merge_agenda_items"],
        permissions=("agendas.manage",),
        parameters={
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
        title=lambda a: f"Merge item #{a.get('remove_item_id', '')} into item #{a.get('keep_item_id', '')} on agenda #{a.get('agenda_id', '')} ('{a.get('title', '')}')",
    ),
    AssistantTool(
        name="update_todo",
        description="Update an agenda backlog todo item (title, todo_status, assigned_to, due_date, notes).",
        handler=agenda_tools.TOOLS["update_todo"],
        permissions=("agendas.manage",),
        parameters={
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
        features=("backlog",),
        open_in_demo=True,
        title=lambda a: f"Update backlog todo #{a.get('todo_id', '')}",
    ),
    AssistantTool(
        name="assign_todo_to_agenda",
        description="Assign a backlog todo item onto a specific agenda.",
        action=rest_action("assign_todo_to_agenda"),
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "todo_id": {"type": "INTEGER", "description": "Backlog todo item ID"},
                "agenda_id": {"type": "INTEGER", "description": "Target agenda ID"},
                "section_name": {"type": "STRING", "description": "Agenda section (default 'New Business')"},
            },
            "required": ["todo_id", "agenda_id"],
        },
        features=("backlog",),
        open_in_demo=True,
        title=lambda a: f"Assign todo #{a.get('todo_id', '')} to agenda #{a.get('agenda_id', '')}",
    ),
    AssistantTool(
        name="list_council_submissions",
        description="List council/staff agenda item submissions (pending, accepted, or declined).",
        handler=agenda_tools.TOOLS["list_council_submissions"],
        features=("council_submissions",),
        permissions=("agendas.manage", "agendas.submit"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "status": {"type": "STRING", "description": "Optional status filter: 'pending', 'accepted', or 'declined'"},
                "limit": {"type": "INTEGER", "description": "Max items (default 12)"},
            },
        },
        changes_data=False,
    ),
    AssistantTool(
        name="propose_agenda_item",
        description="Submit a NEW agenda item proposal (council submission) for clerk/staff review. To revise an existing pending proposal, use update_council_submission instead.",
        handler=agenda_tools.TOOLS["propose_agenda_item"],
        features=("council_submissions",),
        permissions=("agendas.submit", "agendas.manage"),
        parameters={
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
        open_in_demo=True,
        title=lambda a: f"Submit agenda proposal '{a.get('title', '')}'",
    ),
    AssistantTool(
        name="update_council_submission",
        description="Revise or update an existing pending agenda item proposal (council submission) in place instead of creating a duplicate.",
        handler=agenda_tools.TOOLS["update_council_submission"],
        features=("council_submissions",),
        permissions=("agendas.submit", "agendas.manage"),
        parameters={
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
        open_in_demo=True,
        title=lambda a: f"Update agenda proposal #{a.get('submission_id', '')}" + (f" ('{a['title']}')" if a.get("title") else ""),
    ),
    AssistantTool(
        name="decide_council_submission",
        description="Accept a council submission onto an agenda or decline it.",
        action=rest_action("decide_council_submission"),
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "submission_id": {"type": "INTEGER", "description": "Submission ID"},
                "decision": {"type": "STRING", "description": "'accept' or 'decline'"},
                "agenda_id": {"type": "INTEGER", "description": "Required when decision is 'accept'"},
                "review_note": {"type": "STRING", "description": "Optional review note"},
            },
            "required": ["submission_id", "decision"],
        },
        open_in_demo=True,
        title=lambda a: f"{str(a.get('decision', 'review')).capitalize()} council submission #{a.get('submission_id', '')}",
    ),
    AssistantTool(
        name="archive_item_to_records",
        description="Archive an agenda item (and its attachments) into the Public Records repository.",
        handler=records_tools.TOOLS["archive_item_to_records"],
        permissions=("agendas.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Agenda item ID"},
                "category": {"type": "STRING", "description": "Record category (e.g. 'Resolution', 'Ordinance', 'Minutes')"},
                "is_public": {"type": "BOOLEAN", "description": "Whether the archived record should be publicly visible (defaults to false; requires finalized agenda if true)"},
            },
            "required": ["agenda_id", "item_id"],
        },
        also_needs=("records", "records.manage"),
        title=lambda a: f"Archive agenda #{a.get('agenda_id', '')} item #{a.get('item_id', '')} to Public Records",
    ),
]
