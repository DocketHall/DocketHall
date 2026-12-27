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

"""Giving back what a utility statement carried from before, when the statement is deleted, waived, or refunded and cancelled.

A statement asks for its own charges and for what the account owed before. The older statements are closed as rolled over.
Undoing the new one undoes only its own charges: the older debt is owed again, on the statement it came from.
"""
from decimal import Decimal

from psycopg import sql

from ..money import format_cents, read_signed_cents
from ..rows import Conn, Row
from .account_balances import carry_charge_forward
from .bill_queries import BILL_COLS, GIVEN_BACK_LINE, own_charge_cents, take_off_statement
from .bill_status import open_status, unpaid_cents

PAID_ON_LATER_LINE = "Paid on a later statement"


def _open_again(conn: Conn, statement: Row, cents: int | None) -> tuple[int, list[str]]:
    """Open the statements that rolled into this one, with `cents` between them, or with all that was unpaid.

    A payment counts for the oldest debt first, so what is left is on the newest. Gives what they ask for, and says so.
    """
    total, said = 0, []
    for old in conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills WHERE payment_status = 'rolled_over' "  # harmless: the mark is taken off with the status
            "AND statement_meta->'rolled_into' = to_jsonb(%s::int) "
            "ORDER BY id DESC FOR UPDATE"
        ).format(sql.SQL(BILL_COLS)),
        (statement["id"],),
    ).fetchall():
        unpaid = unpaid_cents(old)
        kept = unpaid if cents is None else min(unpaid, cents - total)
        if kept <= 0:
            continue
        if kept < unpaid:
            old = take_off_statement(conn, old, {PAID_ON_LATER_LINE: unpaid - kept})
        conn.execute(
            "UPDATE municipal_bills SET payment_status = %s, statement_meta = statement_meta - 'rolled_into', updated_at = now() WHERE id = %s",
            (open_status(old["amount_due_cents"], old["amount_paid_cents"] or 0), old["id"]),
        )
        total += kept
        said.append(f"{old['reference_number']} is open again with {format_cents(kept)} to pay.")
    return total, said


def _on_account(cents: int, account_number: str) -> str:
    """What no older statement asks for: an opening balance, or a credit."""
    if not cents:
        return ""
    return f"{format_cents(abs(cents))}{' of credit' if cents < 0 else ''} goes back on account {account_number}."


def _give_back(conn: Conn, statement: Row, cents: int, opened: int, said: list[str]) -> str:
    number = statement["account_number"].strip()
    carry_charge_forward(conn, number, Decimal(cents) / 100)
    carried = f"It carried {format_cents(cents)} from before."
    if cents <= 0:
        carried = ""
    return " ".join(line for line in (carried, *said, _on_account(cents - opened, number)) if line)


def give_back_unpaid(conn: Conn, statement: Row) -> tuple[Row, str]:
    """Take what is unpaid of the older debt off a statement the city gives up, and ask for it where it was before.

    Gives the bill with only its own charges, and what to tell staff, "" when it carried nothing. Any other bill is left as it is.
    """
    cents = max(0, unpaid_cents(statement) - own_charge_cents(statement))
    if statement["bill_type"] != "utility" or not cents:
        return statement, ""
    opened, said = _open_again(conn, statement, cents)
    own = take_off_statement(conn, statement, {GIVEN_BACK_LINE: cents})
    return own, _give_back(conn, statement, cents, opened, said)


def give_back_all(conn: Conn, statement: Row) -> str:
    """Undo what a statement that is about to be deleted did to the account's older balance. Gives what to tell staff.

    Its own charges come off with the bill itself (`follow_bill`). A credit it used, or a payment typed on it, is undone too.
    """
    meta = statement["statement_meta"] or {}
    if statement["bill_type"] != "utility" or "previous_balance_display" not in meta:
        return ""
    returned = sum(-(read_signed_cents(line["amount"]) or 0) for line in statement["line_items"] if line["label"] == GIVEN_BACK_LINE)
    before = (read_signed_cents(meta["previous_balance_display"]) or 0) - returned
    # What it left of a credit is on the account already.
    cents = before + (read_signed_cents(meta.get("credit_left_display")) or 0)
    opened, said = _open_again(conn, statement, None)
    return _give_back(conn, statement, cents, opened, said)
