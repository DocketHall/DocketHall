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

"""What a citation must say, and what its email and its paper say about paying and contesting it."""
from datetime import date

from ...messages import mail
from ...values.field_errors import field_error
from ...payments.bill_fields import check_due_date
from ...pdf.ua import esc
from ...registry import is_feature_enabled, is_public_card_enabled
from ...db.rows import Conn
from ...site_settings.contact import city_hall

_MAX_CENTS = 100_000_000  # $1,000,000, the most a fine set on a code case may be too


def check_amount(cents: int) -> None:
    if cents > _MAX_CENTS:
        raise field_error("A citation can be at most $1,000,000", "amount_due")


def check_new(values: dict, today: date) -> None:
    """What a citation entered by hand must say. ``values`` are those about to be saved."""
    check_amount(values["amount_due_cents"])
    if not values["description"]:
        raise field_error("Describe the violation", "description")
    if not values["payer_name"] and not values["service_address"]:
        raise field_error("Enter the payer's name or the property address", "payer_name", "service_address")
    check_due_date(values["due_date"], today)


def _site() -> str:
    """The city's site, when people can look up a citation there without signing in."""
    return mail.email_base_url() if is_public_card_enabled("citations") else ""


def how_to_contest(conn: Conn, reference_number: str) -> str:
    where = city_hall(conn)
    site = _site()
    if site and is_feature_enabled("citations", "online_contest"):
        return (
            f"To contest it or ask for a hearing, go to {site}/citations and look up citation number {reference_number}, "
            f"then select Contest. Or contact {where}."
        )
    return f"To contest it or ask for a hearing, contact {where}. Give citation number {reference_number}."


def paper_instructions(conn: Conn, bill: dict) -> str:
    """How to pay a citation that is still owed, and how to contest it, for the paper handed to the person."""
    ref = esc(bill["reference_number"])
    where = esc(city_hall(conn))
    site = _site()
    look_up = (
        f"go to {esc(site)}/citations and enter citation number {ref} with a second detail it asks for, "
        "such as your street number or last name"
    )
    pay = f"<p>To pay online, {look_up}.</p>" if site else ""
    pay += f"<p>To pay in person or ask how to pay by mail, contact {where}. Give citation number {ref}.</p>"
    if bill.get("dispute_status"):
        contest = f"<p>A contest of this citation is on record. Ask {where} about it.</p>"
    elif site and is_feature_enabled("citations", "online_contest"):
        contest = f"<p>To contest it or ask for a hearing, {look_up}, then select Contest. Or contact {where}.</p>"
    else:
        contest = f"<p>To contest it or ask for a hearing, contact {where}.</p>"
    return f"<h2>How to Pay</h2>{pay}<h2>How to Contest</h2>{contest}"
