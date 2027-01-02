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

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from ...answers import DeletedOut
from ...answers.csv_utils import MOST_ROWS, Downloaded, csv_download, rows_that_fit
from ...answers.paging import Limit, Offset, Search, cut_page
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...db.rows import Conn, Row
from ...refusals import Conflict, NotFound
from ...saving.ask_first import ask_to_delete
from ...text.words import counted, words_for
from ...values.bounded_types import RequiredText, TypedCents, TypedDay
from ...values.civic_time import city_today
from ...values.dates import day_text, long_date, parse_optional_date, require_order
from ...values.field_errors import field_error
from ...values.money import format_cents, require_amount
from . import queries
from .answers import SpendingApprovalDetailOut, SpendingApprovalOut
from .totals import ask_to_go_past, has_ended
from .values import SpendingFilter, SpendingStatus

router = APIRouter(prefix="/api/spending", tags=["spending"])


class DecisionIn(BaseModel):
    decided_on: TypedDay
    reference: RequiredText = Field(..., max_length=300)
    limit: str = Field("", max_length=32)
    # Said on purpose, so that a limit somebody forgot to type is not taken for none.
    no_limit: bool = False


class ApprovalIn(DecisionIn):
    purpose: RequiredText = Field(..., max_length=300)
    vendor: RequiredText = Field(..., max_length=200)
    account_code: str = Field("", max_length=100)
    ends_on: str = Field("", max_length=32)


class ApprovalPatch(BaseModel):
    purpose: RequiredText | None = Field(None, max_length=300)
    vendor: RequiredText | None = Field(None, max_length=200)
    account_code: str | None = Field(None, max_length=100)
    ends_on: str | None = Field(None, max_length=32)
    status: SpendingStatus | None = None


class InvoiceIn(BaseModel):
    number: RequiredText = Field(..., max_length=100)
    invoiced_on: TypedDay
    amount: TypedCents
    note: str = Field("", max_length=1000)
    permit_number: str = Field("", max_length=100)


def _money(cents: int | None) -> str:
    return "" if cents is None else format_cents(cents)


def _answer(row: Row, today: date) -> dict:
    return {
        **{name: row[name] for name in ("id", "purpose", "vendor", "account_code", "status", "reference", "percent", "level", "invoice_count")},
        **{name: day_text(row[name]) for name in ("ends_on", "approved_on", "decided_on")},
        **{name: _money(row[f"{name}_cents"]) for name in ("limit", "spent", "left")},
        "ended": has_ended(row, today),
    }


def _detail(conn: Conn, approval_id: int) -> dict:
    row = queries.find_approval(conn, approval_id)
    if not row:
        raise NotFound("Spending approval not found")
    return {
        **_answer(row, city_today(conn)),
        "decisions": [
            {"id": d["id"], "decided_on": day_text(d["decided_on"]), "reference": d["reference"], "limit": _money(d["limit_cents"]), "created_by": d["created_by"]}
            for d in queries.decisions_of(conn, approval_id)
        ],
        "invoices": [
            {**{name: i[name] for name in ("id", "number", "note", "permit_number", "past_reason", "created_by")},
             "invoiced_on": day_text(i["invoiced_on"]), "amount": format_cents(i["amount_cents"])}
            for i in queries.invoices_of(conn, approval_id)
        ],
    }


def _locked(conn: Conn, approval_id: int) -> Row:
    row = queries.lock_approval(conn, approval_id)
    if not row:
        raise NotFound("Spending approval not found")
    return row


def _require_open(row: Row) -> None:
    if row["status"] == "closed":
        raise Conflict("This approval is closed. Reopen it first.")


def _limit_of(body: DecisionIn) -> int | None:
    if not body.no_limit:
        return require_amount(body.limit, "limit")
    if body.limit.strip():
        raise field_error("Enter a limit or say that none was set, not both", "limit")
    return None


def _not_ahead(conn: Conn, day: date, field: str) -> None:
    require_order(day, city_today(conn), "This day is still to come", field)


def _limit_words(cents: int | None) -> str:
    return "no limit" if cents is None else f"a limit of {format_cents(cents)}"


@router.get("/approvals", response_model=list[SpendingApprovalOut], response_model_exclude_unset=True)
def list_approvals(response: Response, q: Search = "", show: SpendingFilter = "", limit: Limit = 200, offset: Offset = 0, _: dict = Depends(require_permission("spending.view", "spending.manage"))):
    with pool.connection() as conn:
        rows = queries.matching_approvals(conn, show=show, words=q, limit=limit + 1, offset=offset)
        today = city_today(conn)
    return [_answer(row, today) for row in cut_page(response, rows, limit, offset)]


@router.get("/approvals.csv", response_class=Response)
def approvals_as_csv(q: Search = "", show: SpendingFilter = Query(""), user: dict = Depends(require_permission("spending.view", "spending.manage"))):
    """What the list shows with the same filter and words."""
    with pool.connection() as conn:
        rows, cut = rows_that_fit(queries.matching_approvals(conn, show=show, words=q, limit=MOST_ROWS + 1, offset=0))
    lines: list[list] = [[
        "Purpose", "Vendor", "Account Code", "Approved", "Latest Decision", "Motion or Resolution", "Limit", "Spent", "Left", "Over By",
        "Percent Spent", "Invoices", "Ends", "Status",
    ]]
    for r in rows:
        left = r["left_cents"]
        lines.append([
            r["purpose"], r["vendor"], r["account_code"], day_text(r["approved_on"]), day_text(r["decided_on"]), r["reference"],
            "No limit set" if left is None else format_cents(r["limit_cents"]), format_cents(r["spent_cents"]),
            "" if left is None else format_cents(max(left, 0)), format_cents(-left) if r["level"] == "over" else "",
            "" if left is None else r["percent"], r["invoice_count"], day_text(r["ends_on"]), words_for("spending_status", r["status"]),
        ])
    return csv_download("spending-approvals.csv", lines, cut_short=cut, log=Downloaded(
        user["username"], "spending.exported", "spending_approvals", "", f"Exported {counted(len(rows), 'spending approval')} as CSV",
    ))


@router.get("/approvals/{approval_id}", response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def get_approval(approval_id: int, _: dict = Depends(require_permission("spending.view", "spending.manage"))):
    with pool.connection() as conn:
        return _detail(conn, approval_id)


@router.post("/approvals", status_code=201, response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def create_approval(body: ApprovalIn, user: dict = Depends(require_permission("spending.manage"))):
    require_not_demo_mode("Adding spending approvals")
    limit_cents = _limit_of(body)
    ends_on = parse_optional_date(body.ends_on, field="ends_on")
    require_order(body.decided_on, ends_on, "The last day is before the approval", "ends_on")
    with pool.connection() as conn:
        _not_ahead(conn, body.decided_on, "decided_on")
        approval_id = queries.insert_approval(conn, {
            "purpose": body.purpose, "vendor": body.vendor, "account_code": body.account_code.strip(), "ends_on": ends_on,
            "created_by": user["username"],
        })
        queries.insert_decision(conn, approval_id, body.decided_on, body.reference, limit_cents, user["username"])
        record_audit(user["username"], "spending.approval_created", "spending_approvals", approval_id,
                     f"Added “{body.purpose}” ({body.vendor}) with {_limit_words(limit_cents)}, from {body.reference}", conn=conn)
        return _detail(conn, approval_id)


@router.patch("/approvals/{approval_id}", response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def update_approval(approval_id: int, body: ApprovalPatch, user: dict = Depends(require_permission("spending.manage"))):
    """Anything but the limit, which only another decision changes."""
    require_not_demo_mode("Changing spending approvals")
    changes: dict = body.model_dump(exclude_none=True)
    if body.ends_on is not None:
        changes["ends_on"] = parse_optional_date(body.ends_on, field="ends_on")
    if body.account_code is not None:
        changes["account_code"] = body.account_code.strip()
    with pool.connection() as conn:
        before = _locked(conn, approval_id)
        require_order(before["approved_on"], changes.get("ends_on"), "The last day is before the approval", "ends_on")
        queries.change_approval(conn, approval_id, changes)
        said = [f"{name.replace('_', ' ')}: {before[name] or 'none'} -> {value or 'none'}" for name, value in changes.items() if value != before[name]]
        if said:
            record_audit(user["username"], "spending.approval_updated", "spending_approvals", approval_id,
                         f"Changed “{before['purpose']}”: {'; '.join(said)}", conn=conn)
        return _detail(conn, approval_id)


@router.delete("/approvals/{approval_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_approval(approval_id: int, user: dict = Depends(require_permission("spending.manage"))):
    require_not_demo_mode("Deleting spending approvals")
    with pool.connection() as conn:
        row = _locked(conn, approval_id)
        if row["invoice_count"]:
            raise Conflict("This approval has invoices. Close it instead, so that its history stays.")
        ask_to_delete(f"the approval “{row['purpose']}”")
        queries.delete_approval_row(conn, approval_id)
        record_audit(user["username"], "spending.approval_deleted", "spending_approvals", approval_id,
                     f"Deleted “{row['purpose']}” ({row['vendor']})", conn=conn)
    return {"deleted": True, "id": approval_id}


@router.post("/approvals/{approval_id}/decisions", status_code=201, response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def add_decision(approval_id: int, body: DecisionIn, user: dict = Depends(require_permission("spending.manage"))):
    """A later decision about the limit. The earlier ones stay as they were."""
    require_not_demo_mode("Changing spending limits")
    limit_cents = _limit_of(body)
    with pool.connection() as conn:
        row = _locked(conn, approval_id)
        _require_open(row)
        _not_ahead(conn, body.decided_on, "decided_on")
        require_order(row["decided_on"], body.decided_on, f"The latest decision here is of {long_date(row['decided_on'])}. Enter that day or a later one", "decided_on")
        queries.insert_decision(conn, approval_id, body.decided_on, body.reference, limit_cents, user["username"])
        record_audit(user["username"], "spending.limit_changed", "spending_approvals", approval_id,
                     f"“{row['purpose']}” went from {_limit_words(row['limit_cents'])} to {_limit_words(limit_cents)}, from {body.reference}", conn=conn)
        return _detail(conn, approval_id)


@router.post("/approvals/{approval_id}/invoices", status_code=201, response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def add_invoice(approval_id: int, body: InvoiceIn, user: dict = Depends(require_permission("spending.manage"))):
    require_not_demo_mode("Adding invoices")
    with pool.connection() as conn:
        _require_open(_locked(conn, approval_id))
        _not_ahead(conn, body.invoiced_on, "invoiced_on")
        if same := queries.invoice_with_number(conn, approval_id, body.number):
            raise field_error(
                f"Invoice {body.number} is already here: {format_cents(same['amount_cents'])}, of {long_date(same['invoiced_on'])}", "number",
            )
        invoice_id = queries.insert_invoice(conn, {
            "approval_id": approval_id, "number": body.number, "invoiced_on": body.invoiced_on, "amount_cents": body.amount,
            "note": body.note.strip(), "permit_number": body.permit_number.strip(), "created_by": user["username"],
        })
        # Nothing is saved when this asks: the insert is undone with the rest.
        row = _locked(conn, approval_id)
        reason = ask_to_go_past(row, body.number, city_today(conn))
        if reason:
            queries.keep_reason(conn, invoice_id, reason)
        record_audit(user["username"], "spending.invoice_added", "spending_invoices", invoice_id,
                     f"Added invoice {body.number} of {format_cents(body.amount)} to “{row['purpose']}”" + (f". Past the approval: {reason}" if reason else ""), conn=conn)
        return _detail(conn, approval_id)


@router.delete("/approvals/{approval_id}/invoices/{invoice_id}", response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def delete_invoice(approval_id: int, invoice_id: int, user: dict = Depends(require_permission("spending.manage"))):
    require_not_demo_mode("Deleting invoices")
    with pool.connection() as conn:
        approval = _locked(conn, approval_id)
        _require_open(approval)
        row = queries.delete_invoice_row(conn, approval_id, invoice_id)
        if not row:
            raise NotFound("Invoice not found")
        ask_to_delete(f"invoice {row['number']} of {format_cents(row['amount_cents'])}", because=["It no longer counts as spent."])
        record_audit(user["username"], "spending.invoice_deleted", "spending_invoices", invoice_id,
                     f"Deleted invoice {row['number']} of {format_cents(row['amount_cents'])} from “{approval['purpose']}”", conn=conn)
        return _detail(conn, approval_id)
