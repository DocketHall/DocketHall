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

"""Permit fees and receipts."""
from typing import NamedTuple
import re
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...civic_time import city_timezone, city_today
from ...db import pool
from ...field_errors import field_error
from ...money import exact, format_cents, format_dollars, round_dollars
from ...payment_receipts import email_payment_receipt
from .activity import log_activity
from .models import FEE_CATEGORIES, FEE_ENTRY_TYPES, FEE_ITEM_STATUSES, FeeEntryIn, FeeEntryPatch
from .fees import (
    PLAN_REVIEW_PCT,
    add_calculated_fees,
    compute_permit_ledger_cents,
    compute_valuation_fee,
    ensure_quoted_fee_entry,
    owed_on_fee_line,
    plan_review_share,
    remove_superseded_fees,
    reopen_paid_fees,
    sync_permit_fee_totals,
)
from .fee_questions import (
    ask_before_overpaying,
    ask_before_refunding,
    ask_before_removing,
    ask_before_replacing,
    ask_before_replacing_quote,
    ask_before_waiving,
)
from .notices import (
    build_payment_context,
    notify_permit_staff,
    send_permit_payment_request,
)
from .whose_permit import resolve_applicant_email
from .credit_notices import tell_applicant_of_credit, tell_applicant_of_edit
from .loading import check_permit_access, get_permit_or_404, load_settings
from .printed import money_was_received
from .schema import FINISHED_PERMIT_STATUSES
from .status_changes import maybe_auto_issue_permit
from ...pdf.letterhead import letterhead_html
from ...pdf.ua import data_table_html, esc, kv_table_html, render_pdf_ua
from ...rows import Conn, Row, require_row, returned_row
from ...pdf.file_names import named_for_title
from ...words import in_sentence, words_for
from ...dates import day_in_words, in_words
from ...two_editors import ask_before_overwriting

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()


# A finished permit takes no new charges. Money received, money returned and waivers are still recorded on it.
_SETTLING_ENTRY_TYPES = ("payment", "refund", "escrow_refund", "waiver")


def _lock_mutable_permit(conn: Conn, permit_id: int, *, settles: bool = False) -> None:
    """Lock the permit, and refuse a new or changed charge when it is finished. `settles` marks what charges nothing."""
    row = conn.execute("SELECT status FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    status = (row["status"] or "").strip().lower()
    if status in FINISHED_PERMIT_STATUSES and not settles:
        detail = f"Cannot add or change charges on a {in_sentence('permit_status', status)} permit. Payments, refunds and waivers can still be recorded."
        raise HTTPException(status_code=409, detail=detail)


def _require_mutable_fee_entry(entry_type: str, payment_method: str, *, action: str) -> None:
    if (payment_method or "").strip().lower() == "stripe":
        raise HTTPException(status_code=409, detail=f"Cannot {action} an online Stripe payment ledger entry")
    if (entry_type or "").strip().lower() in ("payment", "refund"):
        raise HTTPException(status_code=409, detail=f"Cannot {action} a paid payment ledger entry. Record a refund to correct it.")


class _NewEntry(NamedTuple):
    """A ledger entry as it will be saved."""

    entry_type: str
    category: str
    status: str
    description: str
    cents: int


def _read_new_entry(body: FeeEntryIn) -> _NewEntry:
    etype = body.entry_type.strip().lower()
    if etype not in FEE_ENTRY_TYPES:
        raise HTTPException(status_code=400, detail="Invalid fee entry type")
    cat = (body.category or "other").strip().lower()
    if cat not in FEE_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid fee category")
    # A payment, refund, or waiver has already happened, whatever status the client sent.
    forced_status = {"payment": "paid", "refund": "paid", "waiver": "waived"}.get(etype)
    item_status = forced_status or body.status.strip().lower() or "unpaid"
    if item_status not in FEE_ITEM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid fee item status")
    desc = body.description.strip()
    return _NewEntry(etype, cat, item_status, desc, body.amount_cents)


def _paid_cents(amount_paid_cents: int | None) -> int:
    """The amount staff say was paid. Nothing is marked paid without it."""
    if amount_paid_cents is None:
        raise field_error("Enter the amount paid", "amount_paid_dollars")
    return amount_paid_cents


def _insert_entry(conn: Conn, permit_id: int, entry: _NewEntry, body: FeeEntryIn, username: str) -> int:
    # A fee entered as paid starts unpaid: the payment entered with it decides.
    status = "unpaid" if entry.entry_type == "fee" and entry.status == "paid" else entry.status
    return returned_row(conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, category, description, amount_cents, status, invoice_ref, "
        " payment_method, reference_number, recorded_by, notes, paid_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s = 'paid' THEN now() ELSE NULL END) "
        "RETURNING id",
        (
            permit_id,
            entry.entry_type,
            entry.category,
            entry.description,
            entry.cents,
            status,
            body.invoice_ref.strip(),
            body.payment_method,
            body.reference_number.strip(),
            username,
            body.notes.strip(),
            status,
        ),
    ))[0]


def _require_escrow_covers_releases(conn: Conn, permit_id: int) -> None:
    """No more escrow is given back than was deposited. The caller's transaction is undone when it would be."""
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s", (permit_id,)
    ).fetchall()
    totals = compute_permit_ledger_cents(rows)
    over = totals["escrow_refunded_cents"] - totals["escrow_deposited_cents"]
    if over > 0:
        raise HTTPException(
            status_code=400, detail=f"Escrow releases would be {format_cents(over)} more than was deposited.",
        )


def _pay_fee_line(
    conn: Conn, permit_id: int, fee_id: int, cents: int, *, method: str, reference: str, username: str
) -> None:
    """Record what was paid toward one unpaid fee line, and mark the line paid when that covers it."""
    rows = conn.execute(
        "SELECT id, entry_type, category, description, amount_cents, status, paid_fee_id "
        "FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()
    line = next(r for r in rows if r["id"] == fee_id)
    owed = owed_on_fee_line(rows, line, compute_permit_ledger_cents(rows)["balance_due_cents"])
    if owed <= 0:
        raise HTTPException(status_code=400, detail="Nothing is owed on this fee")
    if cents > owed:
        raise field_error(
            f"Only {format_cents(owed)} is owed on this fee. Record a larger payment as Payment Received.",
            "amount_paid_dollars",
        )
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, category, description, amount_cents, payment_method, reference_number, "
        " recorded_by, status, paid_at, paid_fee_id) "
        "VALUES (%s, 'payment', %s, %s, %s, %s, %s, %s, 'paid', now(), %s)",
        (permit_id, line["category"], f"Payment for {line['description']}", cents, method.strip(), reference.strip(), username, fee_id),
    )
    if cents == owed:
        conn.execute("UPDATE permit_fee_entries SET status = 'paid', paid_at = now() WHERE id = %s", (fee_id,))


def _send_receipt(conn: Conn, permit_id: int, cents: int, method: str) -> str:
    """Email the applicant a receipt for money just recorded on their permit, and answer whether they were told."""
    permit = get_permit_or_404(conn, permit_id)
    return email_payment_receipt(conn, resolve_applicant_email(conn, permit), f"permit {permit['permit_number']}", cents, method)


def _announce_entry(
    conn: Conn, permit: dict, entry: _NewEntry, username: str, request: Request | None
) -> None:
    """Tell the permit's staff, and ask the applicant to pay a new fee that leaves a balance."""
    notify_permit_staff(
        "permits_activity",
        permit,
        f"Fee Ledger: {words_for('fee_entry', entry.entry_type)}",
        f"{entry.description} ({format_cents(entry.cents)})",
        username,
        request=request,
        conn=conn,
    )
    if entry.entry_type == "fee":
        _ask_for_payment(conn, permit)
    tell_applicant_of_credit(conn, permit, entry.entry_type, entry.cents)


def _ask_for_payment(conn: Conn, permit: dict) -> None:
    """Email the applicant what is now owed, when a new charge leaves a balance the city can take."""
    applicant_email = resolve_applicant_email(conn, permit)
    pay_ctx = build_payment_context(conn, permit)
    send_permit_payment_request(applicant_email, permit, pay_ctx, conn=conn)


def _ask_before_adding(conn: Conn, permit_id: int, entry: _NewEntry) -> None:
    etype, cents = entry.entry_type, entry.cents
    if etype == "fee":
        ask_before_replacing_quote(conn, permit_id, entry.description, cents)
    if etype == "payment":
        ask_before_overpaying(conn, permit_id, cents)
    if etype == "waiver":
        ask_before_waiving(conn, permit_id, cents)
    if etype in ("refund", "escrow_refund"):
        permit = get_permit_or_404(conn, permit_id)
        received = permit["fee_summary"]["payments_cents"]
        if etype == "refund" and cents > received:
            raise HTTPException(status_code=400, detail=f"Refund is more than the {format_cents(received)} received")
        ask_before_refunding(conn, permit, "a refund" if etype == "refund" else "an escrow refund", cents)


def save_fee_entry(
    conn: Conn, permit_id: int, body: FeeEntryIn, username: str, *, paid_cents: int = 0, may_issue: bool = True
) -> str:
    """Write one entry to the ledger, with everything that follows from it, and answer whether the applicant got a receipt.

    Everything that waives, charges or receives money by hand ends here. The caller has locked the permit and asked.
    """
    entry = _read_new_entry(body)
    etype, desc, cents = entry.entry_type, entry.description, entry.cents
    if etype != "fee":
        ensure_quoted_fee_entry(conn, permit_id, username)
    entry_id = _insert_entry(conn, permit_id, entry, body, username)
    if etype == "escrow_refund":
        _require_escrow_covers_releases(conn, permit_id)
    if paid_cents:
        _pay_fee_line(
            conn, permit_id, entry_id, paid_cents,
            method=body.payment_method, reference=body.reference_number, username=username,
        )
    sync_permit_fee_totals(conn, permit_id)
    told = _send_receipt(conn, permit_id, cents if etype == "payment" else paid_cents, body.payment_method)
    if may_issue and (etype in ("payment", "waiver") or paid_cents):
        maybe_auto_issue_permit(conn, permit_id, username)
    log_activity(conn, permit_id, f"Ledger: {words_for('fee_entry', etype)}", username, f"{desc} ({format_cents(cents)})")
    record_audit(username, f"permits.fee_{etype}", "permits", permit_id, f"{desc} ({format_cents(cents)})", conn=conn)
    return told


def record_fee_entry(
    permit_id: int,
    body: FeeEntryIn,
    user: dict,
    *,
    request: Request | None = None,
) -> dict:
    """Add a fee, payment, refund, waiver or adjustment to a permit, and tell staff and the applicant."""
    entry = _read_new_entry(body)
    paid_fee = entry.entry_type == "fee" and entry.status == "paid"
    if body.amount_paid_cents is not None and not paid_fee:
        raise field_error("An amount paid is only for a fee marked paid", "amount_paid_dollars")
    paid_cents = _paid_cents(body.amount_paid_cents) if paid_fee else 0
    with pool.connection() as conn, conn.transaction():
        _lock_mutable_permit(conn, permit_id, settles=entry.entry_type in _SETTLING_ENTRY_TYPES)
        _ask_before_adding(conn, permit_id, entry)
        told = save_fee_entry(conn, permit_id, body, user["username"], paid_cents=paid_cents)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        _announce_entry(conn, updated, entry, user["username"], request)
    return {**updated, "told": told}


@router.post("/{permit_id}/fees", status_code=201)
def add_fee_entry(
    permit_id: int,
    body: FeeEntryIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: save_fee_entry() calls record_audit()
    return record_fee_entry(permit_id, body, user, request=request)


def _amount_marking_paid(body: FeeEntryPatch, marks_paid: bool) -> int:
    """The cents paid, which marking a fee paid needs and no other change takes."""
    if marks_paid:
        return _paid_cents(body.amount_paid_cents)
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


@router.patch("/{permit_id}/fees/{entry_id}")
def update_fee_entry(
    permit_id: int,
    entry_id: int,
    body: FeeEntryPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    new_cat = body.category.strip().lower() if body.category is not None else None
    if new_cat is not None and new_cat not in FEE_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid fee category")
    new_status = body.status.strip().lower() if body.status is not None else None
    if new_status is not None and new_status not in FEE_ITEM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid fee item status")
    new_cents = body.amount_cents
    # Marking a fee paid or waived settles it. A new amount, description or category, or "unpaid", charges anew.
    settles = body.amount_cents is None and body.description is None and new_cat is None and new_status != "unpaid"
    with pool.connection() as conn, conn.transaction():
        _lock_mutable_permit(conn, permit_id, settles=settles)
        existing = conn.execute(
            "SELECT entry_type, status, payment_method, amount_cents, description FROM permit_fee_entries "
            "WHERE id = %s AND permit_id = %s FOR UPDATE",
            (entry_id, permit_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Fee ledger entry not found")
        _require_mutable_fee_entry(existing["entry_type"], existing["payment_method"], action="modify")
        ask_before_overwriting(conn, "permit_fee_entries", body.model_dump(exclude_none=True), {"id": entry_id}, logged=("permits", permit_id))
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
            raise HTTPException(status_code=404, detail="Fee ledger entry not found")
        if marks_paid:
            _pay_fee_line(
                conn, permit_id, entry_id, paid_cents,
                method=body.payment_method, reference=body.reference_number, username=user["username"],
            )
            row = require_row(conn.execute(
                "SELECT description, amount_cents, status FROM permit_fee_entries WHERE id = %s", (entry_id,)
            ).fetchone())
        if existing["entry_type"] in ("waiver", "adjustment") and new_cents not in (None, existing["amount_cents"]):
            reopen_paid_fees(conn, permit_id)
        if existing["entry_type"] in ("escrow_deposit", "escrow_refund") and new_cents not in (None, existing["amount_cents"]):
            _require_escrow_covers_releases(conn, permit_id)
        sync_permit_fee_totals(conn, permit_id)
        told = _send_receipt(conn, permit_id, paid_cents, body.payment_method)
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


@router.delete("/{permit_id}/fees/{entry_id}")
def delete_fee_entry(
    permit_id: int,
    entry_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting permit fee entries")
    with pool.connection() as conn, conn.transaction():
        _lock_mutable_permit(conn, permit_id)
        existing = conn.execute(
            "SELECT entry_type, status, payment_method, description, amount_cents "
            "FROM permit_fee_entries WHERE id = %s AND permit_id = %s FOR UPDATE",
            (entry_id, permit_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Fee ledger entry not found")
        _require_mutable_fee_entry(existing["entry_type"], existing["payment_method"], action="delete")
        ask_before_removing(existing)
        takes_back_credit = existing["entry_type"] in ("waiver", "adjustment")
        conn.execute(
            "DELETE FROM permit_fee_entries WHERE id = %s AND permit_id = %s",
            (entry_id, permit_id),
        )
        description, amount_cents = existing["description"], existing["amount_cents"]
        if existing["entry_type"] == "escrow_deposit":
            _require_escrow_covers_releases(conn, permit_id)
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


@router.get("/{permit_id}/receipt")
def get_permit_receipt_pdf(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = get_permit_or_404(conn, permit_id)
        letterhead = letterhead_html(conn)
    check_permit_access(permit, user)

    meta_rows = [
        ("Applicant", permit["applicant_name"] or "Not recorded"),
        ("Property Address", permit["property_address"] or "Not recorded"),
        ("Permit Type / Use", f"{permit['permit_type_name']} — {permit['permit_use_name']}"),
        ("Overall Payment Status", permit["payment_text"]),
    ]
    entries = permit.get("fee_entries") or []
    summary = permit["fee_summary"]
    # Not a receipt until the city has received something.
    title = "Payment Receipt" if money_was_received(summary) else "Fee Statement"
    ledger_html = ""
    if entries:
        tz = city_timezone()
        t_rows = [
            [
                day_in_words(e.get("created_at"), tz) or "Not recorded",
                words_for("fee_entry", e["entry_type"]),
                e["description"],
                " / ".join(x for x in (words_for("payment_method", e.get("payment_method")), e.get("reference_number")) if x) or "None",
                format_cents(e['amount_cents']),
            ]
            for e in entries
        ]
        ledger_html = (
            "<h2>Itemized Fee &amp; Escrow Ledger</h2>"
            + data_table_html(["Date", "Type", "Description", "Method / Ref", "Amount"], t_rows, row_header=2)
        )
    sum_rows = [
        ("Total Fees Assessed", format_cents(summary.get('fees_assessed_cents', 0))),
        ("Waivers / Credits", format_cents(summary.get('waivers_cents', 0))),
        ("Payments Received", format_cents(summary.get('payments_cents', 0))),
        ("Balance Due", format_cents(summary.get('balance_due_cents', 0))),
        *([("Not Collected", format_cents(summary['not_collected_cents']))] if summary["not_collected_cents"] else []),
        *([("Overpaid", format_cents(summary['overpaid_cents']))] if summary.get("overpaid_cents") else []),
        ("Escrow Still Due", format_cents(summary.get('escrow_due_cents', 0))),
        ("Escrow Deposited", format_cents(summary.get('escrow_deposited_cents', 0))),
        ("Escrow Refunded / Released", format_cents(summary.get('escrow_refunded_cents', 0))),
        ("Current Escrow Held", format_cents(summary.get('escrow_held_cents', 0))),
    ]
    body = (
        f"{letterhead}<h1>{title}</h1>"
        f'<p class="meta">Permit Number: <strong>{esc(permit['permit_number'] or "")}</strong> · Printed: {in_words(city_today())}</p>'
        f"{kv_table_html(meta_rows, caption='Permit Details')}"
        f"{ledger_html}"
        "<h2>Summary</h2>"
        f"{kv_table_html(sum_rows)}"
    )
    pdf_bytes = render_pdf_ua(f"{title} — {permit['permit_number'] or permit_id}", body)
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, f"{safe_pnum}-{title.lower().replace(' ', '-')}"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


class FeeCalculateIn(BaseModel):
    valuation_dollars: float = Field(default=0.0, ge=0.0, le=1_000_000_000.0, allow_inf_nan=False)
    square_feet: float = Field(default=0.0, ge=0.0, le=100_000_000.0, allow_inf_nan=False)
    rate_per_sqft: float = Field(default=0.25, ge=0.0, le=100_000.0, allow_inf_nan=False)
    plan_review_pct: float = Field(default=PLAN_REVIEW_PCT, ge=0.0, le=1000.0, allow_inf_nan=False)
    add_to_ledger: bool = False


@router.post("/{permit_id}/fees/calculate")
def calculate_permit_fees(
    permit_id: int,
    body: FeeCalculateIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Calculate building permit + plan review fees from construction valuation or square footage."""
    val = max(0.0, body.valuation_dollars)
    sqft = max(0.0, body.square_feet)
    if val <= 0 and sqft <= 0:
        raise HTTPException(status_code=400, detail="Enter construction valuation or square footage")

    if val > 0:
        with pool.connection() as conn:
            brackets = load_settings(conn)["valuation_brackets"]
        base_fee = compute_valuation_fee(val, brackets)
        basis_label = f"Valuation ${val:,.0f}"
    else:
        base_fee = round_dollars(exact(sqft) * exact(max(0.01, body.rate_per_sqft)))
        basis_label = f"{sqft:,.0f} sq ft @ {format_dollars(body.rate_per_sqft)}/sq ft"

    plan_review_fee = plan_review_share(base_fee, body.plan_review_pct)
    total_fee = round_dollars(base_fee + plan_review_fee)

    if not body.add_to_ledger:
        return {
            "base_fee_dollars": base_fee,
            "plan_review_fee_dollars": plan_review_fee,
            "total_fee_dollars": total_fee,
            "basis": basis_label,
        }

    with pool.connection() as conn, conn.transaction():
        _lock_mutable_permit(conn, permit_id)
        ensure_quoted_fee_entry(conn, permit_id, user["username"])  # so that the question names it too
        ask_before_replacing(remove_superseded_fees(conn, permit_id, user["username"]))
        add_calculated_fees(conn, permit_id, base_fee, plan_review_fee, basis_label, body.plan_review_pct, user["username"])
        sync_permit_fee_totals(conn, permit_id)
        log_activity(conn, permit_id, "Calculated Fees Added", user["username"], f"Total {format_dollars(total_fee)} ({basis_label})")
        record_audit(user["username"], "permits.fee_calculated", "permits", permit_id, f"Total {format_dollars(total_fee)} ({basis_label})", conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        notify_permit_staff(
            "permits_activity",
            updated,
            "Calculated Fees Added",
            f"Total {format_dollars(total_fee)} ({basis_label})",
            user["username"],
            request=request,
            conn=conn,
        )
        _ask_for_payment(conn, updated)
    return updated
