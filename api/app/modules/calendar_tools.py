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

from ..ai_assistant import calendar_tools
from ..module_parts import AssistantTool


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="create_calendar_event",
        description="Add an event or meeting to the municipal calendar.",
        handler=calendar_tools.TOOLS["create_calendar_event"],
        permissions=("calendar.manage",),
        parameters={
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
        title=lambda a: f"Create calendar event '{a.get('title', '')}' on {a.get('event_date', '')}",
    ),
    AssistantTool(
        name="list_calendar_events",
        description="List or search upcoming municipal calendar events.",
        handler=calendar_tools.TOOLS["list_calendar_events"],
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional keyword"},
                "from_date": {"type": "STRING", "description": "Optional start date YYYY-MM-DD"},
            },
        },
        changes_data=False,
        public=True,
        public_card="calendar",
    ),
    AssistantTool(
        name="update_calendar_event",
        description="Update an existing municipal calendar event by event_id.",
        handler=calendar_tools.TOOLS["update_calendar_event"],
        permissions=("calendar.manage",),
        parameters={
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
        title=lambda a: f"Update calendar event #{a.get('event_id', '')}",
    ),
    AssistantTool(
        name="delete_calendar_event",
        description="Delete a municipal calendar event by event_id.",
        handler=calendar_tools.TOOLS["delete_calendar_event"],
        permissions=("calendar.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "event_id": {"type": "INTEGER", "description": "Calendar event ID"},
            },
            "required": ["event_id"],
        },
        title=lambda a: f"Delete calendar event #{a.get('event_id', '')}",
    ),
]
