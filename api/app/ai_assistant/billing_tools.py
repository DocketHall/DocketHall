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

from .. import registry
from ..db import pool
from ..values.money import format_cents
from ..payments.bill_kinds import find_bill_kind
from ..payments.bills import (
    BillPatchIn,
    apply_bill_payment,
    bill_ledger_route,
    bill_types_allowed_for,
    edit_bill,
)
from ..registry.tool_call import ToolResult
from ..registry.tool_helpers import cents_arg, date_arg, sent_args, text_arg
from ..text.words import PAID_BY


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


def record_bill_payment(args: dict, user: dict) -> ToolResult:
    ref, method = text_arg(args, "reference_number"), text_arg(args, "payment_method", "check").lower()
    with pool.connection() as conn, conn.transaction():
        found = conn.execute("SELECT id, bill_type FROM municipal_bills WHERE reference_number = %s", (ref,)).fetchone()
        if not found:
            return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
        if refusal := _bill_payment_refusal(user, found["bill_type"], ref):
            return {"ok": False, "error": refusal}, None
        cents = cents_arg(args, "amount_paid")
        if method not in PAID_BY:
            return {"ok": False, "error": f"Invalid payment_method '{method}'. Must be one of: {', '.join(PAID_BY)}"}, None
        done = apply_bill_payment(
            conn, found["id"], cents, method, text_arg(args, "payment_ref"), user["username"], notes=text_arg(args, "notes")
        )
        if not done:  # harmless: the bill was found above
            return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
    row, told = done
    return (
        {"ok": True, "bill_id": row["id"], "reference_number": ref, "payment_status": row["payment_status"], "amount_paid": format_cents(row["amount_paid_cents"]), "told": told},
        {"summary": f"Recorded {format_cents(cents)} payment on {ref} ({row['payer_name']})" + (f". {told}" if told else ""), "route": f"/app/{bill_ledger_route(row['bill_type'])}"},
    )


def update_bill(args: dict, user: dict) -> ToolResult:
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
    told = edit_bill(found["id"], BillPatchIn.model_validate(fields), user)["told"]
    return (
        {"ok": True, "bill_id": found["id"], "reference_number": ref, "told": told},
        {"summary": f"Updated {ref}" + (f". {told}" if told else ""), "route": f"/app/{bill_ledger_route(found['bill_type'])}"},
    )
