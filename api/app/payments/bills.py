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

"""Municipal bills: lookup, records and payments recorded by staff."""

import json
import secrets
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from .. import mail
from ..audit import record_audit
from ..auth.sessions import current_user
from ..auth.config import require_not_demo_mode
from ..civic_time import city_today
from ..db import pool
from ..field_errors import field_error
from ..money import format_cents, optional_amount, require_amount
from ..ask_first import ask_first, ask_to_delete
from ..payment_receipts import (
    ask_about_overpayment, ask_to_mark_paid, ask_to_waive, bill_name, email_payment_receipt,
)
from .bill_access import (
    ALL_BILL_TYPES as ALL_BILL_TYPES,
    bill_types_allowed_for,
    find_public_bills,
    load_verified_public_bill as load_verified_public_bill,
    lookup_hint as lookup_hint,
    may_open_online,
    pay_link as pay_link,
    refuse_new_bills_while_off,
    require_bill_type_permission,
    require_billing_staff,
)
from .bill_emails import email_new_bill, email_waived, paid_before_decision, told_when_waived, waits_for_release
from .bill_fields import (
    BillIn,
    BillPatchIn,
    BillType as BillType,
    PaymentMethod,
    check_citation_amount,
    check_covers_paid,
    check_due_date,
    check_line_items,
    check_new_citation,
    row_to_bill,
    read_due_date,
)
from .bill_kinds import find_bill_kind, public_bill_types
from .bill_status import GIVEN_UP_BILL_STATUSES, OPEN_BILL_STATUSES, SETTLED_BILL_STATUSES, drops_paid_citation, open_status, overpaid_cents, owed_cents, takes_payment, unpaid_cents
from .bill_queries import BILL_COLS, find_bills, insert_bill, insert_numbered_bill
from .carried_debt import give_back, has_later_payment, is_partly_certified
from .paid_bills import go_on_if_paid, lock_before_payment
from .account_balances import carry_charge_forward, follow_bill, lock_utility_accounts, where_the_rest_goes
from ..paging import Search, cut_page
from .models import BillOut, DeletedOut, PublicBillOut
from ..told import was_told, who_is_told
from ..rows import Conn, Row, returned_row
from ..two_editors import ask_before_overwriting
from ..words import in_sentence


router = APIRouter()
payment_router = APIRouter()

_BILL_COLS = BILL_COLS


@router.get("/bills/public-lookup", response_model=list[PublicBillOut], response_model_exclude_unset=True)
def public_lookup_bills(
    request: Request,
    q: str = Query(..., min_length=3, max_length=64),
    verify: str = Query("", max_length=64),
):
    """Public lookup of utility bills and citations.

    A reference number needs a second detail from the bill. An account number needs one of the account's
    reference numbers, or the customer's street number or last name. The signed-in customer named on a bill needs neither.
    """
    open_types = public_bill_types()
    user = current_user(request)
    if not open_types and not user:
        raise HTTPException(status_code=404, detail="Public billing lookup is disabled")
    term = q.strip()
    if len(term) < 3:
        raise HTTPException(status_code=400, detail="Enter at least 3 characters")
    rows = find_public_bills(term, verify, user, request)
    return [row_to_bill(r, include_private=False) for r in rows if may_open_online(user, r, open_types)]


_VALID_DISPUTE_STATUSES = frozenset({"", "none", "contested", "upheld", "dismissed", "waived"})


# Saved as typed, apart from surrounding spaces.
_TEXT_FIELDS = (
    "bill_type", "account_number", "payer_name", "payer_email",
    "service_address", "description",
    "payment_method", "payment_ref", "notes",
    "dispute_notes", "gl_account_code",
)


def _read_dispute_status(raw: str | None) -> str | None:
    if raw is None:
        return None
    dstat = raw.strip().lower()
    if dstat not in _VALID_DISPUTE_STATUSES:
        raise field_error("Choose none, contested, upheld, dismissed or waived", "dispute_status")
    return "" if dstat == "none" else dstat


def _lock_bill_for_edit(conn: Conn, bill_id: int, body: BillPatchIn, user: dict) -> Row:
    """Lock the bill and its utility accounts, and refuse a change this person or this bill does not allow."""
    lock_before_payment(conn, bill_id)
    lock_utility_accounts(conn, [body.account_number], bill_id=bill_id)
    existing = conn.execute(f"SELECT {BILL_COLS} FROM municipal_bills WHERE id = %s FOR UPDATE", (bill_id,)).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="Bill not found")
    require_bill_type_permission(user, existing["bill_type"])
    if body.bill_type is not None and body.bill_type != existing["bill_type"]:
        require_bill_type_permission(user, body.bill_type)
        refuse_new_bills_while_off(body.bill_type)
    cur_status = (existing["payment_status"] or "").strip().lower()
    may_be_paid = takes_payment(existing) and body.payment_status in (None, cur_status)
    dropped = drops_paid_citation(existing, body.payment_status, _read_dispute_status(body.dispute_status))
    paying = () if may_be_paid else (body.amount_paid, None if dropped else body.payment_status)
    if cur_status in SETTLED_BILL_STATUSES and any(v is not None for v in (body.amount_due, body.line_items, body.bill_type, *paying)):
        raise HTTPException(
            status_code=409,
            detail=f"The amount and payment status cannot be changed, because this bill is {in_sentence('bill_status', cur_status)}",
        )
    if cur_status in GIVEN_UP_BILL_STATUSES and (body.amount_paid is not None or body.payment_status not in (None, cur_status)):
        raise HTTPException(status_code=409, detail=f"This bill was {cur_status}. Reopen it first, with a reason.")
    return existing


def _bill_changes(
    body: BillPatchIn, due_cents: int | None, paid_cents: int | None, status: str, dispute_status: str | None
) -> tuple[list[sql.Composable], list]:
    """The assignments of the UPDATE and their values."""
    sets: list[sql.Composable] = [sql.SQL("updated_at = now()")]
    params: list = []
    for field in _TEXT_FIELDS:
        val = getattr(body, field)
        if val is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(field)))
            params.append(val.strip())
    if body.due_date is not None:
        sets.append(sql.SQL("due_date = %s"))
        params.append(read_due_date(body.due_date))
    if due_cents is not None:
        sets.append(sql.SQL("amount_due_cents = %s"))
        params.append(due_cents)
    if paid_cents is not None:
        sets.append(sql.SQL("amount_paid_cents = %s"))
        params.append(paid_cents)
    if dispute_status is not None:
        sets.append(sql.SQL("dispute_status = %s"))
        params.append(dispute_status)
    if body.line_items is not None:
        sets.append(sql.SQL("line_items = %s::jsonb"))
        params.append(json.dumps([li.model_dump() for li in body.line_items]))
    sets.append(sql.SQL("payment_status = %s"))
    params.append(status)
    if status == "paid":
        sets.append(sql.SQL("paid_at = COALESCE(paid_at, now())"))
    elif status in OPEN_BILL_STATUSES:
        sets.append(sql.SQL("paid_at = NULL"))
    return sets, params


def _status_after_edit(wanted: str | None, current: str, due_cents: int, paid_cents: int) -> str:
    """What the bill becomes. An open bill follows its amounts, whichever of them staff corrected."""
    if wanted in ("paid", "waived"):
        return wanted
    return open_status(due_cents, paid_cents) if wanted == "unpaid" or current in OPEN_BILL_STATUSES else current


def _record_paid_change(conn: Conn, bill_id: int, change_cents: int, row: Row, body: BillPatchIn, username: str) -> None:
    """Keep a change to the amount paid as a payment or a refund."""
    conn.execute(
        "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (
            bill_id,
            "payment" if change_cents > 0 else "refund",
            abs(change_cents),
            row["payment_method"],
            row["payment_ref"],
            "Marked paid" if body.payment_status == "paid" else "Amount paid corrected",
            username,
        ),
    )


def bill_ledger_route(bill_type: str) -> str:
    """Workspace page (without the /app/ prefix) whose ledger lists this type of bill."""
    kind = find_bill_kind(bill_type)
    return kind.ledger_route if kind else "license-fees"


def parse_bill_types(raw: str) -> list[str]:
    """Bill types from a query value such as "license" or "license,misc"."""
    return sorted({t.strip().lower() for t in (raw or "").split(",") if t.strip()})


@router.get("/bills", response_model=list[BillOut], response_model_exclude_unset=True)
def list_bills(
    response: Response,
    bill_type: Annotated[str, Query(max_length=64)] = "",
    payment_status: Annotated[str, Query(max_length=64)] = "",
    q: Search = "",
    dispute_status: Literal["", "contested", "resolved", "any"] = "",
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    user: dict = Depends(require_billing_staff),
):
    allowed = bill_types_allowed_for(user)
    if not allowed:
        return []
    req_types = parse_bill_types(bill_type)
    for req_type in req_types:
        require_bill_type_permission(user, req_type)
    with pool.connection() as conn:
        rows = find_bills(
            conn, req_types or allowed, text=q.strip(), payment_status=payment_status.strip(), dispute=dispute_status,
            limit=limit + 1, offset=offset,
        )
        rows = cut_page(response, rows, limit, offset)
    return [row_to_bill(r, include_private=True) for r in rows]


@router.post("/bills", status_code=201, response_model=BillOut, response_model_exclude_unset=True)
def create_bill(body: BillIn, user: dict = Depends(require_billing_staff)):
    # audit-exempt: enter_bill calls record_audit()
    return enter_bill(body, user)


def enter_bill(body: BillIn, user: dict) -> dict:
    """Add a bill, for the screens and the assistant alike. The answer says whether the payer was emailed."""
    require_bill_type_permission(user, body.bill_type)
    refuse_new_bills_while_off(body.bill_type)
    due_cents = require_amount(body.amount_due, "amount_due")
    clean_due = read_due_date(body.due_date)
    line_items_json = json.dumps([li.model_dump() for li in (body.line_items or [])])
    kind = find_bill_kind(body.bill_type)
    prefix = kind.number_prefix if kind else "BILL"
    ref = body.reference_number.strip().upper()
    values = {
        "reference_number": ref,
        "bill_type": body.bill_type,
        "account_number": body.account_number.strip(),
        "payer_name": body.payer_name.strip(),
        "payer_email": body.payer_email.strip(),
        "service_address": body.service_address.strip(),
        "description": body.description.strip(),
        "amount_due_cents": due_cents,
        "due_date": clean_due,
        "notes": body.notes.strip(),
        "created_by": user["username"],
        "gl_account_code": body.gl_account_code.strip(),
        "line_items": line_items_json,
    }
    email_now = body.bill_type != "utility" if body.send_email is None else body.send_email
    if body.bill_type == "utility" and not email_now:
        values["notice_held"] = waits_for_release(values["payer_email"], values["amount_due_cents"])
    if body.bill_type == "citation":
        check_new_citation(values, city_today())
    else:
        check_due_date(clean_due, city_today())
    check_line_items(body.line_items, due_cents)
    told = ""
    try:
        with pool.connection() as conn, conn.transaction():
            if not ref:
                with conn.transaction():
                    values["reference_number"] = f"{prefix}-TMP-{uuid.uuid4().hex[:8].upper()}"
                    row = insert_numbered_bill(
                        conn, values, lambda bill_id: f"{prefix}-{bill_id:05d}-{secrets.token_hex(4).upper()}", _BILL_COLS
                    )
                    ref = row["reference_number"]
            else:
                row = insert_bill(conn, values, _BILL_COLS)
            if body.bill_type == "utility" and body.account_number.strip():
                carry_charge_forward(conn, body.account_number.strip(), Decimal(due_cents) / 100)
            if email_now:
                told = was_told(values["payer_email"], email_new_bill(
                    conn, email=values["payer_email"], name=values["payer_name"], bill_type=body.bill_type,
                    reference_number=ref, amount_cents=due_cents,
                    description=values["description"], due_date=clean_due,
                ))
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"Reference number '{ref}' already exists") from None
    record_audit(user["username"], "bill.created", "municipal_bills", row["id"], f"Created {body.bill_type} bill {ref}")
    return {**row_to_bill(row, include_private=True), "told": told}


# How each decision on a contest is put to the person who made it.
_DECISIONS = {
    "upheld": "was upheld: it still stands",
    "dismissed": "was dismissed",
    "waived": "was waived",
}


def _staff_notes(typed: str | None, before: str) -> str:
    """What staff wrote about the decision. The field starts out holding the reason of whoever contested."""
    notes = (typed or "").strip()
    if notes == (before or "").strip():
        return ""
    # The contest screen saves "Resident: <reason>\nDecision: <notes>".
    return notes.rpartition("\nDecision: ")[2].strip()


def _who_contested(row: Row) -> str:
    return row["dispute_contact_email"] or row["payer_email"] or ""


def _ask_before_closing(conn: Conn, before: Row, row: Row, paid_cents: int, *, decided: bool, but: str) -> None:
    """Ask before a bill is paid, waived or dropped. `row` is the bill as it will be, which is not saved without a yes.

    `but` is the older debt that is asked for again.
    """
    record = bill_name(row["bill_type"], row["reference_number"])
    owed = unpaid_cents(row)
    if decided and row["dispute_status"] in ("dismissed", "waived"):
        forgiven = row["payment_status"] == "waived" and owed > 0
        ask_first(
            "drop_contested_bill",
            f"{'Dismiss' if row['dispute_status'] == 'dismissed' else 'Waive'} {record}?",
            because=[
                f"{format_cents(owed)} will no longer be owed." if forgiven else "",
                but, paid_before_decision(row, to_staff=True),
                who_is_told(conn, [_who_contested(row)], "the decision and your notes"),
            ],
            button="Dismiss and waive" if forgiven else "Save the decision",
            danger=True,
        )
    elif before["payment_status"] in OPEN_BILL_STATUSES and row["payment_status"] == "waived":
        ask_to_waive(conn, record, owed, told_when_waived(row), but=but)
    elif takes_payment(before) and row["payment_status"] == "paid":
        ask_to_mark_paid(conn, record, paid_cents, row["payer_email"], where_the_rest_goes(conn, row, overpaid_cents(row)))


def _email_decision(row: Row, before: Row, notes: str, *, conn: Conn) -> str:
    """Tell whoever contested a bill what the city decided, any new amount and what staff wrote."""
    ref = row["reference_number"]
    what = "Citation" if row["bill_type"] == "citation" else "Bill"
    said = [f"The city has decided your contest. {what} {ref} {_DECISIONS[row['dispute_status']]}.", *filter(None, [paid_before_decision(row, to_staff=False)])]
    old, new = before["amount_due_cents"] or 0, row["amount_due_cents"] or 0
    if row["dispute_status"] == "upheld" and new != old:
        said.append(f"The amount was {'reduced' if new < old else 'changed'} from {format_cents(old)} to {format_cents(new)}.")
    if notes:
        said.append(f"Notes from the city:\n{notes}")
    said.append("Look it up online to see what is owed, or contact City Hall with questions.")
    email = _who_contested(row)
    return was_told(email, mail.send_direct_email(
        [email],
        f"Decision on your contest: {ref}",
        "\n\n".join(["Hello,", *said]),
        link_path=pay_link(ref),
        conn=conn,
    ))


def edit_bill(bill_id: int, body: BillPatchIn, user: dict) -> dict:
    """Change a bill. A changed payment is also kept in its transactions, and utility balances follow."""
    due_cents = require_amount(body.amount_due, "amount_due") if body.amount_due is not None else None
    typed_paid = optional_amount(body.amount_paid, "amount_paid") if body.amount_paid is not None else None
    clean_due_date = read_due_date(body.due_date)
    normalized_dispute = _read_dispute_status(body.dispute_status)
    with pool.connection() as conn, conn.transaction():
        existing = _lock_bill_for_edit(conn, bill_id, body, user)
        ask_before_overwriting(conn, "municipal_bills", body.model_dump(exclude_none=True), {"id": bill_id}, shown=row_to_bill)
        # An overdue bill keeps its date while something else about it is changed.
        if clean_due_date != existing["due_date"]:
            check_due_date(clean_due_date, city_today(conn))
        if due_cents and (body.bill_type or existing["bill_type"]) == "citation":
            check_citation_amount(due_cents)
        # Money only changes together with a ledger entry, so it can be refunded or voided later.
        prev_paid = existing["amount_paid_cents"] or 0
        new_paid = prev_paid if typed_paid is None else typed_paid
        new_due = (existing["amount_due_cents"] or 0) if due_cents is None else due_cents
        check_covers_paid(due_cents, min(prev_paid, new_paid))
        if body.payment_status == "paid":
            new_paid = max(new_paid, new_due)
        # A utility statement's total also carries a balance that is not a line.
        if (body.bill_type or existing["bill_type"]) != "utility":
            check_line_items(body.line_items, new_due)
        status = _status_after_edit(body.payment_status, existing["payment_status"], new_due, new_paid)
        sets, params = _bill_changes(body, due_cents, new_paid if new_paid != prev_paid else None, status, normalized_dispute)
        params.append(bill_id)
        row = conn.execute(
            sql.SQL("UPDATE municipal_bills SET {} WHERE id = %s RETURNING {}").format(
                sql.SQL(", ").join(sets), sql.SQL(BILL_COLS)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Bill not found")
        decided = existing["dispute_status"] == "contested" and normalized_dispute in _DECISIONS
        given_up = row["payment_status"] == "waived" and existing["payment_status"] in OPEN_BILL_STATUSES
        row, given_back = give_back(conn, row) if given_up else (row, "")
        _ask_before_closing(conn, existing, row, new_paid - prev_paid, decided=decided, but=given_back)
        told = ""
        if new_paid != prev_paid:
            _record_paid_change(conn, bill_id, new_paid - prev_paid, row, body, user["username"])
            # Less than before is a correction, for which there is no receipt.
            told = _send_receipt(conn, row, new_paid - prev_paid, row["payment_method"] or "")
        credit = follow_bill(conn, existing, row)
        if takes_payment(existing):
            go_on_if_paid(conn, row, actor=user["username"])
        if decided:
            told = _email_decision(row, existing, _staff_notes(body.dispute_notes, existing["dispute_notes"]), conn=conn)
        elif given_up:
            told = email_waived(conn, row, given_back)
        told = " ".join(said for said in (told, credit, given_back) if said)
    record_audit(user["username"], "bill.updated", "municipal_bills", bill_id, f"Updated bill {row['reference_number']}")
    return {**row_to_bill(row, include_private=True), "told": told}


@router.patch("/bills/{bill_id}", response_model=BillOut, response_model_exclude_unset=True)
def update_bill(
    bill_id: int,
    body: BillPatchIn,
    user: dict = Depends(require_billing_staff),
):
    return edit_bill(bill_id, body, user)


@router.delete("/bills/{bill_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_bill(bill_id: int, user: dict = Depends(require_billing_staff)):
    require_not_demo_mode("Deleting bills")
    with pool.connection() as conn, conn.transaction():
        lock_utility_accounts(conn, bill_id=bill_id)
        existing = conn.execute(
            f"SELECT {BILL_COLS}, EXISTS (SELECT 1 FROM bill_transactions t WHERE t.bill_id = municipal_bills.id) AS has_transactions "
            "FROM municipal_bills WHERE id = %s FOR UPDATE",
            (bill_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, existing["bill_type"])
        if (existing["payment_status"] or "").lower() in SETTLED_BILL_STATUSES or is_partly_certified(existing):
            raise HTTPException(status_code=409, detail="Cannot delete a bill that is paid, rolled over, or certified to property taxes in whole or in part")
        if (existing["payment_status"] or "").lower() != "unpaid" or existing["has_transactions"] or has_later_payment(existing) or (existing["amount_paid_cents"] or 0) > 0:
            raise HTTPException(
                status_code=409,
                detail="This bill has payment history that must be kept. Waive it, or refund it and cancel the debt, instead of deleting it.",
            )
        ask_to_delete(
            bill_name(existing["bill_type"], existing["reference_number"]),
            because=[f"It is for {format_cents(existing['amount_due_cents'] or 0)}.", give_back(conn, existing, deleted=True)[1]],
        )
        conn.execute("DELETE FROM municipal_bills WHERE id = %s", (bill_id,))
        follow_bill(conn, existing, None)
    record_audit(user["username"], "bill.deleted", "municipal_bills", bill_id, f"Deleted bill {existing['reference_number']}")
    return {"deleted": True}


class RecordPaymentIn(BaseModel):
    payment_amount: str = Field(..., max_length=32)
    payment_method: PaymentMethod = Field(default="check", max_length=64)
    payment_ref: str = Field(default="", max_length=128)


@payment_router.get("/bills/{bill_id}/transactions")
def list_bill_transactions(bill_id: int, user: dict = Depends(require_billing_staff)):
    with pool.connection() as conn:
        brow = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
        if not brow:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, brow[0])
        rows = conn.execute(
            "SELECT id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by, created_at "
            "FROM bill_transactions WHERE bill_id = %s ORDER BY id DESC",
            (bill_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "kind": r["kind"],
            "amount": format_cents(r['amount_cents']),
            "amount_cents": r["amount_cents"],
            "payment_method": r["payment_method"],
            "payment_ref": r["payment_ref"],
            "reason": r["reason"],
            "recorded_by": r["recorded_by"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


def _send_receipt(conn: Conn, row: Row, cents: int, method: str) -> str:
    """Email the payer a receipt, and answer whether they were told."""
    return email_payment_receipt(
        conn, row["payer_email"] or "", bill_name(row["bill_type"], row["reference_number"]), cents, method
    )


def apply_bill_payment(
    conn: Conn,
    bill_id: int,
    pay_cents: int,
    method: str,
    payment_ref: str,
    actor_username: str,
    *,
    notes: str = "",
) -> tuple[Row, str] | None:
    """Record a bill payment with partial-payment status, ledger transaction, utility sync, and audit.

    Asks first when it is more than the bill needs. Gives the bill, and what to say of the receipt.
    """
    lock_before_payment(conn, bill_id)
    lock_utility_accounts(conn, bill_id=bill_id)
    r = conn.execute(
        sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s FOR UPDATE").format(sql.SQL(_BILL_COLS)),
        (bill_id,),
    ).fetchone()
    if not r:
        return None
    cur_status = (r["payment_status"] or "").strip().lower()
    if not takes_payment(r):
        raise HTTPException(status_code=409, detail=f"No payment can be recorded, because this bill is {in_sentence('bill_status', cur_status)}")
    due_cents = r["amount_due_cents"] or 0
    prev_paid = r["amount_paid_cents"] or 0
    if due_cents > 0 or r["bill_type"] == "utility":
        ask_about_overpayment(r["reference_number"], pay_cents, owed_cents(r), where_the_rest_goes(conn, r, pay_cents - owed_cents(r)))
    new_paid = prev_paid + pay_cents
    next_status = open_status(due_cents, new_paid)
    row = returned_row(conn.execute(
        sql.SQL(
            "UPDATE municipal_bills SET "
            "amount_paid_cents = %s, payment_method = %s, payment_ref = %s, "
            "payment_status = %s, "
            "paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) ELSE paid_at END, "
            "notes = COALESCE(NULLIF(%s, ''), notes), "
            "updated_at = now() WHERE id = %s RETURNING {}"
        ).format(sql.SQL(_BILL_COLS)),
        (
            new_paid,
            method,
            payment_ref,
            next_status,
            next_status,
            notes,
            bill_id,
        ),
    ))
    conn.execute(
        "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, recorded_by) "
        "VALUES (%s, 'payment', %s, %s, %s, %s)",
        (bill_id, pay_cents, method, payment_ref, actor_username),
    )
    credit = follow_bill(conn, r, row)
    go_on_if_paid(conn, row, actor=actor_username)
    told = f"{_send_receipt(conn, row, pay_cents, method)} {credit}".strip()
    record_audit(actor_username, "bill.payment_recorded", "municipal_bills", str(bill_id), f"{row['reference_number']}: +{format_cents(pay_cents)} via {method}", conn=conn)
    return row, told


@payment_router.post("/bills/{bill_id}/record-payment")
def record_partial_or_full_payment(
    bill_id: int,
    body: RecordPaymentIn,
    user: dict = Depends(require_billing_staff),
):
    # audit-exempt: _apply_bill_payment calls record_audit()
    pay_cents = require_amount(body.payment_amount, "payment_amount")
    method = body.payment_method
    ref = body.payment_ref.strip()
    with pool.connection() as conn, conn.transaction():
        brow = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
        if not brow:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, brow[0])
        done = apply_bill_payment(
            conn, bill_id, pay_cents, method, ref, user["username"]
        )
        if not done:
            raise HTTPException(status_code=404, detail="Bill not found")
    row, told = done
    return {**row_to_bill(row, include_private=True), "told": told}
