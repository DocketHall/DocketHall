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

"""Paying online for reserved spots."""
from __future__ import annotations

import time

from fastapi import HTTPException

from ...text.stand_ins import STRIPE
from ...env import constant_time_equal
from ...registry.payable import Charge, PayableItem, PayableKind
from ...registry import is_module_enabled
from ...db.rows import Conn
from . import queries
from .links import spot_order_page
from .orders import confirm_order, send_confirmation
from .queries import MAX_HOLD



def _mark_spot_order_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> int | None:
    """Credit a spot order and confirm its spots."""
    queries.lock_household_of(conn, item_id)
    prev = conn.execute(
        "SELECT total_cents, status FROM spot_orders WHERE id = %s "
        "AND payment_status = 'unpaid' "  # harmless: a paid order never has these states, and confirm_order asks again
        "AND status IN ('held', 'awaiting_payment', 'expired') FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return None
    if paid_amount_cents is not None and paid_amount_cents < prev["total_cents"]:
        raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
    # A bank payment can arrive after the hold ran out, when the household may have reserved others.
    if prev["status"] == "expired" and queries.is_over_household_limit(conn, item_id):
        raise HTTPException(status_code=400, detail="The household reserved other spots before payment arrived")
    if confirm_order(conn, item_id, method="stripe", reference=session_id, actor=STRIPE):
        send_confirmation(item_id, conn=conn)
        return item_id
    # Raised so nothing is kept and the money is held for staff.
    raise HTTPException(status_code=400, detail="The held spots were taken before payment arrived")


def _spot_order_charge(conn: Conn, item_id: int, reference_number: str, _user: dict | None, base: str) -> Charge:
    """A held spot order. Extends the hold past the life of the Stripe session."""
    if not is_module_enabled("spots"):
        raise HTTPException(status_code=404, detail="Spot reservations are disabled")
    # The order number is the credential, so it must match along with the id.
    row = conn.execute(
        "SELECT order_number, total_cents, details_completed_at FROM spot_orders "
        "WHERE id = %s AND status = 'held' AND payment_status = 'unpaid' AND hold_expires_at >= now() "
        # Starting checkout again extends the hold, so it cannot go on forever.
        "AND created_at > now() - %s",
        (item_id, MAX_HOLD),
    ).fetchone()
    provided_ref = reference_number.strip().upper()
    if not row or not provided_ref or not constant_time_equal(provided_ref, row["order_number"]):
        raise HTTPException(status_code=404, detail="This hold has ended. Please choose your spots again.")
    if row["details_completed_at"] is None:
        raise HTTPException(status_code=400, detail="Complete the application details before paying")
    cents = row["total_cents"]
    # Stripe sessions live at least 30 minutes. Hold the spots longer than the session,
    # so nobody pays for a spot that has gone back on sale.
    extra_form = {"expires_at": str(int(time.time()) + 31 * 60)}
    conn.execute(
        "UPDATE spot_orders SET hold_expires_at = GREATEST(hold_expires_at, now() + interval '33 minutes') "
        "WHERE id = %s",
        (item_id,),
    )
    desc = f"Spot reservation {row['order_number']}"
    page = f"{base}{spot_order_page(conn, item_id)}"
    success_url = f"{page}?payment=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{page}?payment=cancelled"
    return Charge(cents, desc, success_url, cancel_url, extra_form)


def _describe_spot_order(conn: Conn, item_id: int) -> PayableItem | None:
    row = conn.execute("SELECT order_number, payment_status, status FROM spot_orders WHERE id = %s", (item_id,)).fetchone()
    if not row:
        return None
    return PayableItem(row["order_number"], "cancelled" if row["status"] == "cancelled" else row["payment_status"])


SPOT_PAYMENTS = (
    PayableKind(
        "spot_order", charge=_spot_order_charge, record_payment=_mark_spot_order_paid, describe=_describe_spot_order,
        sends_own_receipt=True,
    ),
)
