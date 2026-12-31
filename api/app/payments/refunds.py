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

"""Refunds, reopened bills and payments that could not be applied."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..saving.ask_first import ask_first
from ..audit import record_audit
from ..auth.roles import has_permission
from ..db import pool
from ..values.money import format_cents, require_amount
from ..messages.told import who_is_told
from .account_balances import follow_bill, lock_utility_accounts
from .bill_kinds import bill_name
from .bill_fields import PaymentMethod
from .carried_debt import give_back
from .bill_status import GIVEN_UP_BILL_STATUSES, OPEN_BILL_STATUSES, open_status, unpaid_cents
from . import bill_queries, stripe_queries
from .transaction_queries import add_transaction, last_payment
from .bills import bill_types_allowed_for, require_bill_type_permission, require_billing_staff, row_to_bill, apply_bill_payment
from .stripe_api import load_stripe_row
from ..answers import OkOut
from .models import BillOut, UnappliedPaymentOut
from ..text.words import in_sentence


router = APIRouter()

class RefundIn(BaseModel):
    refund_amount: str = Field(..., max_length=32)
    refund_method: PaymentMethod = Field(default="check", max_length=64)
    refund_ref: str = Field(default="", max_length=128)
    reason: str = Field(default="", max_length=500)
    cancel_debt: bool = Field(default=False, description="Close the bill as refunded instead of reopening the debt")


@router.post("/bills/{bill_id}/refund", response_model=BillOut, response_model_exclude_unset=True)
def record_bill_refund(
    bill_id: int,
    body: RefundIn,
    user: dict = Depends(require_billing_staff),
):
    refund_cents = require_amount(body.refund_amount, "refund_amount")
    method = body.refund_method
    ref = body.refund_ref.strip()
    reason = body.reason.strip()
    with pool.connection() as conn, conn.transaction():
        lock_utility_accounts(conn, bill_id=bill_id)
        r = bill_queries.lock_bill(conn, bill_id)
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, r["bill_type"])
        cur_status = (r["payment_status"] or "").strip().lower()
        if cur_status == "certified_to_tax":
            raise HTTPException(status_code=409, detail="Cannot refund a bill certified to county property taxes")
        if cur_status == "rolled_over":
            raise HTTPException(status_code=409, detail="Cannot refund a rolled-over bill")
        due_cents = r["amount_due_cents"] or 0
        prev_paid = r["amount_paid_cents"] or 0
        if prev_paid <= 0:
            raise HTTPException(status_code=400, detail="No recorded payments to refund")
        if refund_cents > prev_paid:
            raise HTTPException(status_code=400, detail="Refund amount exceeds amount paid")
        new_paid = prev_paid - refund_cents
        if body.cancel_debt and new_paid > 0:
            raise HTTPException(status_code=400, detail="Only a full refund can also cancel the bill")
        if cur_status == "waived":
            next_status = "waived"
        elif body.cancel_debt:
            next_status = "refunded"
        else:
            next_status = open_status(due_cents, new_paid)
        row = bill_queries.save_refund(conn, bill_id, paid_cents=new_paid, status=next_status)
        row, given_back = give_back(conn, row) if next_status in GIVEN_UP_BILL_STATUSES else (row, "")
        credit = follow_bill(conn, r, row)
        ask_first(
            "refund_bill",
            f"Record a refund of {format_cents(refund_cents)} on {bill_name(row['bill_type'], row['reference_number'])}?",
            because=[
                f"The payer will owe {format_cents(unpaid_cents(row))} on it."
                if next_status in OPEN_BILL_STATUSES else "Nothing will be owed on it.",
                given_back,
                credit,
                "This only records the refund. Return the money yourself.",
            ],
            button="Record refund",
            danger=True,
        )
        add_transaction(
            conn, bill_id, "refund", refund_cents, method=method, payment_ref=ref, username=user["username"], reason=reason
        )
        record_audit(user["username"], "bill.refund_recorded", "municipal_bills", str(bill_id), f"{row['reference_number']}: -{format_cents(refund_cents)} via {method} ({reason or 'refund'}); bill is now {next_status}", conn=conn)
    return row_to_bill(row, include_private=True)


@router.post("/bills/{bill_id}/reopen", response_model=BillOut, response_model_exclude_unset=True)
def reopen_bill(bill_id: int, user: dict = Depends(require_billing_staff)):
    """Undo a mistaken paid, waived or refunded status. The last manual payment on a paid bill is voided."""
    with pool.connection() as conn, conn.transaction():
        lock_utility_accounts(conn, bill_id=bill_id)
        r = bill_queries.lock_bill(conn, bill_id)
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, r["bill_type"])
        cur_status = (r["payment_status"] or "").strip().lower()
        if cur_status not in ("paid", "waived", "refunded"):
            raise HTTPException(status_code=409, detail=f"This bill cannot be reopened, because it is {in_sentence('bill_status', cur_status)}")
        due_cents = r["amount_due_cents"] or 0
        paid_cents = r["amount_paid_cents"] or 0
        void_cents, last = 0, None
        if cur_status == "paid" and paid_cents > 0:
            last = last_payment(conn, bill_id)
            if last and last["payment_method"] == "stripe":
                raise HTTPException(status_code=409, detail="This bill was paid online. Record a refund instead of reopening it.")
            if last and last["kind"] == "moved_in":
                raise HTTPException(status_code=409, detail="This bill was paid on a later statement. Record a refund instead of reopening it.")
            # Bills settled before payments were recorded have no ledger entry to void.
            void_cents = min(last["amount_cents"], paid_cents) if last else paid_cents
            paid_cents -= void_cents
            if open_status(due_cents, paid_cents) == "paid":
                raise HTTPException(status_code=409, detail="Earlier payments still cover this bill. Record a refund instead.")
        next_status = open_status(due_cents, paid_cents)
        undecided = r["dispute_status"] in ("dismissed", "waived")
        # A bill from before payments were kept has no amount paid, and stays without one.
        kept_cents = paid_cents if paid_cents or r["amount_paid_cents"] is not None else None
        row = bill_queries.reopen_bill(conn, bill_id, paid_cents=kept_cents, status=next_status)
        credit = follow_bill(conn, r, row)
        reason = ask_first(
            "reopen_bill",
            f"Reopen {bill_name(r['bill_type'], r['reference_number'])}?",
            because=[
                f"The payment of {format_cents(void_cents)} recorded by staff will be voided." if void_cents else "",
                f"{format_cents(max(0, due_cents - paid_cents))} will be owed again.",
                "The decision to drop it no longer counts. It can be contested again, and late fees can be added." if undecided else "",
                credit,
            ],
            button="Reopen bill",
            reason="Why is it reopened?",
        )
        if void_cents:
            add_transaction(
                conn, bill_id, "void", void_cents, method=last["payment_method"] if last else "",
                payment_ref=last["payment_ref"] if last else "", username=user["username"], reason=reason,
            )
        record_audit(
            user["username"], "bill.reopened", "municipal_bills", str(bill_id),
            f"{row['reference_number']}: {in_sentence('bill_status', cur_status)} -> {in_sentence('bill_status', next_status)}, voided {format_cents(void_cents)}{', decision on the contest cleared' if undecided else ''} ({reason})", conn=conn,
        )
    return row_to_bill(row, include_private=True)


def can_see_payment(user: dict, item_type: str, bill_type: str) -> bool:
    """Whether this user handles online payments for an item of this kind that need attention."""
    if has_permission(user, "billing.manage"):
        return True
    return item_type == "bill" and bill_type in bill_types_allowed_for(user)


@router.get("/unapplied", response_model=list[UnappliedPaymentOut], response_model_exclude_unset=True)
def list_unapplied_payments(user: dict = Depends(require_billing_staff)):
    """Online payments that were captured but could not be credited, waiting for staff."""
    with pool.connection() as conn:
        rows = stripe_queries.open_held_payments(conn)
    return [
        {
            "id": r["id"],
            "session_id": r["session_id"],
            "item_type": r["item_type"],
            "item_id": r["item_id"],
            "bill_type": r["bill_type"],
            "reference_number": r["reference_number"],
            "amount": format_cents(r['amount_cents']),
            "amount_cents": r["amount_cents"],
            "currency": r["currency"],
            "reason": r["reason"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
        if can_see_payment(user, r["item_type"], r["bill_type"])
    ]


class ResolveUnappliedIn(BaseModel):
    action: Literal["apply_to_bill", "refunded", "other"]
    reference_number: str = Field(default="", max_length=64)
    note: str = Field(default="", max_length=500)


def _ask_to_settle(title: str, consequence: str, *, button: str) -> None:
    """A settled payment never comes back to the list."""
    ask_first("settle_payment", title, because=[consequence, "This cannot be undone."], button=button, danger=True)


@router.post("/unapplied/{payment_id}/resolve", response_model=OkOut, response_model_exclude_unset=True)
def resolve_unapplied_payment(
    payment_id: int, body: ResolveUnappliedIn, user: dict = Depends(require_billing_staff)
):
    """Credit a held payment to a bill, or record how it was settled outside DocketHall."""
    note = body.note.strip()
    if body.action == "other" and not note:
        raise HTTPException(status_code=400, detail="Enter a note explaining how this payment was handled")
    with pool.connection() as conn, conn.transaction():
        held = stripe_queries.lock_held_payment(conn, payment_id)
        if not held or not can_see_payment(user, held["item_type"], held["bill_type"]):
            raise HTTPException(status_code=404, detail="Payment not found")
        if held["status"] != "open":
            raise HTTPException(status_code=409, detail="This payment has already been handled")
        if body.action == "apply_to_bill":
            if held["currency"] and held["currency"] != load_stripe_row(conn)["currency"]:
                raise HTTPException(status_code=409, detail=f"This payment was made in {held['currency'].upper()}. Refund it in Stripe.")
            bill = bill_queries.bill_with_reference(conn, body.reference_number.strip())
            if not bill:
                raise HTTPException(status_code=404, detail="No bill has that reference number")
            require_bill_type_permission(user, bill["bill_type"])
            _ask_to_settle(
                f"Apply the online payment of {format_cents(held['amount_cents'])} to {bill_name(bill['bill_type'], bill['reference_number'])}?",
                who_is_told(conn, [bill["payer_email"]], "a receipt"),
                button="Apply payment",
            )
            credited = apply_bill_payment(
                conn, bill["id"], held["amount_cents"], "stripe", held["session_id"], user["username"]
            )
            if not credited:  # deleted at the same moment
                raise HTTPException(status_code=404, detail="No bill has that reference number")
            note = f"Applied to {bill['reference_number']}. {note}".strip()
        else:
            _ask_to_settle(
                f"Take the online payment of {format_cents(held['amount_cents'])} off this list?",
                "No bill is credited and no money is returned.",
                button="Take it off the list",
            )
        stripe_queries.settle_held_payment(conn, payment_id, body.action, note, user["username"])
        record_audit(
            user["username"], "payment.unapplied_resolved", "unapplied_payments", str(payment_id),
            f"{format_cents(held['amount_cents'])}: {body.action} {note}".strip(), conn=conn,
        )
    return {"ok": True}
