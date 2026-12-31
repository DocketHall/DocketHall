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

"""Paying online for a facility, or a recreation program."""
from __future__ import annotations


from fastapi import HTTPException

from ...dates import in_words
from ...env import constant_time_equal
from ...auth.roles import has_permission
from ...payable import UNDERPAID, Charge, PayableItem, PayableKind, is_verified_owner
from ...registry import is_feature_enabled, is_module_enabled, is_public_card_enabled
from ...rows import Conn, Row
from . import program_queries, queries
from .links import registration_page, reservation_page
from ...words import in_sentence


def _require_whole_fee(owed_cents: int, paid_cents: int | None) -> None:
    """A rental or a place is paid at once, never in part."""
    if paid_cents is not None and paid_cents < owed_cents:
        raise HTTPException(status_code=400, detail=UNDERPAID)


def _mark_reservation_paid(conn: Conn, item_id: int, _session_id: str, paid_cents: int | None) -> int | None:
    owed = queries.lock_unpaid(conn, item_id)
    if owed is None:
        return None
    _require_whole_fee(owed, paid_cents)
    queries.mark_paid(conn, item_id)
    return item_id


def _mark_program_registration_paid(conn: Conn, item_id: int, _session_id: str, paid_cents: int | None) -> int | None:
    owed = program_queries.lock_unpaid(conn, item_id)
    if owed is None:
        return None
    _require_whole_fee(owed, paid_cents)
    program_queries.mark_paid(conn, item_id)
    return item_id


def _require_payable(row: Row, *, what: str, status_kind: str, payable_status: str, wait: str) -> int:
    """The cents to pay for a booking, or the reason that it takes no payment now."""
    if row["payment_status"] == "paid":
        raise HTTPException(status_code=400, detail=f"This {what} fee is already paid")
    if row["payment_status"] == "waived":
        raise HTTPException(status_code=400, detail=f"This {what} fee has been waived")
    if row["status"] in ("cancelled", "declined"):
        raise HTTPException(status_code=400, detail=f"Cannot pay a {in_sentence(status_kind, row['status'])} {what}")
    if row["status"] != payable_status:
        raise HTTPException(status_code=400, detail=wait)
    if not row["cents"]:
        raise HTTPException(status_code=400, detail=f"There is no fee to pay on this {what}")
    return row["cents"]


def _require_calendar_payer(
    user: dict | None, row: Row | None, reference_number: str, *, disabled: str, missing: str
) -> Row:
    """Calendar staff and the verified owner may pay; anyone else needs public payment on and the number."""
    is_cal_staff = bool(
        user and any(has_permission(user, p) for p in ("calendar.manage", "billing.manage"))
    )
    if not is_cal_staff and not (row and is_verified_owner(user, row["payer_email"])):
        if not is_public_card_enabled("reservations"):
            raise HTTPException(status_code=404, detail=disabled)
        if not row:
            raise HTTPException(status_code=404, detail=missing)
        provided_ref = reference_number.strip().upper()
        expected_ref = str(row["reference_number"] or "").strip().upper()
        if not provided_ref or not expected_ref or not constant_time_equal(provided_ref, expected_ref):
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
    row = program_queries.registration_to_pay(conn, item_id)
    row = _require_calendar_payer(
        user, row, reference_number,
        disabled="Public payment for program registrations is disabled",
        missing="Program registration not found",
    )
    if row["program_status"] == "cancelled":
        raise HTTPException(status_code=400, detail="This program was cancelled, so no payment is needed")
    cents = _require_payable(
        row, what="program registration", status_kind="registration_status", payable_status="confirmed",
        wait="Waitlisted registrations cannot be paid until confirmed",
    )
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
    row = queries.reservation_to_pay(conn, item_id)
    row = _require_calendar_payer(
        user, row, reference_number,
        disabled="Public payment for facility reservations is disabled",
        missing="Reservation not found",
    )
    cents = _require_payable(
        row, what="reservation", status_kind="reservation_status", payable_status="approved",
        wait="Reservation must be approved by staff before payment",
    )
    desc = f"Facility Reservation {row['reference_number']} — {row['facility_name']} ({in_words(row['event_date'])})"
    page = f"{base}{reservation_page(conn, item_id)}"
    success_url = f"{page}?payment=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{page}?payment=cancelled"
    return Charge(cents, desc, success_url, cancel_url)


def _describe_reservation(conn: Conn, item_id: int) -> PayableItem | None:
    row = conn.execute(
        "SELECT reservation_number, payment_status, requester_email FROM facility_reservations WHERE id = %s", (item_id,)
    ).fetchone()
    if not row:
        return None
    return PayableItem(row["reservation_number"], row["payment_status"], email=row["requester_email"] or "")


def _describe_program_registration(conn: Conn, item_id: int) -> PayableItem | None:
    row = conn.execute(
        "SELECT r.registration_number, r.payment_status, r.contact_email, p.status AS program_status "
        "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id WHERE r.id = %s", (item_id,)
    ).fetchone()
    if not row:
        return None
    problem = "the program was cancelled" if row["program_status"] == "cancelled" else ""
    return PayableItem(row["registration_number"], row["payment_status"], problem, email=row["contact_email"] or "")


CALENDAR_PAYMENTS = (
    PayableKind(
        "reservation", charge=_reservation_charge, record_payment=_mark_reservation_paid, describe=_describe_reservation
    ),
    PayableKind(
        "program_registration",
        charge=_program_registration_charge,
        record_payment=_mark_program_registration_paid,
        describe=_describe_program_registration,
    ),
)
