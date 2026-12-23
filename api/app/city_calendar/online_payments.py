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

"""Paying online for a facility, a recreation program or reserved spots."""
from __future__ import annotations

import hmac
import time

from fastapi import HTTPException

from ..auth.roles import has_permission
from ..money import parse_fee_cents
from ..payable import UNDERPAID, Charge, PayableItem, PayableKind, is_verified_owner
from ..registry import is_feature_enabled, is_module_enabled, is_public_card_enabled
from ..reserve_links import registration_page, reservation_page, spot_order_page
from ..rows import Conn, Row
from .spots import confirm_order, send_confirmation


def _mark_reservation_paid(conn: Conn, item_id: int, _session_id: str, paid_amount_cents: int | None) -> int | None:
    """Credit a facility reservation fee, which must be paid in full."""
    prev = conn.execute(
        "SELECT fee_amount FROM facility_reservations "
        "WHERE id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined') "
        "FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return None
    bal_cents = parse_fee_cents(prev[0])
    if paid_amount_cents is not None and paid_amount_cents < bal_cents:
        raise HTTPException(status_code=400, detail=UNDERPAID)
    row = conn.execute(
        "UPDATE facility_reservations SET payment_status = 'paid', updated_at = now() "
        "WHERE id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined') "
        "RETURNING reservation_number",
        (item_id,),
    ).fetchone()
    return item_id if row else None


def _mark_spot_order_paid(conn: Conn, item_id: int, session_id: str, paid_amount_cents: int | None) -> int | None:
    """Credit a spot order and confirm its spots."""
    prev = conn.execute(
        "SELECT total_cents FROM spot_orders WHERE id = %s AND payment_status = 'unpaid' "
        "AND status IN ('held', 'awaiting_payment', 'expired') FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return None
    if paid_amount_cents is not None and paid_amount_cents < prev[0]:
        raise HTTPException(status_code=400, detail="Paid amount does not match item balance")
    if confirm_order(conn, item_id, method="stripe", reference=session_id, actor="stripe"):
        send_confirmation(item_id, conn=conn)
        return item_id
    # Raised so nothing is kept and the money is held for staff.
    raise HTTPException(status_code=400, detail="The held spots were taken before payment arrived")


def _mark_program_registration_paid(conn: Conn, item_id: int, _session_id: str, paid_amount_cents: int | None) -> int | None:
    """Credit a program registration fee, which must be paid in full."""
    prev = conn.execute(
        "SELECT fee_amount FROM program_registrations "
        "WHERE id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined') "
        "FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not prev:
        return None
    bal_cents = parse_fee_cents(prev[0])
    if paid_amount_cents is not None and paid_amount_cents < bal_cents:
        raise HTTPException(status_code=400, detail=UNDERPAID)
    row = conn.execute(
        "UPDATE program_registrations SET payment_status = 'paid', updated_at = now() "
        "WHERE id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined') "
        "RETURNING registration_number",
        (item_id,),
    ).fetchone()
    return item_id if row else None


def _spot_order_charge(conn: Conn, item_id: int, reference_number: str, _user: dict | None, base: str) -> Charge:
    """A held spot order. Extends the hold past the life of the Stripe session."""
    if not is_feature_enabled("reservations", "spot_reservations"):
        raise HTTPException(status_code=404, detail="Spot reservations are disabled")
    # The order number is the credential, so it must match along with the id.
    row = conn.execute(
        "SELECT order_number, total_cents, details_completed_at FROM spot_orders "
        "WHERE id = %s AND status = 'held' AND payment_status = 'unpaid' AND hold_expires_at >= now() "
        # Starting checkout again extends the hold, so it cannot go on forever.
        "AND created_at > now() - interval '2 hours'",
        (item_id,),
    ).fetchone()
    provided_ref = reference_number.strip().upper()
    if not row or not provided_ref or not hmac.compare_digest(provided_ref, row["order_number"]):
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


def _require_calendar_payer(
    user: dict | None, row: Row | None, reference_number: str, *, disabled: str, missing: str
) -> Row:
    """Calendar staff and the verified owner may pay; anyone else needs public payment on and the number."""
    is_cal_staff = bool(
        user and any(has_permission(user, p) for p in ("calendar.manage", "settings.manage"))
    )
    if not is_cal_staff and not (row and is_verified_owner(user, row["payer_email"])):
        if not is_public_card_enabled("reservations"):
            raise HTTPException(status_code=404, detail=disabled)
        if not row:
            raise HTTPException(status_code=404, detail=missing)
        provided_ref = reference_number.strip().upper()
        expected_ref = str(row["reference_number"] or "").strip().upper()
        if not provided_ref or not expected_ref or not hmac.compare_digest(provided_ref, expected_ref):
            raise HTTPException(status_code=404, detail=missing)
    if not row:
        raise HTTPException(status_code=404, detail=missing)
    # Staff and the owner skip the checks above, so a missing record is still to be refused.
    if row is None:
        raise HTTPException(status_code=404, detail=missing)
    return row


def _program_registration_charge(conn: Conn, item_id: int, reference_number: str, user: dict | None, base: str) -> Charge:
    """A confirmed program registration's fee."""
    if not is_module_enabled("reservations"):
        raise HTTPException(status_code=404, detail="Reservations module is disabled")
    if not is_feature_enabled("reservations", "programs"):
        raise HTTPException(status_code=404, detail="Recreation programs are turned off")
    row = conn.execute(
        "SELECT r.id, r.registration_number AS reference_number, p.title, p.start_date, r.fee_amount, r.payment_status, "
        "r.contact_email AS payer_email, r.status "
        "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE r.id = %s",
        (item_id,),
    ).fetchone()
    row = _require_calendar_payer(
        user, row, reference_number,
        disabled="Public payment for program registrations is disabled",
        missing="Program registration not found",
    )
    if row["payment_status"] == "paid":
        raise HTTPException(status_code=400, detail="This program registration fee is already paid")
    if row["payment_status"] == "waived":
        raise HTTPException(status_code=400, detail="This program registration fee has been waived")
    if row["status"] in ("cancelled", "declined"):
        raise HTTPException(status_code=400, detail=f"Cannot pay a {row['status']} program registration")
    if row["status"] != "confirmed":
        raise HTTPException(status_code=400, detail="Waitlisted registrations cannot be paid until confirmed")
    cents = parse_fee_cents(row["fee_amount"])
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar fee amount is set on this registration")
    desc = f"Program Registration {row['reference_number']} — {row['title']}"
    page = f"{base}{registration_page(conn, item_id)}"
    success_url = f"{page}?payment=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{page}?payment=cancelled"
    return Charge(cents, desc, success_url, cancel_url)


def _reservation_charge(conn: Conn, item_id: int, reference_number: str, user: dict | None, base: str) -> Charge:
    """An approved facility reservation's fee."""
    if not is_module_enabled("reservations"):
        raise HTTPException(status_code=404, detail="Reservations module is disabled")
    if not is_feature_enabled("reservations", "reservations"):
        raise HTTPException(status_code=404, detail="Facility reservations are turned off")
    row = conn.execute(
        "SELECT id, reservation_number AS reference_number, facility_name, event_date, fee_amount, payment_status, "
        "requester_email AS payer_email, status "
        "FROM facility_reservations WHERE id = %s",
        (item_id,),
    ).fetchone()
    row = _require_calendar_payer(
        user, row, reference_number,
        disabled="Public payment for facility reservations is disabled",
        missing="Reservation not found",
    )
    if row["payment_status"] == "paid":
        raise HTTPException(status_code=400, detail="This reservation fee is already paid")
    if row["payment_status"] == "waived":
        raise HTTPException(status_code=400, detail="This reservation fee has been waived")
    if row["status"] in ("cancelled", "declined"):
        raise HTTPException(status_code=400, detail=f"Cannot pay a {row['status']} reservation")
    if row["status"] not in ("approved", "confirmed"):
        raise HTTPException(status_code=400, detail="Reservation must be approved by staff before payment")
    cents = parse_fee_cents(row["fee_amount"])
    if cents <= 0:
        raise HTTPException(status_code=400, detail="No payable dollar fee amount is set on this reservation")
    desc = f"Facility Reservation {row['reference_number']} — {row['facility_name']} ({row['event_date']})"
    page = f"{base}{reservation_page(conn, item_id)}"
    success_url = f"{page}?payment=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{page}?payment=cancelled"
    return Charge(cents, desc, success_url, cancel_url)


def _describe_reservation(conn: Conn, item_id: int) -> PayableItem | None:
    row = conn.execute(
        "SELECT reservation_number, payment_status FROM facility_reservations WHERE id = %s", (item_id,)
    ).fetchone()
    return PayableItem(row["reservation_number"], row["payment_status"]) if row else None


def _describe_program_registration(conn: Conn, item_id: int) -> PayableItem | None:
    row = conn.execute(
        "SELECT registration_number, payment_status FROM program_registrations WHERE id = %s", (item_id,)
    ).fetchone()
    return PayableItem(row["registration_number"], row["payment_status"]) if row else None


def _describe_spot_order(conn: Conn, item_id: int) -> PayableItem | None:
    row = conn.execute("SELECT order_number, payment_status, status FROM spot_orders WHERE id = %s", (item_id,)).fetchone()
    if not row:
        return None
    return PayableItem(row["order_number"], "cancelled" if row["status"] == "cancelled" else row["payment_status"])


CALENDAR_PAYMENTS = [
    PayableKind(
        "reservation", charge=_reservation_charge, record_payment=_mark_reservation_paid, describe=_describe_reservation
    ),
    PayableKind(
        "program_registration",
        charge=_program_registration_charge,
        record_payment=_mark_program_registration_paid,
        describe=_describe_program_registration,
    ),
    PayableKind(
        "spot_order", charge=_spot_order_charge, record_payment=_mark_spot_order_paid, describe=_describe_spot_order
    ),
]
