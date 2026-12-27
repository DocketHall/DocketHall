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


from ... import stripe_api
from ...mail import send_direct_email, send_notification_email
from ...money import format_cents, parse_fee_cents, shown_fee
from ...payment_links import build_external_payment_url
from ...registry import is_public_card_enabled
from ...rows import Conn
from ...site_settings.contact import pay_at_city_hall
from .links import facility_path
from ...civic_time import clock_in_words
from ...dates import in_words
from ...words import in_sentence, words_for

CONFIRM_LINK_HOURS = 24


def reservation_when(res: dict) -> str:
    if res["rental_mode"] == "hourly":
        return f"{in_words(res['event_date'])} ({clock_in_words(res['start_time'])}–{clock_in_words(res['end_time'])})"
    return f"{in_words(res['event_date'])} (Full Day / 24hrs)"


def ask_to_confirm(res: dict, link: str, *, conn: Conn) -> bool:
    """Send the link that proves the address. False when no message could be sent."""
    return bool(send_direct_email(
        [res["requester_email"]],
        f"Confirm Your Reservation Request: {res['reservation_number']}",
        f"Someone used this address to ask to reserve {res['facility_name']} on {reservation_when(res)} (Fee: {shown_fee(res['fee_amount'])}).\n\n"
        f"To send the request to city staff, open this link and press Confirm: {link}\n\n"
        f"The date is not held until you confirm. The link expires in {CONFIRM_LINK_HOURS} hours. "
        "If you did not ask for this, ignore this email.",
        conn=conn,
    ))


def tell_staff(res: dict, *, actor: str, conn: Conn) -> None:
    unverified = "" if res["contact_verified"] else (
        "\nThe requester's contact details have not been verified, so this request does not hold the date."
    )
    send_notification_email(
        "calendar_reservation_requested",
        f"New Facility Reservation Request {res['reservation_number']}: {res['facility_name']}",
        f"{res['requester_name']} requested to reserve {res['facility_name']} on {reservation_when(res)} "
        f"(Fee: {shown_fee(res['fee_amount'])}).{unverified}",
        link_path="/app#calendar-manage",
        conn=conn,
        actor=actor,
    )


def say_received(res: dict, *, conn: Conn) -> None:
    send_direct_email(
        [res["requester_email"]],
        f"Reservation Request Received: {res['reservation_number']}",
        f"We received your request ({res['reservation_number']}) to reserve {res['facility_name']} on {reservation_when(res)} "
        f"(Fee: {shown_fee(res['fee_amount'])}). City staff will review and confirm your reservation.",
        link_path=facility_path(res["facility_id"], res["facility_name"]),
        conn=conn,
    )


def _pay_online_line(conn: Conn, number: str, cents: int, payer: dict | None = None) -> str:
    """How to pay online, or "" where the city offers no way that this email can point to."""
    stripe = stripe_api.load_stripe_row(conn)
    if stripe["enabled"] and stripe["has_secret_key"] and not stripe_api.key_rejected(conn):
        if not is_public_card_enabled("reservations"):
            return ""
        return (
            f"- Online: open the page linked below. Under 'Check Existing Reservation Status', enter {number}, "
            "select Check Status, then select Pay Rental Fee Online.\n"
        )
    page = build_external_payment_url(stripe["external_payment_url"], number, cents, payer=payer)
    return f"- Online: open {page} and check that the amount is {format_cents(cents)} and the reference number is {number}.\n" if page else ""


def _how_to_pay(conn: Conn, res: dict) -> str:
    """For an approved reservation with a fee still to pay."""
    cents = parse_fee_cents(res["fee_amount"])
    if res["status"] != "approved" or res["payment_status"] != "unpaid" or not cents:
        return ""
    number = res["reservation_number"]
    payer = {
        "name": res.get("requester_name"),
        "email": res.get("requester_email"),
        "phone": res.get("requester_phone"),
    }
    return (
        f"\n\nHow to pay {format_cents(cents)}:\n{_pay_online_line(conn, number, cents, payer=payer)}"
        f"- {pay_at_city_hall(conn, f'reservation number {number}')}"
    )


_WHAT_HAPPENED = {
    "unconfirmed": "is waiting for you to confirm your contact details",
    "pending": "is waiting for city staff to review it",
    "approved": "is approved",
    "declined": "was declined",
    "cancelled": "is cancelled",
}


def fee_as_sent(fee: str, payment_status: str) -> str:
    """A fee and whether it is paid. Where there is nothing to pay, as with "Free", only the fee."""
    return f"{shown_fee(fee)} ({in_sentence('payment_status', payment_status)})" if parse_fee_cents(fee) else shown_fee(fee)


def _fee_line(res: dict) -> str:
    """The fee, unless the reservation ended before it was paid: then nobody owes it."""
    if res["status"] in ("cancelled", "declined") and res["payment_status"] != "paid":
        return ""
    return f"\nFee: {fee_as_sent(res['fee_amount'], res['payment_status'])}"


def tell_new_status(res: dict, *, message: str = "", conn: Conn) -> bool:
    """Email the renter, with what staff wrote to them. False when no message could be sent. Staff notes never go in here."""
    return bool(send_direct_email(
        [res["requester_email"]],
        f"Reservation {res['reservation_number']} {words_for('reservation_status', res['status'])}",
        f"Your reservation ({res['reservation_number']}) for {res['facility_name']} on {reservation_when(res)} "
        f"{_WHAT_HAPPENED[res['status']]}."
        + _fee_line(res)
        + (f"\n\nMessage from the city: {message}" if message else "")
        + (
            "\n\nYou have paid for this reservation. Cancelling it does not return the money by itself, and this "
            "email does not confirm a refund. Contact City Hall about your refund."
            if res["status"] in ("cancelled", "declined") and res["payment_status"] == "paid"
            else ""
        )
        + _how_to_pay(conn, res),
        link_path=facility_path(res["facility_id"], res["facility_name"]),
        conn=conn,
    ))
