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

"""Paying for a permit online: who may pay, what is owed, and crediting the payment."""
from __future__ import annotations

from fastapi import HTTPException

from ....auth.roles import has_permission
from ....auth.sessions import in_person
from ....text.stand_ins import STRIPE, SYSTEM
from ....values.money import format_cents
from ....registry.payable import UNDERPAID, Charge, PayableItem, PayableKind
from ....registry import is_module_enabled
from ....db.rows import Conn
from ..activity import log_activity
from ..status import changes as status_changes
from .totals import compute_permit_ledger_cents, ensure_quoted_fee_entry, sync_permit_fee_totals, with_quoted_fee
from ..access import check_permit_access
from ..applications.whose_permit import resolve_applicant_email
from ..schema import UNCREDITED_PERMIT_STATUSES, UNPAYABLE_PERMIT_STATUSES
from ....text.words import in_sentence


def permit_balance_cents(conn: Conn, permit_id: int, quoted_cents: int | None) -> int:
    """Compute remaining payable balance in cents from permit_fee_entries (or the quoted fee)."""
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()

    return compute_permit_ledger_cents(with_quoted_fee(rows, quoted_cents, "unpaid"))["balance_due_cents"]


def _mark_permit_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> int | None:
    """Credit a permit's fees, in full or in part. None if it can no longer be paid."""
    prev = conn.execute(
        "SELECT fee_amount_cents FROM permits "
        "WHERE id = %s AND payment_status = 'unpaid' "
        "AND status <> ALL(%s) "
        "FOR UPDATE",
        (item_id, list(UNCREDITED_PERMIT_STATUSES)),
    ).fetchone()
    if not prev:
        return None
    balance = permit_balance_cents(conn, item_id, prev["fee_amount_cents"])
    received = paid_amount_cents if paid_amount_cents is not None else balance
    if received <= 0:  # never mark a permit paid with no money to record
        raise HTTPException(status_code=400, detail=UNDERPAID)
    ensure_quoted_fee_entry(conn, item_id, SYSTEM)
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
        "VALUES (%s, 'payment', 'Online payment via Stripe', %s, 'stripe', %s, %s, 'paid', now())",
        (item_id, received, session_id, STRIPE),
    )
    sync_permit_fee_totals(conn, item_id)
    if received >= balance:
        log_activity(conn, item_id, "Payment Received", STRIPE, f"Paid online via Stripe ({session_id})")
        status_changes.maybe_auto_issue_permit(conn, item_id, STRIPE)
    else:
        log_activity(
            conn, item_id, "Partial Payment Received", STRIPE,
            f"Partial payment ({format_cents(received)}) received online via Stripe ({session_id})",
        )
    return item_id


def _refuse_unpayable_permit(payment_status: str, status: str | None) -> None:
    if payment_status == "paid":
        raise HTTPException(status_code=400, detail="This permit fee is already paid")
    if payment_status == "waived":
        raise HTTPException(status_code=400, detail="This permit fee has been waived")
    if payment_status != "unpaid":
        raise HTTPException(status_code=400, detail=f"Cannot pay a permit with payment status '{in_sentence('payment_status', payment_status)}'")
    if (status or "").strip().lower() == "draft":
        raise HTTPException(status_code=400, detail="Submit this permit application before paying its fee")
    if (status or "").strip().lower() in UNPAYABLE_PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail=f"Cannot pay a {in_sentence('permit_status', status)} permit")


def _permit_charge(conn: Conn, item_id: int, _reference_number: str, user: dict | None, base: str) -> Charge:
    """A permit's balance, for its applicant or permit staff."""
    if not is_module_enabled("permits"):
        raise HTTPException(status_code=404, detail="Permits module is disabled")
    if not user or not (in_person(user) or has_permission(user, "permits.manage")):
        raise HTTPException(status_code=401, detail="Sign in required to pay permit fee")
    row = conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, fee_amount_cents, payment_status, applicant_user_id, status "
        "FROM permits WHERE id = %s",
        (item_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    check_permit_access(row, user)
    _refuse_unpayable_permit(row["payment_status"], row["status"])
    cents = permit_balance_cents(conn, item_id, row["fee_amount_cents"])
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar fee amount is set on this permit")
    desc = f"Permit {row['permit_number']} — {row['permit_type_name']}: {row['permit_use_name']}"
    success_url = f"{base}/app?payment=success&session_id={{CHECKOUT_SESSION_ID}}#my-permits"
    cancel_url = f"{base}/app?payment=cancelled#my-permits"
    return Charge(cents, desc, success_url, cancel_url)


def _describe_permit(conn: Conn, permit_id: int) -> PayableItem | None:
    row = conn.execute(
        "SELECT permit_number, payment_status, status, applicant_email FROM permits WHERE id = %s", (permit_id,)
    ).fetchone()
    if not row:
        return None
    problem = "permit application has not been submitted" if row["status"] == "draft" else ""
    email = resolve_applicant_email(conn, {"id": permit_id, "applicant_email": row["applicant_email"]})
    return PayableItem(row["permit_number"], row["payment_status"], problem, email)


PERMIT_PAYMENTS = PayableKind(
    "permit", charge=_permit_charge, record_payment=_mark_permit_paid, describe=_describe_permit
)
