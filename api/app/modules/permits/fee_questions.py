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

from ...ask_first import ask_first, counted
from ...field_errors import field_error
from ...money import format_cents
from ...payment_receipts import ask_about_overpayment, ask_to_waive
from ...rows import Conn, Row
from ...told import who_is_told
from .loading import get_permit_or_404
from .whose_permit import resolve_applicant_email


def _still_owed(permit: dict) -> int:
    """What is left on a permit, asked for or not."""
    summary = permit["fee_summary"]
    return summary["balance_due_cents"] + summary["not_collected_cents"]


def ask_before_overpaying(conn: Conn, permit_id: int, cents: int) -> None:
    permit = get_permit_or_404(conn, permit_id)
    ask_about_overpayment(f"permit {permit['permit_number']}", cents, _still_owed(permit))


def ask_before_waiving(conn: Conn, permit_id: int, cents: int, fee: str = "") -> None:
    """Ask before some of a permit's fees are forgiven. More than is owed is refused: the rest would silently take off the next fee."""
    permit = get_permit_or_404(conn, permit_id)
    owed = _still_owed(permit)
    if cents > owed:
        raise field_error(f"Only {format_cents(owed)} is owed, so no more than that can be waived", "amount_dollars")
    record = f'"{fee}" on permit {permit["permit_number"]}' if fee else f"{format_cents(cents)} of permit {permit['permit_number']}"
    ask_to_waive(conn, record, cents, [resolve_applicant_email(conn, permit)])


def ask_before_waiving_all(conn: Conn, permit: dict) -> None:
    """The same when the whole permit is set to waived."""
    ask_to_waive(conn, f"the fee of permit {permit['permit_number']}", _still_owed(permit), [resolve_applicant_email(conn, permit)])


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
