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


"""Assistant tools that belong to no module: help, users, settings and bills of every kind."""

from ..docs import search_guides
from ..module_parts import AssistantTool
from ..tool_call import ToolResult
from ..tool_helpers import rest_action
from . import admin_tools, billing_tools


def _search_help(args: dict, user: dict) -> ToolResult:
    return {"ok": True, "guides": search_guides(user, str(args.get("query") or ""))}, None


# Who handles at least one type of bill. Each tool then checks the type.
_ANY_BILL = ("billing.manage", "utilities.manage", "citations.manage", "licensing.manage")

SHARED_TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="search_help",
        description="Search the DocketHall help guides for how to do something in the app. Use this for any 'how do I' question about using DocketHall.",
        action=_search_help,
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "What the person wants to do, in a few words"},
            },
            "required": ["query"],
        },
        changes_data=False,
        public=True,
    ),
    AssistantTool(
        name="toggle_module",
        description="Enable or disable a DocketHall module (agendas, permits, codification, records, complaints, calendar, reservations, communications, licensing, citations, utilities).",
        handler=admin_tools.TOOLS["toggle_module"],
        permissions=(),
        admin_only=True,
        parameters={
            "type": "OBJECT",
            "properties": {
                "module_id": {"type": "STRING", "description": "Module ID"},
                "enabled": {"type": "BOOLEAN", "description": "True to enable, False to disable"},
            },
            "required": ["module_id", "enabled"],
        },
        title=lambda a: f"{'Enable' if a.get('enabled', True) else 'Disable'} module '{a.get('module_id', '')}'",
        defaults={"enabled": True},
        records_own_audit=True,
    ),
    AssistantTool(
        name="update_branding",
        description="Update general city preferences (city title, default meeting time, meeting location, footer text).",
        handler=admin_tools.TOOLS["update_branding"],
        permissions=(),
        admin_only=True,
        parameters={
            "type": "OBJECT",
            "properties": {
                "city_title": {"type": "STRING", "description": "City title"},
                "meeting_time": {"type": "STRING", "description": "Default meeting time"},
                "meeting_location": {"type": "STRING", "description": "Default meeting location"},
                "footer_text": {"type": "STRING", "description": "Footer contact/hours text"},
            },
        },
        title=lambda _a: "Update city preferences / branding",
        audience=lambda _a: "Public: shown across the site.",
    ),
    AssistantTool(
        name="record_bill_payment",
        description="Record an offline/check/cash/card payment on a utility bill, citation, license fee or other bill.",
        handler=billing_tools.TOOLS["record_bill_payment"],
        permissions=_ANY_BILL,
        parameters={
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
        open_in_demo=True,
        title=lambda a: f"Record ${a.get('amount_paid', '')} payment on {a.get('reference_number', '')}",
        defaults={"payment_method": "check"},
        records_own_audit=True,
    ),
    AssistantTool(
        name="update_bill",
        description="Update a utility bill, citation, license fee or other bill (amount_due, due_date, dispute_status, notes).",
        action=rest_action("update_bill", billing_tools.update_bill),
        permissions=_ANY_BILL,
        parameters={
            "type": "OBJECT",
            "properties": {
                "reference_number": {"type": "STRING", "description": "Bill or citation reference number"},
                "amount_due": {"type": "STRING", "description": "Updated amount due"},
                "due_date": {"type": "STRING", "description": "Updated due date YYYY-MM-DD"},
                "dispute_status": {"type": "STRING", "description": "Dispute status: 'none', 'contested', 'upheld', 'dismissed', or 'waived'"},
                "notes": {"type": "STRING", "description": "Updated notes"},
            },
            "required": ["reference_number"],
        },
        open_in_demo=True,
        title=lambda a: f"Update bill/citation {a.get('reference_number', '')}",
    ),
    AssistantTool(
        name="list_users",
        description="List DocketHall user accounts (admin only).",
        handler=admin_tools.TOOLS["list_users"],
        permissions=(),
        admin_only=True,
        parameters={
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Max users (default 25)"},
            },
        },
        changes_data=False,
    ),
    AssistantTool(
        name="update_user_role",
        description="Update a user's role or active status (admin only).",
        handler=admin_tools.TOOLS["update_user_role"],
        permissions=(),
        admin_only=True,
        parameters={
            "type": "OBJECT",
            "properties": {
                "username": {"type": "STRING", "description": "Username to update"},
                "role": {"type": "STRING", "description": "Role: 'admin', 'admin_staff', 'read_only', or 'applicant'"},
                "is_active": {"type": "BOOLEAN", "description": "True to enable, False to disable"},
            },
            "required": ["username"],
        },
        title=lambda a: f"Update user '{a.get('username', '')}'",
        records_own_audit=True,
    ),
    AssistantTool(
        name="list_action_items",
        description=(
            "Count and list the person's own pending action items: what waits for them, as on the Action Items page and in "
            "the header. Use this, and not other lists, for how many action items there are and what needs attention."
        ),
        handler=admin_tools.TOOLS["list_action_items"],
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Most items to list, 25 unless given, at most 50. The count is always whole."},
            },
        },
        changes_data=False,
    ),
    AssistantTool(
        name="list_audit_log",
        description="View recent entries from the DocketHall admin audit log.",
        handler=admin_tools.TOOLS["list_audit_log"],
        permissions=(),
        admin_only=True,
        parameters={
            "type": "OBJECT",
            "properties": {
                "action_filter": {"type": "STRING", "description": "Optional action keyword filter"},
                "limit": {"type": "INTEGER", "description": "Max entries (default 20)"},
            },
        },
        changes_data=False,
    ),
]
