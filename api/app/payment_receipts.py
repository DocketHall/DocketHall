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

"""The receipt for a payment that staff record. A card payment made online sends its own."""
from . import mail
from .ask_first import ask_first
from .civic_time import city_today
from .dates import in_words
from .money import format_cents
from .rows import Conn


def email_payment_receipt(conn: Conn, email: str, what: str, cents: int, method: str = "") -> None:
    """Queue a receipt with the payment, on its transaction. Nothing for no money or no address."""
    if cents <= 0:
        return
    how = f" by {method.strip().replace('_', ' ')}" if method.strip() else ""
    mail.send_direct_email(
        [email],
        f"[DocketHall] Payment receipt: {what}",
        f"We received your payment of {format_cents(cents)}{how} for {what}. It was recorded on {in_words(city_today(conn))}."
        "\n\nKeep this email as your receipt.",
        conn=conn,
    )


def bill_name(bill_type: str, reference: str) -> str:
    return f"{'citation' if bill_type == 'citation' else 'bill'} {reference}"


def ask_about_overpayment(record: str, paid_cents: int, owed_cents: int) -> None:
    """Ask before recording more than is owed, for every kind of record that takes payments."""
    if paid_cents > owed_cents:
        ask_first(
            "overpayment",
            f"Record an overpayment on {record}?",
            because=f"A payment of {format_cents(paid_cents)} is more than the {format_cents(owed_cents)} still owed.",
            button="Record overpayment",
        )
