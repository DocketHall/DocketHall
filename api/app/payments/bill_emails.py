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

from .. import mail
from ..civic_time import city_today
from ..dates import shown_date
from ..money import format_cents
from ..rows import Conn, Row
from ..registry import is_feature_enabled, is_public_card_enabled
from ..site_settings.contact import city_hall
from ..told import was_told
from .bill_access import lookup_hint, pay_link
from .bill_status import unpaid_cents


def waits_for_release(email: str, amount_cents: int | None) -> bool:
    """Whether a utility bill has an email that staff are still to send, after checking the bill."""
    return bool(email) and (amount_cents or 0) > 0


_SUBJECTS = {"citation": "Citation", "utility": "Utility Bill", "license": "License Bill", "misc": "Bill"}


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
    due_date: str,
) -> bool:
    """Queue the notice of a new bill. Nothing is sent without an address or with nothing to pay."""
    if not email or amount_cents <= 0:
        return False
    citation = bill_type == "citation"
    about = f" for {description}" if description else ""
    # An imported bill, or a statement released late, can be overdue already.
    overdue = " That date has passed, so it is past due now." if due_date and due_date < city_today(conn).isoformat() else ""
    paragraphs = [
        f"Hello {name or 'Resident'},",
        f"The city has issued {'citation' if citation else 'bill'} {reference_number}{about}. "
        f"Amount due: {format_cents(amount_cents)}. Due date: {shown_date(due_date) or 'Upon receipt'}.{overdue}",
        f"{lookup_hint(bill_type, reference_number)} Or contact City Hall to pay.",
    ]
    if citation:
        paragraphs.append(_how_to_contest(conn, reference_number))
    return bool(mail.send_direct_email(
        [email],
        f"[DocketHall] New {_SUBJECTS[bill_type]} — {reference_number}",
        "\n\n".join(paragraphs),
        link_path=pay_link(reference_number),
        conn=conn,
    ))


def told_when_waived(bill: Row) -> list[str]:
    """The payer's address, "" when it is missing. Nobody while the customer has not been told of the bill at all."""
    return [] if bill["notice_held"] else [bill["payer_email"] or ""]


def email_waived(conn: Conn, bill: Row) -> str:
    """Tell the payer that they no longer owe a bill, and answer whether they were told. "" when nobody has to hear of it."""
    owed = unpaid_cents(bill)
    if bill["notice_held"] or owed <= 0:
        return ""
    [email] = told_when_waived(bill)
    ref, about = bill["reference_number"], f" for {bill['description']}" if bill["description"] else ""
    citation = bill["bill_type"] == "citation"
    return was_told(email, mail.send_direct_email(
        [email],
        f"[DocketHall] {_SUBJECTS[bill['bill_type']]} waived — {ref}",
        f"Hello {bill['payer_name'] or 'Resident'},\n\n"
        f"The city has waived {'citation' if citation else 'bill'} {ref}{about}. "
        f"You no longer owe the {format_cents(owed)} that was left to pay.\n\n"
        f"Questions? Contact {city_hall(conn)}.",
        conn=conn,
    ))
