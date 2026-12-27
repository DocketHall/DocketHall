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
from collections.abc import Sequence

from . import mail
from .ask_first import ask_first
from .civic_time import city_today
from .dates import in_words
from .money import format_cents, parse_fee_cents
from .rows import Conn
from .told import was_told, who_is_told
from .words import in_sentence


def email_payment_receipt(conn: Conn, email: str, what: str, cents: int, method: str = "") -> str:
    """Queue a receipt with the payment, on its transaction. Answers whether the payer was told, or "" when no money came in."""
    if cents <= 0:
        return ""
    how = f" by {in_sentence('payment_method', method.strip())}" if method.strip() else ""
    return was_told(email, mail.send_direct_email(
        [email],
        f"[DocketHall] Payment receipt: {what}",
        f"We received your payment of {format_cents(cents)}{how} for {what}. It was recorded on {in_words(city_today(conn))}."
        "\n\nKeep this email as your receipt.",
        conn=conn,
    ))


def bill_name(bill_type: str, reference: str) -> str:
    return f"{'citation' if bill_type == 'citation' else 'bill'} {reference}"


def ask_to_settle(conn: Conn, record: str, before: str, after: str | None, fee: str | None, email: str | None) -> None:
    """Ask when staff choose paid or waived in a list, for the records that have a payment status and no bill."""
    if after == before:
        return
    if after == "paid":
        ask_to_mark_paid(conn, record, parse_fee_cents(fee), email)
    if after == "waived":
        ask_to_waive(conn, record, parse_fee_cents(fee))


def ask_about_overpayment(record: str, paid_cents: int, owed_cents: int, rest: str = "") -> None:
    """Ask before recording more than is owed, for every kind of record that takes payments. `rest` ends the sentence with what becomes of it."""
    if paid_cents > owed_cents:
        ask_first(
            "overpayment",
            f"Record an overpayment on {record}?",
            because=[f"A payment of {format_cents(paid_cents)} is more than the {format_cents(owed_cents)} still owed{rest}."],
            button="Record overpayment",
        )


def ask_to_mark_paid(conn: Conn, record: str, cents: int, email: str | None, rest: str = "") -> None:
    """Ask before a whole fee is recorded as received in one click, for every kind of record. `rest` is as above."""
    if cents > 0:
        ask_first(
            "mark_paid",
            f"Mark {record} as paid?",
            because=[f"A payment of {format_cents(cents)} is recorded{rest}.", who_is_told(conn, [email], "a receipt")],
            button="Mark paid",
        )


def ask_to_waive(conn: Conn, record: str, cents: int, emails: Sequence[str | None] = (), *, but: str = "") -> None:
    """Ask before money that is owed is forgiven, for every kind of record.

    `emails` is whoever hears of it, if anybody. `but` is what is owed all the same.
    """
    if cents > 0 or but:
        ask_first(
            "waive",
            f"Waive {record}?",
            because=[f"{format_cents(cents)} will no longer be owed.", but, who_is_told(conn, emails)],
            button="Waive it",
            danger=True,
        )
