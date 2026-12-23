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

from ..ai_assistant import billing_tools
from ..module_parts import AssistantTool


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="create_utility_bill",
        description="Create a municipal utility bill (water/sewer/trash).",
        handler=billing_tools.TOOLS["create_utility_bill"],
        permissions=("utilities.manage",),
        parameters={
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
        open_in_demo=True,
        title=lambda a: f"Create utility bill (${a.get('amount_due', '')}) for {a.get('payer_name', '')}",
    ),
    AssistantTool(
        name="list_utility_bills",
        description="List or search municipal utility billing statements.",
        handler=billing_tools.TOOLS["list_utility_bills"],
        permissions=("utilities.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional reference, account number, payer name, or address"},
                "payment_status": {"type": "STRING", "description": "Optional status ('unpaid', 'paid')"},
            },
        },
        changes_data=False,
    ),
]
