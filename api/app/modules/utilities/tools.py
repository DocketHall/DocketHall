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

import secrets
from decimal import Decimal

from fastapi import HTTPException

from ...tool_helpers import cents_arg, require_screen_limits
from ...civic_time import city_today
from ...field_errors import error_text
from ...module_parts import AssistantTool
from ...money import format_cents
from ...payments.bill_queries import insert_numbered_bill
from ...payments.bill_fields import check_due_date
from ...payments.bills import BillIn, due_date_text
from ...tool_call import ToolCall, ToolResult
from ...untrusted_text import wrap_untrusted
from .balances import carry_charge_forward
from .queries import search_statements


def _create_utility_bill(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    acct = str(args.get("account_number") or "").strip()
    pname = str(args.get("payer_name") or "").strip()
    addr = str(args.get("service_address") or "").strip()
    cents = cents_arg(args, "amount_due")
    try:
        due = due_date_text(str(args.get("due_date") or ""))
        check_due_date(due, city_today(conn))
    except HTTPException as exc:
        return {"ok": False, "error": error_text(exc)}, None
    desc = str(args.get("description") or "Quarterly Utility Bill").strip()
    require_screen_limits(BillIn, account_number=acct, payer_name=pname, service_address=addr, description=desc)
    year = city_today(conn).year
    row = insert_numbered_bill(conn, {
        "reference_number": f"UTL-{year}-{secrets.token_hex(6).upper()}",
        "bill_type": "utility",
        "account_number": acct,
        "payer_name": pname,
        "service_address": addr,
        "description": desc,
        "amount_due_cents": cents,
        "due_date": due,
        "created_by": username,
    }, lambda bill_id: f"UTL-{year}-{bill_id:04d}-{secrets.token_hex(4).upper()}")
    bid, ref = row["id"], row["reference_number"]
    if acct:
        # As for a bill entered by staff: the next statement must carry this charge forward.
        carry_charge_forward(conn, acct, Decimal(cents) / 100)
    return (
        {"ok": True, "bill_id": bid, "reference_number": ref, "payer_name": pname, "amount_due": format_cents(cents)},
        {"tool": name, "summary": f"Created utility bill {ref} ({format_cents(cents)}) for {pname}", "route": "/app/utilities-manage"},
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
                {"reference_number": r["reference_number"], "account_number": r["account_number"], "payer_name": wrap_untrusted(r["payer_name"]), "service_address": wrap_untrusted(r["service_address"]), "amount_due": format_cents(r["amount_due_cents"]), "due_date": r["due_date"], "payment_status": r["payment_status"]}
                for r in rows
            ],
        },
        None,
    )


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="create_utility_bill",
        description="Create a municipal utility bill (water/sewer/trash).",
        handler=_create_utility_bill,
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
