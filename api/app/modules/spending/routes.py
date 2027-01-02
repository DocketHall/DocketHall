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

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from ...answers import DeletedOut
from ...answers.csv_utils import MOST_ROWS, Downloaded, csv_download, rows_that_fit
from ...answers.paging import Limit, Offset, Search, cut_page
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...db.rows import Row
from ...refusals import Conflict, NotFound
from ...saving.ask_first import ask_to_delete
from ...text.words import counted, words_for
from ...values.bounded_types import RequiredText, TypedDay
from ...values.civic_time import city_today
from ...values.dates import day_text, long_date, parse_optional_date, require_order
from ...values.field_errors import field_error
from ...values.money import format_cents, optional_amount, require_amount
from . import queries
from .answers import SpendingApprovalDetailOut, SpendingApprovalOut
from .approvals import InvoiceIn, add_invoice_to, approval_answer, approval_detail, locked_approval, require_not_ahead, require_open
from .values import SpendingFilter, SpendingStatus

router = APIRouter(prefix="/api/spending", tags=["spending"])


class DecisionIn(BaseModel):
    decided_on: TypedDay
    reference: RequiredText = Field(..., max_length=300)
    limit: str = Field("", max_length=32)
    # Said on purpose, so that a limit somebody forgot to type is not taken for none.
    no_limit: bool = False
    month_limit: str = Field("", max_length=32)
    quarter_limit: str = Field("", max_length=32)


class ApprovalIn(DecisionIn):
    purpose: RequiredText = Field(..., max_length=300)
    vendor: RequiredText = Field(..., max_length=200)
    account_code: str = Field("", max_length=100)
    code: str = Field("", max_length=50)
    ends_on: str = Field("", max_length=32)


class ApprovalPatch(BaseModel):
    purpose: RequiredText | None = Field(None, max_length=300)
    vendor: RequiredText | None = Field(None, max_length=200)
    account_code: str | None = Field(None, max_length=100)
    code: str | None = Field(None, max_length=50)
    ends_on: str | None = Field(None, max_length=32)
    status: SpendingStatus | None = None


def _limit_of(body: DecisionIn) -> int | None:
    if not body.no_limit:
        return require_amount(body.limit, "limit")
    if body.limit.strip():
        raise field_error("Enter a limit or say that none was set, not both", "limit")
    return None


def _limits_of(body: DecisionIn) -> dict:
    """The limits of a decision, as its row has them."""
    return {
        "limit_cents": _limit_of(body),
        "month_limit_cents": optional_amount(body.month_limit, "month_limit") or None,
        "quarter_limit_cents": optional_amount(body.quarter_limit, "quarter_limit") or None,
    }


def _limit_words(limits: Row | dict) -> str:
    words = "no limit" if limits["limit_cents"] is None else f"a limit of {format_cents(limits['limit_cents'])}"
    for period in ("month", "quarter"):
        if cents := limits[f"{period}_limit_cents"]:
            words += f", {format_cents(cents)} a {period}"
    return words


@router.get("/approvals", response_model=list[SpendingApprovalOut], response_model_exclude_unset=True)
def list_approvals(response: Response, q: Search = "", show: SpendingFilter = "", limit: Limit = 200, offset: Offset = 0, _: dict = Depends(require_permission("spending.view", "spending.manage"))):
    with pool.connection() as conn:
        rows = queries.matching_approvals(conn, show=show, words=q, limit=limit + 1, offset=offset)
        today = city_today(conn)
    return [approval_answer(row, today) for row in cut_page(response, rows, limit, offset)]


@router.get("/approvals.csv", response_class=Response)
def approvals_as_csv(q: Search = "", show: SpendingFilter = Query(""), user: dict = Depends(require_permission("spending.view", "spending.manage"))):
    """What the list shows with the same filter and words."""
    with pool.connection() as conn:
        rows, cut = rows_that_fit(queries.matching_approvals(conn, show=show, words=q, limit=MOST_ROWS + 1, offset=0))
    lines: list[list] = [[
        "Code", "Purpose", "Vendor", "Account Code", "Approved", "Latest Decision", "Motion or Resolution", "Limit", "Limit per Month", "Limit per Quarter", "Spent", "Left", "Over By",
        "Percent Spent", "Invoices", "Ends", "Status",
    ]]
    for r in rows:
        left = r["left_cents"]
        lines.append([
            r["code"], r["purpose"], r["vendor"], r["account_code"], day_text(r["approved_on"]), day_text(r["decided_on"]), r["reference"],
            "No limit set" if left is None else format_cents(r["limit_cents"]), format_cents(r["month_limit_cents"]), format_cents(r["quarter_limit_cents"]), format_cents(r["spent_cents"]),
            "" if left is None else format_cents(max(left, 0)), format_cents(-left) if r["level"] == "over" else "",
            "" if left is None else r["percent"], r["invoice_count"], day_text(r["ends_on"]), words_for("spending_status", r["status"]),
        ])
    return csv_download("spending-approvals.csv", lines, cut_short=cut, log=Downloaded(
        user["username"], "spending.exported", "spending_approvals", "", f"Exported {counted(len(rows), 'spending approval')} as CSV",
    ))


@router.get("/approvals/{approval_id}", response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def get_approval(approval_id: int, _: dict = Depends(require_permission("spending.view", "spending.manage"))):
    with pool.connection() as conn:
        return approval_detail(conn, approval_id)


@router.post("/approvals", status_code=201, response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def create_approval(body: ApprovalIn, user: dict = Depends(require_permission("spending.manage"))):
    require_not_demo_mode("Adding spending approvals")
    limits = _limits_of(body)
    ends_on = parse_optional_date(body.ends_on, field="ends_on")
    require_order(body.decided_on, ends_on, "The last day is before the approval", "ends_on")
    with pool.connection() as conn:
        require_not_ahead(conn, body.decided_on, "decided_on")
        approval_id = queries.insert_approval(conn, {
            "purpose": body.purpose, "vendor": body.vendor, "account_code": body.account_code.strip(), "code": body.code.strip(), "ends_on": ends_on,
            "created_by": user["username"],
        })
        queries.insert_decision(conn, approval_id, {
            "decided_on": body.decided_on, "reference": body.reference, **limits, "created_by": user["username"],
        })
        record_audit(user["username"], "spending.approval_created", "spending_approvals", approval_id,
                     f"Added “{body.purpose}” ({body.vendor}) with {_limit_words(limits)}, from {body.reference}", conn=conn)
        return approval_detail(conn, approval_id)


@router.patch("/approvals/{approval_id}", response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def update_approval(approval_id: int, body: ApprovalPatch, user: dict = Depends(require_permission("spending.manage"))):
    """Anything but the limit, which only another decision changes."""
    require_not_demo_mode("Changing spending approvals")
    changes: dict = body.model_dump(exclude_none=True)
    if body.ends_on is not None:
        changes["ends_on"] = parse_optional_date(body.ends_on, field="ends_on")
    for name in ("account_code", "code"):
        if name in changes:
            changes[name] = changes[name].strip()
    with pool.connection() as conn:
        before = locked_approval(conn, approval_id)
        require_order(before["approved_on"], changes.get("ends_on"), "The last day is before the approval", "ends_on")
        queries.change_approval(conn, approval_id, changes)
        said = [f"{name.replace('_', ' ')}: {before[name] or 'none'} -> {value or 'none'}" for name, value in changes.items() if value != before[name]]
        if said:
            record_audit(user["username"], "spending.approval_updated", "spending_approvals", approval_id,
                         f"Changed “{before['purpose']}”: {'; '.join(said)}", conn=conn)
        return approval_detail(conn, approval_id)


@router.delete("/approvals/{approval_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_approval(approval_id: int, user: dict = Depends(require_permission("spending.manage"))):
    require_not_demo_mode("Deleting spending approvals")
    with pool.connection() as conn:
        row = locked_approval(conn, approval_id)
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
    limits = _limits_of(body)
    with pool.connection() as conn:
        row = locked_approval(conn, approval_id)
        require_open(row)
        require_not_ahead(conn, body.decided_on, "decided_on")
        require_order(row["decided_on"], body.decided_on, f"The latest decision here is of {long_date(row['decided_on'])}. Enter that day or a later one", "decided_on")
        queries.insert_decision(conn, approval_id, {
            "decided_on": body.decided_on, "reference": body.reference, **limits, "created_by": user["username"],
        })
        record_audit(user["username"], "spending.limit_changed", "spending_approvals", approval_id,
                     f"“{row['purpose']}” went from {_limit_words(row)} to {_limit_words(limits)}, from {body.reference}", conn=conn)
        return approval_detail(conn, approval_id)


@router.post("/approvals/{approval_id}/invoices", status_code=201, response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def add_invoice(approval_id: int, body: InvoiceIn, user: dict = Depends(require_permission("spending.manage"))):
    # audit-exempt: add_invoice_to calls record_audit()
    require_not_demo_mode("Adding invoices")
    with pool.connection() as conn:
        add_invoice_to(conn, approval_id, body, user["username"])
        return approval_detail(conn, approval_id)


@router.delete("/approvals/{approval_id}/invoices/{invoice_id}", response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def delete_invoice(approval_id: int, invoice_id: int, user: dict = Depends(require_permission("spending.manage"))):
    require_not_demo_mode("Deleting invoices")
    with pool.connection() as conn:
        approval = locked_approval(conn, approval_id)
        require_open(approval)
        row = queries.delete_invoice_row(conn, approval_id, invoice_id)
        if not row:
            raise NotFound("Invoice not found")
        ask_to_delete(f"invoice {row['number']} of {format_cents(row['amount_cents'])}", because=["It no longer counts as spent."])
        record_audit(user["username"], "spending.invoice_deleted", "spending_invoices", invoice_id,
                     f"Deleted invoice {row['number']} of {format_cents(row['amount_cents'])} from “{approval['purpose']}”", conn=conn)
        return approval_detail(conn, approval_id)
