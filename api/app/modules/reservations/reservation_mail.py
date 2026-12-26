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

"""The mail about facility reservations. Each message is saved with the change it tells of.

``res`` is a reservation as ``reservation_dict`` gives it.
"""
from __future__ import annotations

from fastapi import Request

from ...mail import send_direct_email, send_notification_email
from ...rows import Conn
from .links import facility_path
from ...civic_time import clock_in_words
from ...dates import in_words

CONFIRM_LINK_HOURS = 24


def reservation_when(res: dict) -> str:
    if res["rental_mode"] == "hourly":
        return f"{in_words(res['event_date'])} ({clock_in_words(res['start_time'])}–{clock_in_words(res['end_time'])})"
    return f"{in_words(res['event_date'])} (Full Day / 24hrs)"


def ask_to_confirm(res: dict, link: str, request: Request, *, conn: Conn) -> bool:
    """Send the link that proves the address. False when no message could be sent."""
    return bool(send_direct_email(
        [res["requester_email"]],
        f"[DocketHall] Confirm Your Reservation Request: {res['reservation_number']}",
        f"Someone used this address to ask to reserve {res['facility_name']} on {reservation_when(res)} (Fee: {res['fee_amount']}).\n\n"
        f"To send the request to city staff, open this link and press Confirm: {link}\n\n"
        f"The date is not held until you confirm. The link expires in {CONFIRM_LINK_HOURS} hours. "
        "If you did not ask for this, ignore this email.",
        request=request,
        conn=conn,
    ))


def tell_staff(res: dict, request: Request, *, conn: Conn) -> None:
    unverified = "" if res["contact_verified"] else (
        "\nThe requester's contact details have not been verified, so this request does not hold the date."
    )
    send_notification_email(
        "calendar_reservation_requested",
        f"[DocketHall] New Facility Reservation Request {res['reservation_number']}: {res['facility_name']}",
        f"{res['requester_name']} requested to reserve {res['facility_name']} on {reservation_when(res)} "
        f"(Fee: {res['fee_amount']}).{unverified}",
        link_path="/app#calendar-manage",
        request=request,
        conn=conn,
    )


def say_received(res: dict, request: Request, *, conn: Conn) -> None:
    send_direct_email(
        [res["requester_email"]],
        f"[DocketHall] Reservation Request Received: {res['reservation_number']}",
        f"We received your request ({res['reservation_number']}) to reserve {res['facility_name']} on {reservation_when(res)} "
        f"(Fee: {res['fee_amount']}). City staff will review and confirm your reservation.",
        link_path=facility_path(res["facility_id"], res["facility_name"]),
        request=request,
        conn=conn,
    )


def tell_new_status(res: dict, request: Request | None, *, conn: Conn) -> None:
    send_direct_email(
        [res["requester_email"]],
        f"[DocketHall] Reservation {res['reservation_number']} {res['status'].title()}",
        f"Your reservation ({res['reservation_number']}) for {res['facility_name']} on {reservation_when(res)} "
        f"has been marked '{res['status']}'.\nFee: {res['fee_amount']} ({res['payment_status']})"
        + (f"\nNote: {res['staff_notes']}" if res["staff_notes"] else "")
        + (
            "\n\nYou have paid for this reservation. Cancelling it does not return the money by itself, and this "
            "email does not confirm a refund. Contact City Hall about your refund."
            if res["status"] in ("cancelled", "declined") and res["payment_status"] == "paid"
            else ""
        )
        + (
            "\n\nTo see whether you can pay online, enter your reservation number under "
            "'Check Existing Reservation Status' on the page linked below."
            if res["status"] == "approved" and res["payment_status"] == "unpaid"
            else ""
        ),
        link_path=facility_path(res["facility_id"], res["facility_name"]),
        request=request,
        conn=conn,
    )
