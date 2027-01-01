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

"""What staff are asked, or refused, before a permit's fees change."""

from ....saving.ask_first import ask_first
from ....values.field_errors import field_error
from ....values.money import format_cents
from ....payments.payment_receipts import ask_about_overpayment, ask_to_waive
from ....db.rows import Conn, Row
from ....messages.told import who_is_told
from ..loading import get_permit_or_404
from ..applications.whose_permit import resolve_applicant_email
from ....text.words import counted


def _still_owed(permit: dict) -> int:
    """What is left on a permit, asked for or not."""
    summary = permit["fee_summary"]
    return summary["balance_due_cents"] + summary["not_collected_cents"]


def ask_before_overpaying(conn: Conn, permit_id: int, cents: int) -> None:
    permit = get_permit_or_404(conn, permit_id)
    ask_about_overpayment(f"permit {permit['permit_number']}", cents, _still_owed(permit))


def ask_before_charging_escrow(conn: Conn, permit_id: int, cents: int) -> None:
    """Ask before a consultant's cost goes past the escrow: the applicant is billed for the rest at once."""
    permit = get_permit_or_404(conn, permit_id)
    held = permit["fee_summary"]["escrow_held_cents"]
    if cents <= held:
        return
    ask_first(
        "charge_past_escrow",
        f"Charge {format_cents(cents)} to permit {permit['permit_number']}?",
        because=[
            f"The city holds {format_cents(held)} in escrow. The other {format_cents(cents - held)} is added to what the applicant owes.",
            who_is_told(conn, [resolve_applicant_email(conn, permit)]),
        ],
        button="Charge cost",
    )


def ask_before_waiving(conn: Conn, permit_id: int, cents: int, fee: str = "") -> None:
    """Ask before some of a permit's fees are forgiven. More than is owed is refused: the rest would silently take off the next fee."""
    permit = get_permit_or_404(conn, permit_id)
    owed = _still_owed(permit)
    if cents > owed:
        raise field_error(f"Only {format_cents(owed)} is owed, so no more than that can be waived", "amount_dollars")
    record = f'"{fee}" on permit {permit["permit_number"]}' if fee else f"{format_cents(cents)} of permit {permit['permit_number']}"
    ask_to_waive(conn, record, cents, [resolve_applicant_email(conn, permit)])


def ask_before_waiving_all(conn: Conn, permit: dict) -> int:
    """The same when the whole permit is set to waived. Gives the cents to waive."""
    owed = _still_owed(permit)
    if not owed and permit["fee_summary"]["payments_cents"]:
        raise field_error("Nothing is owed on this permit, so there is nothing to waive.", "payment_status")
    ask_to_waive(conn, f"the fee of permit {permit['permit_number']}", owed, [resolve_applicant_email(conn, permit)])
    return owed


def ask_before_replacing_quote(conn: Conn, permit_id: int, description: str, cents: int) -> None:
    """The first fee line of a permit takes the place of its quoted fee. Staff may be typing that fee in, or adding to it."""
    permit = get_permit_or_404(conn, permit_id)
    quoted = permit["fee_amount_cents"]
    if not quoted or any(entry["entry_type"] == "fee" for entry in permit["fee_entries"]):
        return
    ask_first(
        "replace_quote",
        f"Add “{description}” to permit {permit['permit_number']}?",
        because=[
            f"The quoted fee of {format_cents(quoted)} is not on the ledger. The first line there takes its place.",
            f"With this line of {format_cents(cents)}, the fees come to {format_cents(cents)}.",
            "To charge both, answer no, add a line for the quoted fee, and then this one.",
        ],
        button="Add fee",
    )


def ask_before_refunding(conn: Conn, permit: dict, kind: str, cents: int) -> None:
    ask_first(
        "record_refund",
        f"Record {kind} of {format_cents(cents)} on permit {permit['permit_number']}?",
        because=["No money is sent. Return it yourself.", who_is_told(conn, [resolve_applicant_email(conn, permit)])],
        button="Record refund",
    )


def ask_before_removing(entry: Row) -> None:
    ask_first(
        "remove_fee_entry",
        f'Remove "{entry["description"]}" ({format_cents(entry["amount_cents"])}) from the ledger?',
        because="This cannot be undone. To have it again, enter it again.",
        button="Remove",
        danger=True,
    )


def ask_before_replacing(removed: list[Row]) -> None:
    """A new calculation takes the place of earlier ones."""
    if removed:
        ask_first(
            "replace_fees",
            f"Replace {counted(len(removed), 'fee')} with the new calculation?",
            because=[
                *(f"{line['description']}: {format_cents(line['amount_cents'])}" for line in removed),
                "The old lines are removed. This cannot be undone.",
            ],
            button="Replace fees",
            danger=True,
        )
