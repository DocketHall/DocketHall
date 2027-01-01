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

from ...registry.module_parts import AssistantTool
from ...registry.tool_helpers import rest_action
from . import handlers

TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="list_complaints",
        description="List or search code-enforcement complaints by complaint number, property address, ordinance section, or description.",
        handler=handlers.list_complaints_tool,
        permissions=("complaints.manage", "complaints.log"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by complaint number, address, or keyword"},
                "status": {"type": "STRING", "description": "Optional status filter (e.g. 'submitted', 'investigating', 'resolved')"},
            },
        },
        changes_data=False,
    ),
    AssistantTool(
        name="get_complaint_details",
        description="Fetch full details, alleged conduct, ordinance section, investigation report, and non-confidential documents for a specific complaint (e.g. 'CMP-2026-0002').",
        handler=handlers.get_complaint_details_tool,
        permissions=("complaints.manage", "complaints.log"),
        parameters={
            "type": "OBJECT",
            "properties": {
                "complaint_number": {"type": "STRING", "description": "Complaint number (e.g. 'CMP-2026-0002')"},
            },
            "required": ["complaint_number"],
        },
        changes_data=False,
    ),
    AssistantTool(
        name="create_complaint",
        description="Log a code-enforcement or administrative complaint.",
        action=rest_action("create_complaint", handlers.create_complaint_tool),
        permissions=("complaints.manage", "complaints.submit"),
        parameters={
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
        open_in_demo=True,
        title=lambda a: f"Log code-enforcement complaint at {a.get('property_address', '')}",
        complete=handlers.anonymous_without_a_name,
    ),
    AssistantTool(
        name="create_work_order",
        description="Create a 311 / Public Works work order (e.g. pothole, streetlight, snowplow, tree, water leak).",
        action=rest_action("create_work_order", handlers.create_work_order_tool),
        permissions=("complaints.work_orders",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "category": {"type": "STRING", "description": "Category (e.g. 'Pothole / Street', 'Snow / Ice', 'Tree / Parks', 'Water / Sewer', 'Streetlight')"},
                "location": {"type": "STRING", "description": "Street address or intersection"},
                "description": {"type": "STRING", "description": "Work order description"},
                "priority": {"type": "STRING", "description": "low, normal, high, or emergency"},
            },
            "required": ["location", "description"],
        },
        features=("work_orders",),
        open_in_demo=True,
        title=lambda a: f"Create 311 work order ({a.get('category', 'Public Works')}) at {a.get('location', '')}",
        defaults={"category": "Pothole / Street", "priority": "normal"},
    ),
    AssistantTool(
        name="list_work_orders",
        description="List or search 311 / Public Works work orders.",
        handler=handlers.list_work_orders_tool,
        permissions=("complaints.work_orders",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by work order number, location, or description"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
        changes_data=False,
        features=("work_orders",),
    ),
    AssistantTool(
        name="update_complaint",
        description="Update a code-enforcement complaint (status, assigned_to, enforcement_stage, investigation_report, final_resolution).",
        action=rest_action("update_complaint", handlers.update_complaint_tool),
        permissions=("complaints.manage",),
        parameters={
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
        open_in_demo=True,
        title=lambda a: f"Update complaint {a.get('complaint_number', '')}",
    ),
    AssistantTool(
        name="update_work_order",
        description="Update a 311 / Public Works work order (status, priority, assigned_crew, completion_notes).",
        action=rest_action("update_work_order", handlers.update_work_order_tool),
        permissions=("complaints.work_orders",),
        parameters={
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
        features=("work_orders",),
        open_in_demo=True,
        title=lambda a: f"Update work order {a.get('work_order_number', '')}",
    ),
]
