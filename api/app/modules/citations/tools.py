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
        name="create_citation",
        description="Create a municipal code or parking citation.",
        action=rest_action("create_citation", handlers.create_citation_tool),
        permissions=("citations.manage",),
        parameters={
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
        open_in_demo=True,
        title=lambda a: f"Issue municipal citation (${a.get('amount_due', '')}) to {a.get('payer_name', '')}",
    ),
    AssistantTool(
        name="list_citations",
        description="List or search municipal citations.",
        handler=handlers.list_citations_tool,
        permissions=("citations.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional reference number, payer name, or address"},
                "payment_status": {"type": "STRING", "description": "Optional status ('unpaid', 'paid')"},
            },
        },
        changes_data=False,
    ),
]
