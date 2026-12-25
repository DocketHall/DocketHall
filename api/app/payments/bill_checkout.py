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

"""Paying a bill online: who may pay, what is owed, and crediting the payment."""
from __future__ import annotations

from urllib.parse import quote

from fastapi import HTTPException, Request

from ..env import constant_time_equal
from ..payable import UNDERPAID, Charge, PayableItem, PayableKind, is_verified_owner
from ..registry import find_payable_kind, is_module_enabled, is_public_card_enabled
from ..rows import Conn, Row
from .account_balances import follow_bill, lock_utility_accounts
from .bill_access import require_bill_number
from .bill_kinds import find_bill_kind
from .bills import bill_types_allowed_for, load_verified_public_bill


def _mark_bill_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> bool:
    """Credit a bill, fully or partly, and bring a utility account up to date."""
    lock_utility_accounts(conn, bill_id=item_id)
    prev = conn.execute(
        "SELECT bill_type, payment_status, account_number, amount_due_cents, amount_paid_cents FROM municipal_bills "
        "WHERE id = %s AND payment_status NOT IN ('paid', 'waived', 'refunded', 'rolled_over', 'certified_to_tax') "
        "FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return False
    due_cents = prev["amount_due_cents"] or 0
    prev_paid_cents = prev["amount_paid_cents"] or 0
    pay_cents = max(0, due_cents - prev_paid_cents)
    if paid_amount_cents is not None and paid_amount_cents <= 0:
        raise HTTPException(status_code=400, detail=UNDERPAID)
    recorded_cents = paid_amount_cents if paid_amount_cents is not None else pay_cents
    new_paid_cents = prev_paid_cents + recorded_cents
    next_status = "paid" if (due_cents <= 0 or new_paid_cents >= due_cents) else "partial"
    row = conn.execute(
        "UPDATE municipal_bills SET payment_status = %s, amount_paid_cents = %s, "
        "paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) ELSE paid_at END, "
        "payment_method = 'stripe', payment_ref = %s, updated_at = now() "
        "WHERE id = %s AND payment_status NOT IN ('paid', 'waived', 'refunded', 'rolled_over', 'certified_to_tax') "
        "RETURNING bill_type, payment_status, account_number, amount_due_cents, amount_paid_cents",
        (next_status, new_paid_cents, next_status, session_id, item_id),
    ).fetchone()
    if row:
        if recorded_cents > 0:
            conn.execute(
                "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, recorded_by) "
                "VALUES (%s, 'payment', %s, 'stripe', %s, 'stripe')",
                (item_id, recorded_cents, session_id),
            )
        follow_bill(conn, prev, row)
    return bool(row)


def _current_statement_for_rolled_over_bill(conn: Conn, bill_id: int) -> int | None:
    """The open statement that now carries the balance of a rolled-over utility bill."""
    row = conn.execute(
        "SELECT n.id FROM municipal_bills o JOIN municipal_bills n "
        "ON n.bill_type = 'utility' AND UPPER(n.account_number) = UPPER(o.account_number) AND n.id > o.id "
        "WHERE o.id = %s AND o.bill_type = 'utility' AND o.payment_status = 'rolled_over' AND o.account_number <> '' "
        "AND n.payment_status IN ('unpaid', 'partial') ORDER BY n.id DESC LIMIT 1",
        (bill_id,),
    ).fetchone()
    return row[0] if row else None


def _is_staff_or_owner(user: dict | None, row: Row) -> bool:
    """Staff for this type of bill, or the signed-in customer it belongs to."""
    return bool(user and row["bill_type"] in bill_types_allowed_for(user)) or is_verified_owner(user, row["payer_email"])


def _check_bill_payer(conn: Conn, item_id: int, reference_number: str, verify: str, user: dict | None, request: Request) -> None:
    """The checkout page shows the amount, so the public needs the same second detail as to look the bill up."""
    row = conn.execute("SELECT bill_type, payer_email, reference_number FROM municipal_bills WHERE id = %s", (item_id,)).fetchone()
    if row and _is_staff_or_owner(user, row):
        return
    # First, so that an ID alone does not show whether there is such a bill or of which type.
    row = require_bill_number(row, reference_number, request)
    _require_bill_payer(user, row, reference_number)
    load_verified_public_bill(conn, reference_number, verify, request)


def _require_bill_payer(user: dict | None, row: Row, reference_number: str) -> None:
    """Staff for this type of bill and the verified owner may pay; anyone else needs a public bill type and its number."""
    if _is_staff_or_owner(user, row):
        return
    kind = find_bill_kind(row["bill_type"])
    if kind and not kind.public_card:
        raise HTTPException(status_code=403 if user else 401, detail="Authentication required to pay this bill")
    if not kind or not is_public_card_enabled(kind.public_card):
        raise HTTPException(status_code=404, detail="Public payment for this bill type is disabled")
    provided_ref = reference_number.strip().upper()
    expected_ref = str(row["reference_number"] or "").strip().upper()
    if not provided_ref or not expected_ref or not constant_time_equal(provided_ref, expected_ref):
        raise HTTPException(status_code=404, detail="Bill or citation not found")


def _refuse_unpayable_bill(payment_status: str) -> None:
    if payment_status == "paid":
        raise HTTPException(status_code=400, detail="This bill is already paid")
    if payment_status == "waived":
        raise HTTPException(status_code=400, detail="This bill has been waived")
    if payment_status == "rolled_over":
        raise HTTPException(status_code=400, detail="This bill has been rolled over to a newer billing cycle")
    if payment_status == "certified_to_tax":
        raise HTTPException(status_code=400, detail="This bill has been certified to county property taxes")
    if payment_status == "refunded":
        raise HTTPException(status_code=400, detail="This bill was refunded and cancelled")


def _bill_charge(conn: Conn, item_id: int, reference_number: str, user: dict | None, base: str) -> Charge:
    """The unpaid part of a bill or citation."""
    row = conn.execute(
        "SELECT id, reference_number, bill_type, account_number, description, amount_due_cents, payment_status, amount_paid_cents, payer_email "
        "FROM municipal_bills WHERE id = %s",
        (item_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Bill or citation not found")
    kind = find_bill_kind(row["bill_type"])
    if not kind:
        raise HTTPException(status_code=404, detail="Online payment for this bill type is disabled")
    if kind.module and not is_module_enabled(kind.module):
        raise HTTPException(status_code=404, detail=f'Module "{kind.module}" is disabled')
    _require_bill_payer(user, row, reference_number)
    _refuse_unpayable_bill(row["payment_status"])
    cents = max(0, (row["amount_due_cents"] or 0) - (row["amount_paid_cents"] or 0))
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar amount is set on this bill")
    desc = f"{row['bill_type'].title()} {row['reference_number']}" + (f" — {row['description']}" if row["description"] else "")
    # The pay page shows this bill again on return, to whoever could open it before. The number alone opens nothing.
    ref = quote(row["reference_number"], safe="")
    success_url = f"{base}/?payment=success&session_id={{CHECKOUT_SESSION_ID}}&ref={ref}#pay"
    cancel_url = f"{base}/?payment=cancelled&ref={ref}#pay"
    # Stripe shows this address and does not let it be changed, so it is only ever the payer's own.
    known = {"customer_email": user["email"].strip()} if user and is_verified_owner(user, row["payer_email"]) else None
    return Charge(cents, desc, success_url, cancel_url, known)


def _record_payment(conn: Conn, bill_id: int, session_id: str, paid_amount_cents: int | None) -> int | None:
    """Credit the bill, or the statement that now carries its balance."""
    if _mark_bill_paid(conn, bill_id, session_id, paid_amount_cents):
        return bill_id
    current_id = _current_statement_for_rolled_over_bill(conn, bill_id)
    if current_id and _mark_bill_paid(conn, current_id, session_id, paid_amount_cents):
        return current_id
    return None


def _describe_bill(conn: Conn, bill_id: int) -> PayableItem | None:
    row = conn.execute(
        "SELECT reference_number, payment_status FROM municipal_bills WHERE id = %s", (bill_id,)
    ).fetchone()
    return PayableItem(row["reference_number"], row["payment_status"]) if row else None


BILL_PAYMENTS = PayableKind(
    "bill", charge=_bill_charge, record_payment=_record_payment, describe=_describe_bill, check_payer=_check_bill_payer
)


def payable_kind(item_type: str | None) -> PayableKind | None:
    """How payments for this type of item work, or None when no installed module sells it."""
    return BILL_PAYMENTS if item_type == "bill" else find_payable_kind(item_type or "")
