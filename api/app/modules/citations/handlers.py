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


"""What the assistant's tools for this module do. ``tools.py`` says who may use each."""
from __future__ import annotations

from ...values.dates import day_text
from ...values.money import format_cents
from ...payments.bills import BillIn, enter_bill
from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import cents_arg, text_arg
from ...text.untrusted_text import wrap_untrusted
from .queries import search_citations


def create_citation_tool(args: dict, user: dict) -> ToolResult:
    amount = format_cents(cents_arg(args, "amount_due"))
    texts = {k: text_arg(args, k) for k in ("payer_name", "service_address", "description", "due_date")}
    bill = enter_bill(BillIn.model_validate({"bill_type": "citation", "amount_due": amount, **texts}), user)
    ref, name, told = bill["reference_number"], bill["payer_name"], bill["told"]
    return (
        {"ok": True, "citation_id": bill["id"], "reference_number": ref, "payer_name": name, "amount_due": amount, "told": told},
        {"summary": f"Issued citation {ref} ({amount}) to {name}" + (f". {told}" if told else ""), "route": "/app/citations-manage"},
    )


def list_citations_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("payment_status") or "").strip().lower()
    rows = search_citations(conn, q, st_f, 20)
    return (
        {
            "ok": True,
            "citations": [
                {"reference_number": r["reference_number"], "payer_name": wrap_untrusted(r["payer_name"]), "service_address": wrap_untrusted(r["service_address"]), "description": wrap_untrusted((r["description"] or "")[:200]), "amount_due": format_cents(r["amount_due_cents"]), "due_date": day_text(r["due_date"]), "payment_status": r["payment_status"]}
                for r in rows
            ],
        },
        None,
    )
