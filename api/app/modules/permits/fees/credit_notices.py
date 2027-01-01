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

"""Emails that tell an applicant about a refund, a waiver, or an escrow change or cost on their permit."""
from __future__ import annotations

from ....messages.mail import send_direct_email
from ....values.money import format_cents
from ....db.rows import Conn, Row
from ....messages.told import was_told
from ..applications.whose_permit import resolve_applicant_email
from ..links import own_permit_link

# entry type: (headline, what happened, what the entry is called when it is corrected or removed)
_CREDITS = {
    "refund": ("Refund Recorded", "The city recorded a refund of {amount} to you", "refund"),
    "waiver": ("Fee Waived", "The city waived {amount} of the fees", "fee waiver"),
    "escrow_deposit": ("Escrow Deposit Received", "The city received an escrow deposit of {amount}", "escrow deposit"),
    "escrow_refund": ("Escrow Released", "The city released {amount} of the escrow deposit", "escrow release"),
    "escrow_charge": ("Consultant Cost Charged to Escrow", "The city charged {amount} of consultant costs to the escrow deposit", "consultant cost"),
}


def _what_happened(kind: str, amount: str, change: str) -> tuple[str, str]:
    headline, added, name = _CREDITS[kind]
    if change == "corrected":
        return f"{name.capitalize()} Corrected", f"The city corrected the {name}, which is now {amount},"
    if change == "removed":
        return f"{name.capitalize()} Removed", f"The city removed the {name} of {amount}"
    return headline, added.format(amount=amount)


def tell_applicant_of_credit(conn: Conn, permit: dict, kind: str, cents: int, *, change: str = "added") -> str:
    """Email the applicant what was recorded and what the permit stands at now, and answer whether they were told.

    Other kinds of entry send nothing here, and answer "".
    """
    email = resolve_applicant_email(conn, permit)
    if kind not in _CREDITS:
        return ""
    headline, happened = _what_happened(kind, format_cents(cents), change)
    summary = permit["fee_summary"]
    lines = [f"{happened} on permit {permit['permit_number']} ({permit['property_address']}).",
             f"Balance due now: {format_cents(summary['balance_due_cents'])}."]
    if kind.startswith("escrow"):
        lines.append(f"Escrow the city holds now: {format_cents(summary['escrow_held_cents'])}.")
    lines.append("Contact City Hall if you have questions.")
    return was_told(email, send_direct_email(
        [email],
        f"Permit {permit['permit_number']}: {headline}",
        "\n\n".join(lines),
        link_path=f"/app{own_permit_link(permit['id'])}",
        conn=conn,
    ))


def tell_applicant_of_edit(conn: Conn, permit: dict, before: Row, after: Row) -> None:
    """The same for a saved entry: its amount was corrected, or a fee line was waived or is charged again."""
    kind, cents = before["entry_type"], after["amount_cents"]
    if kind == "fee":
        was_waived, is_waived = before["status"] == "waived", after["status"] == "waived"
        if was_waived != is_waived:
            tell_applicant_of_credit(conn, permit, "waiver", cents, change="added" if is_waived else "removed")
    elif cents != before["amount_cents"]:
        tell_applicant_of_credit(conn, permit, kind, cents, change="corrected")
