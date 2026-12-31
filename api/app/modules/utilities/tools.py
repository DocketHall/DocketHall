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


"""What the assistant can do with this module."""

from ...values.dates import day_text
from ...registry.tool_helpers import cents_arg, rest_action, text_arg
from ...registry.module_parts import AssistantTool
from ...values.money import format_cents
from ...payments.bills import BillIn, enter_bill
from ...registry.tool_call import ToolCall, ToolResult
from ...text.untrusted_text import wrap_untrusted
from .queries import search_statements


def _create_utility_bill(args: dict, user: dict) -> ToolResult:
    amount = format_cents(cents_arg(args, "amount_due"))
    texts = {k: text_arg(args, k) for k in ("account_number", "payer_name", "service_address", "description", "due_date")}
    bill = enter_bill(BillIn.model_validate({"bill_type": "utility", "amount_due": amount, **texts}), user)
    ref, name = bill["reference_number"], bill["payer_name"]
    return (
        {"ok": True, "bill_id": bill["id"], "reference_number": ref, "payer_name": name, "amount_due": amount},
        {"summary": f"Created utility bill {ref} ({amount}) for {name}", "route": "/app/utilities-manage"},
    )


def _list_utility_bills(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("payment_status") or "").strip().lower()
    rows = search_statements(conn, q, st_f, 20)
    return (
        {
            "ok": True,
            "utility_bills": [
                {"reference_number": r["reference_number"], "account_number": r["account_number"], "payer_name": wrap_untrusted(r["payer_name"]), "service_address": wrap_untrusted(r["service_address"]), "amount_due": format_cents(r["amount_due_cents"]), "due_date": day_text(r["due_date"]), "payment_status": r["payment_status"]}
                for r in rows
            ],
        },
        None,
    )


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="create_utility_bill",
        description="Create a municipal utility bill (water/sewer/trash).",
        action=rest_action("create_utility_bill", _create_utility_bill),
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
        defaults={"description": "Quarterly Utility Bill"},
    ),
    AssistantTool(
        name="list_utility_bills",
        description="List or search municipal utility billing statements.",
        handler=_list_utility_bills,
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
