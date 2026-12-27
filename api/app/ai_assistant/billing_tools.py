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

"""Assistant tools for bills of every kind."""
from __future__ import annotations

from fastapi import HTTPException

from .. import registry
from ..db import pool
from ..money import format_cents
from ..payments.bill_kinds import find_bill_kind
from ..payments.bills import (
    BillPatchIn,
    apply_bill_payment,
    bill_ledger_route,
    bill_types_allowed_for,
    edit_bill,
)
from ..tool_call import ToolCall, ToolHandler, ToolResult
from ..tool_helpers import cents_arg, date_arg, sent_args, text_arg


def _module_refusal(bill_type: str) -> str | None:
    """Why the assistant leaves every bill of this type alone, or None."""
    kind = find_bill_kind(bill_type)
    if not kind:
        return f"The module for {bill_type} bills is not installed."
    if kind.module and not registry.is_module_enabled(kind.module):
        return f"The '{kind.module}' module is currently disabled."
    return None


def _bill_payment_refusal(user: dict, bill_type: str, ref: str) -> str | None:
    """Why this user may not record a payment on a bill of this type, or None."""
    refusal = _module_refusal(bill_type)
    if refusal:
        return refusal
    if bill_type not in bill_types_allowed_for(user):
        return f"Insufficient permissions to record payment on {bill_type} bill {ref}"
    return None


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
    pay_cents = cents_arg(args, "amount_paid")
    method = str(args.get("payment_method") or "check").strip().lower()
    valid_methods = ("cash", "check", "card", "ach", "stripe", "online", "money_order", "other")
    if method not in valid_methods:
        return {"ok": False, "error": f"Invalid payment_method '{method}'. Must be one of: {', '.join(valid_methods)}"}, None
    pref = str(args.get("payment_ref") or "").strip()
    notes = str(args.get("notes") or "").strip()
    try:
        done = apply_bill_payment(conn, existing["id"], pay_cents, method, pref, username, notes=notes)
    except HTTPException as exc:
        return {"ok": False, "error": str(exc.detail)}, None
    if not done:  # harmless: the bill was found above
        return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
    row = done[0]
    route = f"/app/{bill_ledger_route(row["bill_type"])}"
    return (
        {"ok": True, "bill_id": row["id"], "reference_number": row["reference_number"], "payment_status": row["payment_status"], "amount_paid": format_cents(row["amount_paid_cents"])},
        {"tool": name, "summary": f"Recorded {format_cents(pay_cents)} payment on {row['reference_number']} ({row['payer_name']})", "route": route},
    )


def update_bill(args: dict, user: dict) -> tuple[dict, dict | None]:
    ref = text_arg(args, "reference_number")
    with pool.connection() as conn:
        found = conn.execute("SELECT id, bill_type FROM municipal_bills WHERE reference_number = %s", (ref,)).fetchone()
    if not found:
        return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
    refusal = _module_refusal(found["bill_type"])
    if refusal:
        return {"ok": False, "error": refusal}, None
    fields = sent_args(args, "amount_due", "dispute_status", "notes")
    if "amount_due" in fields:
        cents_arg(fields, "amount_due")
    if text_arg(args, "due_date"):
        fields["due_date"] = date_arg(args, "due_date")
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    edit_bill(found["id"], BillPatchIn.model_validate(fields), user)
    return (
        {"ok": True, "bill_id": found["id"], "reference_number": ref},
        {"summary": f"Updated {ref}", "route": f"/app/{bill_ledger_route(found['bill_type'])}"},
    )


TOOLS: dict[str, ToolHandler] = {
    "record_bill_payment": _record_bill_payment,
}
