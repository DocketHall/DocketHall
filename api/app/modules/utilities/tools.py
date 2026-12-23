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

import math
import secrets
from decimal import Decimal

from fastapi import HTTPException

from ...tool_helpers import require_screen_limits
from ...civic_time import city_today
from ...module_parts import AssistantTool
from ...money import format_cents, read_cents
from ...payments.bill_queries import insert_numbered_bill
from ...payments.bills import BillIn, validate_optional_iso_date
from ...tool_call import ToolCall, ToolResult
from ...untrusted_text import wrap_untrusted
from .balances import carry_charge_forward


def _create_utility_bill(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    acct = str(args.get("account_number") or "").strip()
    pname = str(args.get("payer_name") or "").strip()
    addr = str(args.get("service_address") or "").strip()
    raw_amt = str(args.get("amount_due") or "").strip().lstrip("$").replace(",", "")
    try:
        amt_val = float(raw_amt)
    except (TypeError, ValueError):
        return {"ok": False, "error": "amount_due must be a valid positive dollar amount"}, None
    if not math.isfinite(amt_val) or amt_val <= 0.0 or amt_val > 1_000_000.0:
        return {"ok": False, "error": "amount_due must be a finite value between $0.01 and $1,000,000"}, None
    amt = f"{amt_val:.2f}"
    try:
        due = validate_optional_iso_date(str(args.get("due_date") or ""))
    except HTTPException as exc:
        return {"ok": False, "error": str(exc.detail)}, None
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
        "amount_due_cents": read_cents(amt),
        "due_date": due,
        "created_by": username,
    }, lambda bill_id: f"UTL-{year}-{bill_id:04d}-{secrets.token_hex(4).upper()}")
    bid, ref = row["id"], row["reference_number"]
    if acct:
        # As for a bill entered by staff: the next statement must carry this charge forward.
        carry_charge_forward(conn, acct, Decimal(amt))
    return (
        {"ok": True, "bill_id": bid, "reference_number": ref, "payer_name": pname, "amount_due": amt},
        {"tool": name, "summary": f"Created utility bill {ref} (${amt}) for {pname}", "route": "/app/utilities-manage"},
    )


def _list_utility_bills(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("payment_status") or "").strip().lower()
    like = f"%{q}%"
    rows = conn.execute(
        "SELECT reference_number, account_number, payer_name, service_address, amount_due_cents, due_date, payment_status "
        "FROM municipal_bills WHERE bill_type = 'utility' "
        "AND (%s = '' OR reference_number ILIKE %s OR account_number ILIKE %s OR payer_name ILIKE %s OR service_address ILIKE %s) "
        "AND (%s = '' OR LOWER(payment_status) = %s) ORDER BY id DESC LIMIT 20",
        (q, like, like, like, like, st_f, st_f),
    ).fetchall()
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
