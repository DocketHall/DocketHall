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


"""Changing what is on a permit's fee ledger: editing and removing an entry, and calculating the fees."""
from fastapi import Request
from pydantic import BaseModel, Field

from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....db import pool
from ....refusals import Conflict, NotFound, Refusal
from ....values.field_errors import field_error
from ....values.money import exact, format_cents, format_dollars, to_cents
from ..activity import log_activity
from ..models import FEE_CATEGORIES, FEE_ITEM_STATUSES, FeeEntryPatch
from .totals import (
    PLAN_REVIEW_PCT,
    add_calculated_fees,
    compute_valuation_fee,
    ensure_quoted_fee_entry,
    plan_review_share,
    remove_superseded_fees,
    reopen_paid_fees,
    sync_permit_fee_totals,
)
from .questions import (
    ask_before_removing,
    ask_before_replacing,
    ask_before_waiving,
)
from ..notices import (
    notify_permit_staff,
)
from .credit_notices import tell_applicant_of_credit, tell_applicant_of_edit
from ..catalog.reading import load_settings
from ..loading import get_permit_or_404
from ..status.changes import maybe_auto_issue_permit
from ....db.rows import Row, require_row
from ....text.words import in_sentence
from ....saving.two_editors import ask_before_overwriting
from .ledger import ask_for_payment, lock_mutable_permit, paid_amount, pay_fee_line, require_escrow_covers_releases, send_receipt

def _require_mutable_fee_entry(entry_type: str, payment_method: str, *, action: str) -> None:
    if (payment_method or "").strip().lower() == "stripe":
        raise Conflict(f"Cannot {action} an online Stripe payment ledger entry")
    if (entry_type or "").strip().lower() in ("payment", "refund"):
        raise Conflict(f"Cannot {action} a paid payment ledger entry. Record a refund to correct it.")


def _amount_marking_paid(body: FeeEntryPatch, marks_paid: bool) -> int:
    """The cents paid, which marking a fee paid needs and no other change takes."""
    if marks_paid:
        return paid_amount(body.amount_paid_cents)
    if body.amount_paid_cents is not None:
        raise field_error("An amount paid is only for a fee being marked paid", "amount_paid_dollars")
    return 0


def _newly_waived(existing: Row, new_cents: int | None, new_status: str | None) -> int:
    """The cents that an edit waives, by raising a waiver or by waiving a fee line."""
    if existing["entry_type"] == "waiver":
        return 0 if new_cents is None else new_cents - existing["amount_cents"]
    is_waived_now = existing["entry_type"] == "fee" and new_status == "waived" and existing["status"] != "waived"
    return existing["amount_cents"] if is_waived_now else 0


def _status_after_edit(existing: Row, new_cents: int | None, new_status: str | None, marks_paid: bool) -> str | None:
    """The status to save. A fee becomes paid only through its payment, and the added part of a paid fee is unpaid."""
    if marks_paid:
        return "unpaid"  # until the payment recorded after it covers it
    raised = new_cents is not None and new_cents > existing["amount_cents"]
    if existing["entry_type"] == "fee" and existing["status"] == "paid" and raised and new_status in (None, "paid"):
        return "unpaid"
    return new_status


def change_fee_entry(permit_id: int, entry_id: int, body: FeeEntryPatch, user: dict, *, request: Request | None = None) -> dict:
    """Change one entry, or mark a fee paid or waived."""
    new_cat = body.category.strip().lower() if body.category is not None else None
    if new_cat is not None and new_cat not in FEE_CATEGORIES:
        raise Refusal("Invalid fee category")
    new_status = body.status.strip().lower() if body.status is not None else None
    if new_status is not None and new_status not in FEE_ITEM_STATUSES:
        raise Refusal("Invalid fee item status")
    new_cents = body.amount_cents
    # Marking a fee paid or waived settles it. A new amount, description or category, or "unpaid", charges anew.
    settles = body.amount_cents is None and body.description is None and new_cat is None and new_status != "unpaid"
    with pool.connection() as conn, conn.transaction():
        lock_mutable_permit(conn, permit_id, settles=settles)
        existing = conn.execute(
            "SELECT entry_type, status, payment_method, amount_cents, description FROM permit_fee_entries "
            "WHERE id = %s AND permit_id = %s FOR UPDATE",
            (entry_id, permit_id),
        ).fetchone()
        if not existing:
            raise NotFound("Fee ledger entry not found")
        _require_mutable_fee_entry(existing["entry_type"], existing["payment_method"], action="modify")
        ask_before_overwriting(conn, "permit_fee_entries", body.model_dump(exclude_none=True), {"id": entry_id})
        marks_paid = existing["entry_type"] == "fee" and existing["status"] != "paid" and new_status == "paid"
        paid_cents = _amount_marking_paid(body, marks_paid)
        ask_before_waiving(conn, permit_id, _newly_waived(existing, new_cents, new_status), existing["description"])
        new_status = _status_after_edit(existing, new_cents, new_status, marks_paid)
        row = conn.execute(
            "UPDATE permit_fee_entries SET "
            "description = COALESCE(%s, description), "
            "amount_cents = COALESCE(%s, amount_cents), "
            "category = COALESCE(%s, category), "
            "status = COALESCE(%s, status), "
            "invoice_ref = COALESCE(%s, invoice_ref), "
            "notes = COALESCE(%s, notes), "
            "paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) WHEN %s IN ('unpaid', 'waived') THEN NULL ELSE paid_at END "
            "WHERE id = %s AND permit_id = %s RETURNING description, amount_cents, status",
            (
                body.description.strip() if body.description is not None else None,
                new_cents,
                new_cat,
                new_status,
                body.invoice_ref.strip() if body.invoice_ref is not None else None,
                body.notes.strip() if body.notes is not None else None,
                new_status,
                new_status,
                entry_id,
                permit_id,
            ),
        ).fetchone()
        if not row:
            raise NotFound("Fee ledger entry not found")
        if marks_paid:
            pay_fee_line(
                conn, permit_id, entry_id, paid_cents,
                method=body.payment_method, reference=body.reference_number, username=user["username"],
            )
            row = require_row(conn.execute(
                "SELECT description, amount_cents, status FROM permit_fee_entries WHERE id = %s", (entry_id,)
            ).fetchone())
        if existing["entry_type"] in ("waiver", "adjustment") and new_cents not in (None, existing["amount_cents"]):
            reopen_paid_fees(conn, permit_id)
        if existing["entry_type"] in ("escrow_deposit", "escrow_refund", "escrow_charge") and new_cents not in (None, existing["amount_cents"]):
            require_escrow_covers_releases(conn, permit_id)
        sync_permit_fee_totals(conn, permit_id)
        told = send_receipt(conn, permit_id, paid_cents, body.payment_method)
        if marks_paid:
            maybe_auto_issue_permit(conn, permit_id, user["username"])
        log_activity(
            conn, permit_id, "Ledger Entry Updated", user["username"], f"{row['description']} ({format_cents(row['amount_cents'])}, {in_sentence('payment_status', row['status'])})",
        )
        record_audit(user["username"], "permits.fee_updated", "permits", permit_id, f"{row['description']} ({format_cents(row['amount_cents'])}, {in_sentence('payment_status', row['status'])})", conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        notify_permit_staff(
            "permits_activity",
            updated,
            "Fee Ledger Entry Updated",
            f"{row['description']} ({format_cents(row['amount_cents'])}, {in_sentence('payment_status', row['status'])})",
            user["username"],
            request=request,
            conn=conn,
        )
        tell_applicant_of_edit(conn, updated, existing, row)
    return {**updated, "told": told}


def remove_fee_entry(permit_id: int, entry_id: int, user: dict, *, request: Request | None = None) -> dict:
    """Take an entry off the ledger."""
    require_not_demo_mode("Deleting permit fee entries")
    with pool.connection() as conn, conn.transaction():
        # A cost is recorded on a finished permit too, so a mistake in one can be taken back there.
        is_cost = conn.execute("SELECT 1 FROM permit_fee_entries WHERE id = %s AND entry_type = 'escrow_charge'", (entry_id,)).fetchone()
        lock_mutable_permit(conn, permit_id, settles=bool(is_cost))
        existing = conn.execute(
            "SELECT entry_type, status, payment_method, description, amount_cents "
            "FROM permit_fee_entries WHERE id = %s AND permit_id = %s FOR UPDATE",
            (entry_id, permit_id),
        ).fetchone()
        if not existing:
            raise NotFound("Fee ledger entry not found")
        _require_mutable_fee_entry(existing["entry_type"], existing["payment_method"], action="delete")
        ask_before_removing(existing)
        takes_back_credit = existing["entry_type"] in ("waiver", "adjustment")
        conn.execute(
            "DELETE FROM permit_fee_entries WHERE id = %s AND permit_id = %s",
            (entry_id, permit_id),
        )
        description, amount_cents = existing["description"], existing["amount_cents"]
        if existing["entry_type"] == "escrow_deposit":
            require_escrow_covers_releases(conn, permit_id)
        if takes_back_credit:
            reopen_paid_fees(conn, permit_id)
        sync_permit_fee_totals(conn, permit_id)
        log_activity(conn, permit_id, "Ledger Entry Removed", user["username"], f"{description} ({format_cents(amount_cents)})")
        record_audit(user["username"], "permits.fee_deleted", "permits", permit_id, f"{description} ({format_cents(amount_cents)})", conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        notify_permit_staff(
            "permits_activity",
            updated,
            "Fee Ledger Entry Removed",
            f"{description} ({format_cents(amount_cents)})",
            user["username"],
            request=request,
            conn=conn,
        )
        tell_applicant_of_credit(conn, updated, existing["entry_type"], amount_cents, change="removed")
    return updated


class FeeCalculateIn(BaseModel):
    valuation_dollars: float = Field(default=0.0, ge=0.0, le=1_000_000_000.0, allow_inf_nan=False)
    square_feet: float = Field(default=0.0, ge=0.0, le=100_000_000.0, allow_inf_nan=False)
    rate_per_sqft: float = Field(default=0.25, ge=0.0, le=100_000.0, allow_inf_nan=False)
    plan_review_pct: float = Field(default=PLAN_REVIEW_PCT, ge=0.0, le=1000.0, allow_inf_nan=False)
    add_to_ledger: bool = False


def calculate_fees(permit_id: int, body: FeeCalculateIn, user: dict, *, request: Request | None = None) -> dict:
    """The permit and plan review fees for a valuation or an area, and when asked, put them on the ledger."""
    val = max(0.0, body.valuation_dollars)
    sqft = max(0.0, body.square_feet)
    if val <= 0 and sqft <= 0:
        raise Refusal("Enter construction valuation or square footage")

    if val > 0:
        with pool.connection() as conn:
            brackets = load_settings(conn)["valuation_brackets"]
        base_cents = compute_valuation_fee(to_cents(val), brackets)
        basis_label = f"Valuation ${val:,.0f}"
    else:
        base_cents = to_cents(exact(sqft) * exact(max(0.01, body.rate_per_sqft)))
        basis_label = f"{sqft:,.0f} sq ft @ {format_dollars(body.rate_per_sqft)}/sq ft"

    plan_review_cents = plan_review_share(base_cents, body.plan_review_pct)
    total_cents = base_cents + plan_review_cents

    if not body.add_to_ledger:
        return {
            "base_fee_dollars": base_cents / 100,
            "plan_review_fee_dollars": plan_review_cents / 100,
            "total_fee_dollars": total_cents / 100,
            "basis": basis_label,
        }

    with pool.connection() as conn, conn.transaction():
        lock_mutable_permit(conn, permit_id)
        ensure_quoted_fee_entry(conn, permit_id, user["username"])  # so that the question names it too
        ask_before_replacing(remove_superseded_fees(conn, permit_id, user["username"]))
        add_calculated_fees(conn, permit_id, base_cents, plan_review_cents, basis_label, body.plan_review_pct, user["username"])
        sync_permit_fee_totals(conn, permit_id)
        log_activity(conn, permit_id, "Calculated Fees Added", user["username"], f"Total {format_cents(total_cents)} ({basis_label})")
        record_audit(user["username"], "permits.fee_calculated", "permits", permit_id, f"Total {format_cents(total_cents)} ({basis_label})", conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        notify_permit_staff(
            "permits_activity",
            updated,
            "Calculated Fees Added",
            f"Total {format_cents(total_cents)} ({basis_label})",
            user["username"],
            request=request,
            conn=conn,
        )
        ask_for_payment(conn, updated)
    return updated
