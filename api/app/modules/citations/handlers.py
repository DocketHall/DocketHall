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

import math
import secrets

from fastapi import HTTPException

from ...civic_time import city_today
from ...field_errors import error_text
from ...money import format_cents, read_cents
from ...payments.bill_queries import insert_numbered_bill
from ...payments.bill_fields import check_new_citation
from ...payments.bills import BillIn, validate_optional_iso_date
from ...tool_call import ToolCall, ToolResult
from ...tool_helpers import require_screen_limits
from ...untrusted_text import wrap_untrusted
from .queries import search_citations


def create_citation_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    pname = str(args.get("payer_name") or "").strip()
    addr = str(args.get("service_address") or "").strip()
    desc = str(args.get("description") or "").strip()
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
        return {"ok": False, "error": error_text(exc)}, None
    require_screen_limits(BillIn, payer_name=pname, service_address=addr, description=desc)
    today = city_today(conn)
    try:
        check_new_citation(
            {"amount_due_cents": read_cents(amt), "description": desc, "payer_name": pname,
             "service_address": addr, "due_date": due},
            [], today,
        )
    except HTTPException as exc:
        return {"ok": False, "error": error_text(exc)}, None
    year = today.year
    row = insert_numbered_bill(conn, {
        "reference_number": f"CIT-{year}-{secrets.token_hex(6).upper()}",
        "bill_type": "citation",
        "payer_name": pname,
        "service_address": addr,
        "description": desc,
        "amount_due_cents": read_cents(amt),
        "due_date": due,
        "created_by": username,
    }, lambda bill_id: f"CIT-{year}-{bill_id:04d}-{secrets.token_hex(4).upper()}")
    cid, ref = row["id"], row["reference_number"]
    return (
        {"ok": True, "citation_id": cid, "reference_number": ref, "payer_name": pname, "amount_due": format_cents(read_cents(amt))},
        {"tool": name, "summary": f"Issued citation {ref} (${amt}) to {pname}", "route": "/app/citations-manage"},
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
                {"reference_number": r["reference_number"], "payer_name": wrap_untrusted(r["payer_name"]), "service_address": wrap_untrusted(r["service_address"]), "description": wrap_untrusted((r["description"] or "")[:200]), "amount_due": format_cents(r["amount_due_cents"]), "due_date": r["due_date"], "payment_status": r["payment_status"]}
                for r in rows
            ],
        },
        None,
    )
