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

"""Telling a customer that a bill has been issued to them."""

from datetime import date
from .. import mail
from ..civic_time import city_today
from ..dates import in_words
from ..money import format_cents
from ..rows import Conn, Row
from ..registry import is_feature_enabled, is_public_card_enabled
from ..site_settings.contact import city_hall
from ..told import was_told
from .bill_access import lookup_hint, pay_link
from ..words import words_for
from .bill_status import unpaid_cents


def waits_for_release(email: str, amount_cents: int | None) -> bool:
    """Whether a utility bill has an email that staff are still to send, after checking the bill."""
    return bool(email) and (amount_cents or 0) > 0




def is_past_due(conn: Conn, due_date: date | None) -> bool:
    return due_date is not None and due_date < city_today(conn)


def paid_before_decision(bill: Row, *, to_staff: bool) -> str:
    """What to say of money that was paid on a bill whose contest the city granted, or "". Only staff can give it back."""
    if not bill["amount_paid_cents"] or bill["dispute_status"] not in ("dismissed", "waived"):
        return ""
    paid = f"{format_cents(bill['amount_paid_cents'])} was already paid"
    if to_staff:
        return f"{paid}. It stays on record and is not given back by this. To give it back, use Refund on the bill afterwards."
    return f"{paid}. This decision does not refund it by itself. Contact City Hall about that money."


def citations_site() -> str:
    """The city's site, when people can look up a citation there without signing in."""
    return mail.email_base_url() if is_public_card_enabled("citations") else ""


def _how_to_contest(conn: Conn, reference_number: str) -> str:
    where = city_hall(conn)
    site = citations_site()
    if site and is_feature_enabled("citations", "online_contest"):
        return (
            f"To contest it or ask for a hearing, go to {site}/citations and look up citation number {reference_number}, "
            f"then select Contest. Or contact {where}."
        )
    return f"To contest it or ask for a hearing, contact {where}. Give citation number {reference_number}."


def email_new_bill(
    conn: Conn,
    *,
    email: str,
    name: str,
    bill_type: str,
    reference_number: str,
    amount_cents: int,
    description: str,
    due_date: date | None,
    changed: bool = False,
) -> bool:
    """Queue the notice of a new or `changed` bill. Nothing is sent without an address or with nothing to pay."""
    if not email or amount_cents <= 0:
        return False
    citation = bill_type == "citation"
    about = f" for {description}" if description else ""
    # An imported bill, or a statement released late, can be overdue already.
    overdue = " That date has passed, so it is past due now." if is_past_due(conn, due_date) else ""
    paragraphs = [
        f"Hello {name or 'Resident'},",
        f"The city has {'changed' if changed else 'issued'} {'citation' if citation else 'bill'} {reference_number}{about}. "
        f"Amount due: {format_cents(amount_cents)}. Due date: {in_words(due_date) or 'Upon receipt'}.{overdue}",
        f"{lookup_hint(bill_type, reference_number)} Or contact City Hall to pay.",
    ]
    if citation:
        paragraphs.append(_how_to_contest(conn, reference_number))
    link = pay_link(reference_number)
    base_url = mail.email_base_url()
    return bool(mail.send_direct_email(
        [email],
        f"{'Changed' if changed else 'New'} {words_for('bill_type', bill_type)} — {reference_number}",
        "\n\n".join(paragraphs),
        link_path=link,
        conn=conn,
        action_label=f"Pay {format_cents(amount_cents)} Online" if base_url else "",
        action_url=f"{base_url}/{link.lstrip('/')}" if base_url else "",
    ))


def told_when_waived(bill: Row) -> list[str]:
    """The payer's address, "" when it is missing. Nobody while the customer has not been told of the bill at all."""
    return [] if bill["notice_held"] else [bill["payer_email"] or ""]


def email_waived(conn: Conn, bill: Row, but: str = "") -> str:
    """Tell the payer that they no longer owe a bill, and answer whether they were told. "" when nobody has to hear of it.

    `but` is what they owe all the same.
    """
    owed = unpaid_cents(bill)
    if bill["notice_held"] or owed <= 0:
        return ""
    [email] = told_when_waived(bill)
    ref, about = bill["reference_number"], f" for {bill['description']}" if bill["description"] else ""
    citation = bill["bill_type"] == "citation"
    return was_told(email, mail.send_direct_email(
        [email],
        f"{words_for('bill_type', bill['bill_type'])} waived — {ref}",
        f"Hello {bill['payer_name'] or 'Resident'},\n\n"
        f"The city has waived {'citation' if citation else 'bill'} {ref}{about}. "
        f"You no longer owe the {format_cents(owed)} that was left to pay.{f' {but}' if but else ''}\n\n"
        f"Questions? Contact {city_hall(conn)}.",
        conn=conn,
    ))
