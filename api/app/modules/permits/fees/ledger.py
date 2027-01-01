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


"""Adding to a permit's fee ledger: charges, payments, refunds, waivers and escrow. Changing it is in ``fee_changes``."""
from typing import NamedTuple
from fastapi import Request

from ....audit import record_audit
from ....db import pool
from ....refusals import Conflict, NotFound, Refusal
from ....values.field_errors import field_error
from ....values.dates import date_text
from ....values.money import format_cents
from ....payments.payment_receipts import email_payment_receipt
from ..activity import log_activity
from ..models import FEE_CATEGORIES, FEE_ENTRY_TYPES, FEE_ITEM_STATUSES, FeeEntryIn
from .totals import (
    compute_permit_ledger_cents,
    ensure_quoted_fee_entry,
    escrow_over_released,
    owed_on_fee_line,
    sync_permit_fee_totals,
)
from .questions import (
    ask_before_charging_escrow,
    ask_before_overpaying,
    ask_before_refunding,
    ask_before_replacing_quote,
    ask_before_waiving,
)
from ..notices import (
    build_payment_context,
    notify_permit_staff,
    send_permit_payment_request,
)
from ..applications.whose_permit import resolve_applicant_email
from .credit_notices import tell_applicant_of_credit
from ..access import basic_permit
from ..loading import get_permit_or_404
from ..schema import FINISHED_PERMIT_STATUSES
from ..status.changes import maybe_auto_issue_permit
from ....db.rows import Conn, returned_row
from ....text.words import in_sentence, words_for

# A finished permit takes no new fees. Money received, money returned and waivers are still recorded on it, and so are
# consultants' invoices: they often come after the decision, for work that was done before it.
_SETTLING_ENTRY_TYPES = ("payment", "refund", "escrow_refund", "escrow_charge", "waiver")


def lock_mutable_permit(conn: Conn, permit_id: int, *, settles: bool = False) -> None:
    """Lock the permit, and refuse a new or changed charge when it is finished. `settles` marks what charges nothing."""
    row = conn.execute("SELECT status FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
    if not row:
        raise NotFound("Permit not found")
    status = (row["status"] or "").strip().lower()
    if status in FINISHED_PERMIT_STATUSES and not settles:
        detail = f"Cannot add or change charges on a {in_sentence('permit_status', status)} permit. Payments, refunds and waivers can still be recorded."
        raise Conflict(detail)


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
        raise Refusal("Invalid fee entry type")
    cat = (body.category or "other").strip().lower()
    if cat not in FEE_CATEGORIES:
        raise Refusal("Invalid fee category")
    # A payment, refund, or waiver has already happened, whatever status the client sent.
    # A cost has no status of its own: the totals say what of it the escrow covers.
    forced_status = {"payment": "paid", "refund": "paid", "waiver": "waived", "escrow_charge": "unpaid"}.get(etype)
    item_status = forced_status or body.status.strip().lower() or "unpaid"
    if item_status not in FEE_ITEM_STATUSES:
        raise Refusal("Invalid fee item status")
    desc = body.description.strip()
    return _NewEntry(etype, cat, item_status, desc, body.amount_cents)


def paid_amount(amount_paid_cents: int | None) -> int:
    """The amount staff say was paid. Nothing is marked paid without it."""
    if amount_paid_cents is None:
        raise field_error("Enter the amount paid", "amount_paid_dollars")
    return amount_paid_cents


def _insert_entry(conn: Conn, permit_id: int, entry: _NewEntry, body: FeeEntryIn, username: str) -> int:
    # A fee entered as paid starts unpaid: the payment entered with it decides.
    status = "unpaid" if entry.entry_type == "fee" and entry.status == "paid" else entry.status
    return returned_row(conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, category, description, amount_cents, status, invoice_ref, invoice_date, "
        " payment_method, reference_number, recorded_by, notes, paid_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s = 'paid' THEN now() ELSE NULL END) "
        "RETURNING id",
        (
            permit_id,
            entry.entry_type,
            entry.category,
            entry.description,
            entry.cents,
            status,
            body.invoice_ref.strip(),
            date_text(body.invoice_date, field="invoice_date") or None,
            body.payment_method,
            body.reference_number.strip(),
            username,
            body.notes.strip(),
            status,
        ),
    ))[0]


def require_escrow_covers_releases(conn: Conn, permit_id: int) -> None:
    """No more escrow is given back than was deposited and not charged. The caller's transaction is undone when it would be."""
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s ORDER BY id", (permit_id,)
    ).fetchall()
    over = escrow_over_released(rows)
    if over > 0:
        charged = any(r["entry_type"] == "escrow_charge" for r in rows)
        than = "is left after the consultant costs" if charged else "was deposited"
        raise Refusal(f"Escrow releases would be {format_cents(over)} more than {than}.")


def pay_fee_line(
    conn: Conn, permit_id: int, fee_id: int, cents: int, *, method: str, reference: str, username: str
) -> None:
    """Record what was paid toward one unpaid fee line, and mark the line paid when that covers it."""
    rows = conn.execute(
        "SELECT id, entry_type, category, description, amount_cents, status, paid_fee_id "
        "FROM permit_fee_entries WHERE permit_id = %s ORDER BY id",
        (permit_id,),
    ).fetchall()
    line = next(r for r in rows if r["id"] == fee_id)
    owed = owed_on_fee_line(rows, line, compute_permit_ledger_cents(rows))
    if owed <= 0:
        raise Refusal("Nothing is owed on this fee")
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


def send_receipt(conn: Conn, permit_id: int, cents: int, method: str) -> str:
    """Email the applicant a receipt for money just recorded on their permit, and answer whether they were told."""
    permit = basic_permit(conn, permit_id)
    return email_payment_receipt(conn, resolve_applicant_email(conn, permit), f"permit {permit['permit_number']}", cents, method)


def _announce_entry(
    conn: Conn, permit: dict, entry: _NewEntry, username: str, request: Request | None
) -> None:
    """Tell the permit's staff, and ask the applicant to pay a new fee or cost that leaves a balance."""
    notify_permit_staff(
        "permits_activity",
        permit,
        f"Fee Ledger: {words_for('fee_entry', entry.entry_type)}",
        f"{entry.description} ({format_cents(entry.cents)})",
        username,
        request=request,
        conn=conn,
    )
    summary = permit["fee_summary"]
    # A cost is billed when the escrow does not cover it, and is otherwise only reported.
    billed = entry.entry_type == "escrow_charge" and summary["escrow_shortfall_due_cents"] > 0 and summary["balance_due_cents"] > 0
    if entry.entry_type == "fee" or billed:
        ask_for_payment(conn, permit)
    if not billed:
        tell_applicant_of_credit(conn, permit, entry.entry_type, entry.cents)


def ask_for_payment(conn: Conn, permit: dict) -> None:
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
    if etype == "escrow_charge":
        ask_before_charging_escrow(conn, permit_id, cents)
    if etype in ("refund", "escrow_refund"):
        permit = get_permit_or_404(conn, permit_id)
        unpaid_costs = permit["fee_summary"]["escrow_shortfall_due_cents"]
        if etype == "escrow_refund" and unpaid_costs > 0:
            raise Refusal(f"Escrow can be released once the unpaid consultant costs of {format_cents(unpaid_costs)} are paid or waived.")
        received = permit["fee_summary"]["payments_cents"]
        if etype == "refund" and cents > received:
            raise Refusal(f"Refund is more than the {format_cents(received)} received")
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
        require_escrow_covers_releases(conn, permit_id)
    if paid_cents:
        pay_fee_line(
            conn, permit_id, entry_id, paid_cents,
            method=body.payment_method, reference=body.reference_number, username=username,
        )
    sync_permit_fee_totals(conn, permit_id)
    told = send_receipt(conn, permit_id, cents if etype == "payment" else paid_cents, body.payment_method)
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
    paid_cents = paid_amount(body.amount_paid_cents) if paid_fee else 0
    with pool.connection() as conn, conn.transaction():
        lock_mutable_permit(conn, permit_id, settles=entry.entry_type in _SETTLING_ENTRY_TYPES)
        _ask_before_adding(conn, permit_id, entry)
        told = save_fee_entry(conn, permit_id, body, user["username"], paid_cents=paid_cents)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        _announce_entry(conn, updated, entry, user["username"], request)
    return {**updated, "told": told}
