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

"""Assistant tools for bills, citations and payments."""
from __future__ import annotations

import math
import secrets
from decimal import Decimal
from fastapi import HTTPException

from ..utility_balances import carry_charge_forward
from ..civic_time import city_today
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import registry
from ..auth import roles as auth_roles
from ..money import format_cents, read_cents
from ..payments.bill_queries import insert_numbered_bill
from ..payments.bills import BillIn, apply_bill_payment, bill_ledger_route, validate_optional_iso_date
from .tool_helpers import require_screen_limits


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


def _create_citation(call: ToolCall) -> ToolResult:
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
        return {"ok": False, "error": str(exc.detail)}, None
    require_screen_limits(BillIn, payer_name=pname, service_address=addr, description=desc)
    year = city_today(conn).year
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
        {"ok": True, "citation_id": cid, "reference_number": ref, "payer_name": pname, "amount_due": amt},
        {"tool": name, "summary": f"Issued citation {ref} (${amt}) to {pname}", "route": "/app/citations-manage"},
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


def _list_citations(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("payment_status") or "").strip().lower()
    like = f"%{q}%"
    rows = conn.execute(
        "SELECT reference_number, payer_name, service_address, description, amount_due_cents, due_date, payment_status "
        "FROM municipal_bills WHERE bill_type = 'citation' "
        "AND (%s = '' OR reference_number ILIKE %s OR payer_name ILIKE %s OR service_address ILIKE %s OR description ILIKE %s) "
        "AND (%s = '' OR LOWER(payment_status) = %s) ORDER BY id DESC LIMIT 20",
        (q, like, like, like, like, st_f, st_f),
    ).fetchall()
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


def _bill_payment_refusal(user: dict, bill_type: str, ref: str) -> str | None:
    """Why this user may not record a payment on a bill of this type, or None."""
    if bill_type == "utility" and not registry.is_module_enabled("utilities"):
        return "The 'utilities' module is currently disabled."
    if bill_type == "citation" and not registry.is_module_enabled("citations"):
        return "The 'citations' module is currently disabled."
    req_perm = "utilities.manage" if bill_type == "utility" else ("citations.manage" if bill_type == "citation" else "settings.manage")
    if not (auth_roles.has_permission(user, "settings.manage") or auth_roles.has_permission(user, req_perm)):
        return f"Insufficient permissions to record payment on {bill_type} bill {ref}"
    return None


def _payment_cents(value) -> int | str:
    """A typed payment amount in cents, or why it was refused."""
    raw_amt = str(value).strip().lstrip("$").replace(",", "")
    try:
        amt_val = float(raw_amt)
    except (TypeError, ValueError):
        return "Invalid amount_paid: must be a numeric amount"
    if not math.isfinite(amt_val) or amt_val <= 0 or amt_val > 1_000_000.0:
        return "amount_paid must be a finite value between $0.01 and $1,000,000"
    pay_cents = int(round(amt_val * 100))
    if pay_cents <= 0:
        return "amount_paid must be a finite value between $0.01 and $1,000,000"
    return pay_cents


def _record_bill_payment(call: ToolCall) -> ToolResult:
    conn, name, args, user, username = call.conn, call.name, call.args, call.user, call.username
    ref = str(args["reference_number"]).strip()
    existing = conn.execute(
        "SELECT id, bill_type FROM municipal_bills WHERE reference_number = %s",
        (ref,),
    ).fetchone()
    if not existing:
        return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
    refusal = _bill_payment_refusal(user, existing["bill_type"], ref)
    if refusal:
        return {"ok": False, "error": refusal}, None
    pay_cents = _payment_cents(args["amount_paid"])
    if isinstance(pay_cents, str):
        return {"ok": False, "error": pay_cents}, None
    amt = f"{pay_cents / 100:.2f}"
    method = str(args.get("payment_method") or "check").strip().lower()
    valid_methods = ("cash", "check", "card", "ach", "stripe", "online", "money_order", "other")
    if method not in valid_methods:
        return {"ok": False, "error": f"Invalid payment_method '{method}'. Must be one of: {', '.join(valid_methods)}"}, None
    pref = str(args.get("payment_ref") or "").strip()
    notes = str(args.get("notes") or "").strip()
    try:
        row = apply_bill_payment(conn, existing["id"], pay_cents, method, pref, username, notes=notes)
    except HTTPException as exc:
        return {"ok": False, "error": str(exc.detail)}, None
    if not row:
        return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
    route = f"/app/{bill_ledger_route(row["bill_type"])}"
    return (
        {"ok": True, "bill_id": row["id"], "reference_number": row["reference_number"], "payment_status": row["payment_status"], "amount_paid": format_cents(row["amount_paid_cents"])},
        {"tool": name, "summary": f"Recorded ${amt} payment on {row['reference_number']} ({row['payer_name']})", "route": route},
    )


TOOLS: dict[str, ToolHandler] = {
    "create_utility_bill": _create_utility_bill,
    "create_citation": _create_citation,
    "list_utility_bills": _list_utility_bills,
    "list_citations": _list_citations,
    "record_bill_payment": _record_bill_payment,
}
