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

"""The mail about program registrations. Each message is saved with the change it tells of."""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlencode


from ...mail import send_direct_email, send_notification_email
from ...money import parse_fee_cents
from ...rate_limit import check_public_confirm_email_rate_limit
from ...rows import Conn, Row
from .links import program_path, roster_link
from .reservation_mail import fee_as_sent
from ...dates import in_words
from ...words import words_for


@dataclass(frozen=True)
class Promotion:
    """Someone who got a place from the waitlist."""

    number: str
    participant: str  # "" when nobody has confirmed the address
    email: str
    fee_amount: str
    payment_status: str
    hold_days: int | None  # None when the place does not expire
    token: str  # confirms the place from the emailed link; "" when there is none


def _place_note(fee_amount: str, hold_days: int | None, token: str) -> str:
    """What the registrant must do to keep the place."""
    if hold_days is None:
        return "Your spot is confirmed."
    held = f"Your spot is held for {hold_days} {'day' if hold_days == 1 else 'days'}."
    if parse_fee_cents(fee_amount) > 0 and token:
        return f"{held} Open the link below and choose Confirm My Spot to get more time to pay the fee, online or at City Hall."
    if parse_fee_cents(fee_amount) > 0:
        return f"{held} Pay the fee online or at City Hall to keep it."
    if token:
        return f"{held} Open the link below and choose Confirm My Spot to keep it."
    return f"{held} Contact the city to confirm it."


def _program_link(program_id: int, token: str) -> str:
    page = program_path(program_id, "")
    if not token:
        return page
    return page + "?" + urlencode({"program": program_id, "confirm_registration": token})


def email_promotions(conn: Conn, promoted: list[Promotion], program: Row) -> None:
    for p in promoted:
        if not p.email:
            continue
        send_direct_email(
            to_emails=[p.email],
            subject=f"Waitlist Spot Open: {p.number} — {program['title']}",
            body=(
                f"Good news! A spot has opened up in {program['title']}.\n\n"
                + (f"Participant: {p.participant}\n" if p.participant else "") +
                f"Registration #: {p.number}\n"
                f"Fee: {fee_as_sent(p.fee_amount, p.payment_status)}\n\n"
                f"{_place_note(p.fee_amount, p.hold_days, p.token)}\n"
            ),
            link_path=_program_link(program["id"], p.token),
            conn=conn,
        )


def _ended_fee_note(registration: Row) -> str:
    if registration["payment_status"] == "paid":
        return "You paid a fee. Contact City Hall about a refund."
    return "Do not pay the fee." if parse_fee_cents(registration["fee_amount"]) > 0 else ""


_NEWS = {
    "confirmed": "You have a place in {}.",
    "waitlisted": "You are on the waitlist for {}, and have no place now. We will email you if one opens.",
    "cancelled": "Your registration for {} is cancelled.",
}


def email_new_status(conn: Conn, registration: Row, program: Row, *, why: str = "") -> int:
    """Tell a participant that they got or lost their place. Answers how many messages will be sent."""
    status = registration["status"]
    lines = [_NEWS[status].format(program["title"]), why, "", f"Registration #: {registration['registration_number']}"]
    if status == "cancelled":
        lines.append(_ended_fee_note(registration))
    elif status == "confirmed" and parse_fee_cents(registration["fee_amount"]) > 0:
        lines.append(f"Fee: {fee_as_sent(registration['fee_amount'], registration['payment_status'])}")
    return send_direct_email(
        to_emails=[registration["contact_email"]],
        subject=f"Program Registration {registration['registration_number']} {words_for('registration_status', status)} — {program['title']}",
        body="\n".join(line for n, line in enumerate(lines) if line or n == 2) + "\n",
        link_path=program_path(program["id"], ""),
        conn=conn,
    )


def email_cancellations(conn: Conn, registrants: list[Row], program: Row, *, page: str) -> None:
    """`page` is where the message leads: a deleted program has no page of its own."""
    for r in registrants:
        send_direct_email(
            to_emails=[r["contact_email"]],
            subject=f"Program Cancelled: {r['registration_number']} — {program['title']}",
            body=f"The city has cancelled {program['title']}.\n\nRegistration #: {r['registration_number']}\n{_ended_fee_note(r)}\n",
            link_path=page,
            conn=conn,
        )


def email_reopening(conn: Conn, registrants: list[Row], program: Row, *, hold_days: int) -> None:
    """Tell those who were told of the cancellation that the program runs after all, and what they have in it."""
    for r in registrants:
        news = f"The city had cancelled this program. It now takes place after all, starting {in_words(program['start_date'])}."
        if r["confirm_expires_at"]:
            news += "\nOpen the link in the email that you got when you registered to keep it."
        elif r["hold_expires_at"] and r["payment_status"] != "paid":  # paying online leaves the time on it
            news += f"\n{_place_note(r['fee_amount'], hold_days, '')}"
        email_new_status(conn, r, program, why=news)


def email_registrant(conn: Conn, registration: Row, program: Row, *, hold_days: int | None, token: str, duplicate: bool) -> bool | None:
    """Send the new registration's number and what to do next.

    False when no message could be sent, None when the address has had its limit of them for now.
    """
    email = registration["contact_email"]
    if not email:
        return False
    if not check_public_confirm_email_rate_limit(email, "program"):
        return None
    number, fee, status = registration["registration_number"], registration["fee_amount"], registration["status"]
    if status == "waitlisted":
        note = "The program is currently at capacity, so you have been placed on the waitlist."
        if token:
            note += " Open the link below within 1 day and choose Confirm My Spot to keep your turn."
    else:
        note = _place_note(fee, hold_days, token)
    if duplicate:
        note += "\n\nThis participant already has a registration for this program with this email address. You need only one."
    return bool(send_direct_email(
        to_emails=[email],
        subject=f"Program Registration {number} — {program['title']}",
        body=(
            f"Hello,\n\n"
            f"Registration Number: {number}\n"
            f"Program: {program['title']}\n"
            f"Schedule: {program['schedule_summary'] or in_words(program['start_date'])}\n"
            f"Status: {words_for('registration_status', status) if hold_days is None else 'Held'}\n"
            f"Fee: {fee_as_sent(fee, registration['payment_status'])}\n\n"
            f"{note}\n"
        ),
        link_path=_program_link(program["id"], token),
        conn=conn,
    ))


def tell_staff(conn: Conn, registration: Row, program: Row, *, duplicate: bool, actor: str) -> None:
    send_notification_email(
        "calendar_program_registration",
        f"New Program Registration: {registration['registration_number']} — {program['title']}",
        f"Participant: {registration['participant_name']}\nStatus: {words_for('registration_status', registration['status'])}\n"
        f"Contact: {registration['contact_email'] or registration['contact_phone']}"
        + ("\nPossible duplicate: this name and contact are already registered." if duplicate else ""),
        link_path=f"/app{roster_link(program['id'])}",
        conn=conn,
        actor=actor,
    )
