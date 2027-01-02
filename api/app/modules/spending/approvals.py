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

"""One approval and the invoices against it, for the page of approvals and for the claims."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from ...audit import record_audit
from ...db.rows import Conn, Row
from ...refusals import Conflict, NotFound
from ...values.bounded_types import RequiredText, TypedCents, TypedDay
from ...values.civic_time import city_today
from ...values.dates import day_text, long_date, require_order
from ...values.field_errors import field_error
from ...values.money import format_cents
from . import queries
from .totals import ask_to_go_past, has_ended, past_shorter_limits


class InvoiceIn(BaseModel):
    number: RequiredText = Field(..., max_length=100)
    invoiced_on: TypedDay
    amount: TypedCents
    note: str = Field("", max_length=1000)
    permit_number: str = Field("", max_length=100)


def _money(cents: int | None) -> str:
    return "" if cents is None else format_cents(cents)


def approval_answer(row: Row, today: date) -> dict:
    return {
        **{name: row[name] for name in ("id", "purpose", "vendor", "account_code", "code", "status", "reference", "percent", "level", "invoice_count")},
        **{name: day_text(row[name]) for name in ("ends_on", "approved_on", "decided_on")},
        **{name: _money(row[f"{name}_cents"]) for name in ("limit", "month_limit", "quarter_limit", "spent", "left")},
        "ended": has_ended(row, today),
    }


def approval_detail(conn: Conn, approval_id: int) -> dict:
    row = queries.find_approval(conn, approval_id)
    if not row:
        raise NotFound("Spending approval not found")
    return {
        **approval_answer(row, city_today(conn)),
        "decisions": [
            {"id": d["id"], "decided_on": day_text(d["decided_on"]), "reference": d["reference"], "created_by": d["created_by"],
             **{name: _money(d[f"{name}_cents"]) for name in ("limit", "month_limit", "quarter_limit")}}
            for d in queries.decisions_of(conn, approval_id)
        ],
        "invoices": [
            {**{name: i[name] for name in ("id", "number", "note", "permit_number", "past_reason", "created_by")},
             "invoiced_on": day_text(i["invoiced_on"]), "amount": format_cents(i["amount_cents"])}
            for i in queries.invoices_of(conn, approval_id)
        ],
    }


def locked_approval(conn: Conn, approval_id: int) -> Row:
    row = queries.lock_approval(conn, approval_id)
    if not row:
        raise NotFound("Spending approval not found")
    return row


def require_open(row: Row) -> None:
    if row["status"] == "closed":
        raise Conflict("This approval is closed. Reopen it first.")


def require_not_ahead(conn: Conn, day: date, field: str) -> None:
    require_order(day, city_today(conn), "This day is still to come", field)


def add_invoice_to(conn: Conn, approval_id: int, body: InvoiceIn, username: str) -> int:
    """Check it and save it. Asks first when it goes past the approval. Answers its id."""
    require_open(locked_approval(conn, approval_id))
    require_not_ahead(conn, body.invoiced_on, "invoiced_on")
    if same := queries.invoice_with_number(conn, approval_id, body.number):
        raise field_error(
            f"Invoice {body.number} is already here: {format_cents(same['amount_cents'])}, of {long_date(same['invoiced_on'])}", "number",
        )
    invoice_id = queries.insert_invoice(conn, {
        "approval_id": approval_id, "number": body.number, "invoiced_on": body.invoiced_on, "amount_cents": body.amount,
        "note": body.note.strip(), "permit_number": body.permit_number.strip(), "created_by": username,
    })
    # Nothing is saved when this asks: the insert is undone with the rest.
    row = locked_approval(conn, approval_id)
    past = past_shorter_limits(row, body.invoiced_on, *queries.spent_around(conn, approval_id, body.invoiced_on))
    reason = ask_to_go_past(row, body.number, city_today(conn), past)
    if reason:
        queries.keep_reason(conn, invoice_id, reason)
    record_audit(username, "spending.invoice_added", "spending_invoices", invoice_id,
                 f"Added invoice {body.number} of {format_cents(body.amount)} to “{row['purpose']}”" + (f". Past the approval: {reason}" if reason else ""), conn=conn)
    return invoice_id
