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

from ...auth.roles import has_permission
from ...money import parse_fee_cents
from ...payable import UNDERPAID, Charge, PayableItem, PayableKind
from ...registry import is_module_enabled
from ...rows import Conn
from . import status_changes
from .fees import compute_permit_ledger_cents

_TERMINAL_PERMIT_STATUSES = frozenset({"denied", "withdrawn", "expired", "cancelled", "revoked", "closed"})


def permit_balance_cents(conn: Conn, permit_id: int, fallback_fee_amount: str) -> int:
    """Compute remaining payable balance in cents from permit_fee_entries (or fallback fee_amount)."""
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()

    summary = compute_permit_ledger_cents(rows)
    if summary["fees_assessed_cents"] > 0:
        return summary["balance_due_cents"]
    return parse_fee_cents(fallback_fee_amount)


def _record_full_permit_payment(
    conn: Conn, item_id: int, session_id: str, bal_cents: int, recorded_cents: int, has_fee_entries: bool
) -> bool:
    """Mark the permit paid and add the ledger entries. False if it stopped being payable."""
    row = conn.execute(
        "UPDATE permits SET payment_status = 'paid', updated_at = now() "
        "WHERE id = %s AND payment_status = 'unpaid' "
        "AND status NOT IN ('draft', 'denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed') "
        "RETURNING permit_number",
        (item_id,),
    ).fetchone()
    if not row:
        return False
    if not has_fee_entries and bal_cents > 0:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, recorded_by, status, paid_at) "
            "VALUES (%s, 'fee', 'Assessed permit fee', %s, 'system', 'paid', now())",
            (item_id, bal_cents),
        )
    if recorded_cents > 0:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
            "VALUES (%s, 'payment', 'Online payment via Stripe', %s, 'stripe', %s, 'stripe', 'paid', now())",
            (item_id, recorded_cents, session_id),
        )
    conn.execute(
        "UPDATE permit_fee_entries SET status = 'paid', paid_at = COALESCE(paid_at, now()) "
        "WHERE permit_id = %s AND entry_type = 'fee' AND status = 'unpaid'",
        (item_id,),
    )
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Payment Received', 'stripe', %s)",
        (item_id, f"Paid online via Stripe ({session_id})"),
    )
    status_changes.maybe_auto_issue_permit(conn, item_id, "stripe")
    return True


def _record_partial_permit_payment(
    conn: Conn, item_id: int, session_id: str, bal_cents: int, recorded_cents: int, has_fee_entries: bool
) -> bool:
    """Add a payment that leaves a balance owing. False if the permit stopped being payable."""
    row = conn.execute(
        "UPDATE permits SET updated_at = now() "
        "WHERE id = %s AND payment_status = 'unpaid' "
        "AND status NOT IN ('draft', 'denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed') "
        "RETURNING permit_number",
        (item_id,),
    ).fetchone()
    if not row:
        return False
    if not has_fee_entries and bal_cents > 0:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, recorded_by, status) "
            "VALUES (%s, 'fee', 'Assessed permit fee', %s, 'system', 'unpaid')",
            (item_id, bal_cents),
        )
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
        "VALUES (%s, 'payment', 'Online payment via Stripe', %s, 'stripe', %s, 'stripe', 'paid', now())",
        (item_id, recorded_cents, session_id),
    )
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Partial Payment Received', 'stripe', %s)",
        (item_id, f"Partial payment (${recorded_cents / 100:.2f}) received online via Stripe ({session_id})"),
    )
    return True


def _mark_permit_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> int | None:
    """Credit a permit's fees, in full or in part."""
    prev = conn.execute(
        "SELECT fee_amount FROM permits "
        "WHERE id = %s AND payment_status = 'unpaid' "
        "AND status NOT IN ('draft', 'denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed') "
        "FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return None
    bal_cents = permit_balance_cents(conn, item_id, prev[0])
    if paid_amount_cents is not None and paid_amount_cents <= 0:
        raise HTTPException(status_code=400, detail=UNDERPAID)
    recorded_cents = paid_amount_cents if paid_amount_cents is not None else bal_cents
    fully_paid = recorded_cents >= bal_cents
    has_fee_entries = bool(
        conn.execute(
            "SELECT 1 FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'fee' LIMIT 1",
            (item_id,),
        ).fetchone()
    )
    record = _record_full_permit_payment if fully_paid else _record_partial_permit_payment
    return item_id if record(conn, item_id, session_id, bal_cents, recorded_cents, has_fee_entries) else None


def _refuse_unpayable_permit(payment_status: str, status: str | None) -> None:
    if payment_status == "paid":
        raise HTTPException(status_code=400, detail="This permit fee is already paid")
    if payment_status == "waived":
        raise HTTPException(status_code=400, detail="This permit fee has been waived")
    if payment_status != "unpaid":
        raise HTTPException(status_code=400, detail=f"Cannot pay a permit with payment status '{payment_status}'")
    if (status or "").strip().lower() == "draft":
        raise HTTPException(status_code=400, detail="Submit this permit application before paying its fee")
    if (status or "").strip().lower() in _TERMINAL_PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail=f"Cannot pay a {status} permit")


def _permit_charge(conn: Conn, item_id: int, _reference_number: str, user: dict | None, base: str) -> Charge:
    """A permit's balance, for its applicant or permit staff."""
    if not is_module_enabled("permits"):
        raise HTTPException(status_code=404, detail="Permits module is disabled")
    if not user:
        raise HTTPException(status_code=401, detail="Sign in required to pay permit fee")
    row = conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, fee_amount, payment_status, applicant_user_id, status "
        "FROM permits WHERE id = %s",
        (item_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    if row["applicant_user_id"] != user["id"] and not has_permission(user, "permits.manage"):
        raise HTTPException(status_code=403, detail="Access denied")
    _refuse_unpayable_permit(row["payment_status"], row["status"])
    cents = permit_balance_cents(conn, item_id, row["fee_amount"])
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar fee amount is set on this permit")
    desc = f"Permit {row['permit_number']} — {row['permit_type_name']}: {row['permit_use_name']}"
    success_url = f"{base}/app?payment=success&session_id={{CHECKOUT_SESSION_ID}}#my-permits"
    cancel_url = f"{base}/app?payment=cancelled#my-permits"
    return Charge(cents, desc, success_url, cancel_url)


def _describe_permit(conn: Conn, permit_id: int) -> PayableItem | None:
    row = conn.execute("SELECT permit_number, payment_status, status FROM permits WHERE id = %s", (permit_id,)).fetchone()
    if not row:
        return None
    problem = "permit application has not been submitted" if row["status"] == "draft" else ""
    return PayableItem(row["permit_number"], row["payment_status"], problem)


PERMIT_PAYMENTS = PayableKind(
    "permit", charge=_permit_charge, record_payment=_mark_permit_paid, describe=_describe_permit
)
