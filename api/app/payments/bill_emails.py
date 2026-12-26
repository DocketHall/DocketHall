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
from fastapi import Request

from .. import mail
from ..dates import shown_date
from ..money import format_cents
from ..rows import Conn
from .bill_access import lookup_hint, pay_link


def waits_for_release(email: str, amount_cents: int | None) -> bool:
    """Whether a utility bill has an email that staff are still to send, after checking the bill."""
    return bool(email) and (amount_cents or 0) > 0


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
    request: Request | None = None,
) -> bool:
    """Queue the notice of a new bill. Nothing is sent without an address or with nothing to pay."""
    if not email or amount_cents <= 0:
        return False
    body = (
        f"Hello {name or 'Resident'},\n\nA municipal statement ({reference_number}) for {format_cents(amount_cents)} "
        f"has been issued ({description or bill_type}). Due date: {shown_date(due_date) or 'Upon receipt'}.\n\n"
        f"{lookup_hint(bill_type, reference_number)}"
    )
    return bool(mail.send_direct_email(
        [email],
        f"[DocketHall] New {bill_type.title()} Statement — {reference_number}",
        body,
        link_path=pay_link(reference_number),
        request=request,
        conn=conn,
    ))
