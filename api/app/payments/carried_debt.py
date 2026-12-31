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

"""What a utility statement carries from before, and what becomes of it when the statement is undone.

A statement asks for its own charges and for what the account owed. The account's older statements are closed as rolled over.
Each keeps the statement it went into and what was unpaid of it, and the statement keeps the rest (`Carried`). So undoing one
gives back exactly what it took: only its own charges are deleted, waived or cancelled, and what was paid on it still counts.
"""
from collections.abc import Callable, Iterable
from datetime import date
from typing import NamedTuple

from psycopg import sql
from psycopg.types.json import Jsonb

from ..values.money import format_cents, read_signed_cents
from ..db.rows import Conn, Row, returned_row
from .account_balances import account_name, carry_charge_forward, follow_bill
from .bill_parts import save_parts
from .bill_queries import BILL_COLS
from .bill_status import open_status, unpaid_cents

CERTIFIED_LINE = "Past-due balance certified to property taxes"
# Beside it when the charges of the statement itself are certified, but not all that it carries.
CERTIFIED_CHARGES_LINE = "Past-due charges certified to property taxes"
GIVEN_BACK_LINE = "Earlier balance, asked for apart from this statement again"
CREDIT_BACK_LINE = "Credit that was used, given back to the account"
TAKEN_OFF_LINE = "Taken off on a later statement"


class Carried(NamedTuple):
    """What a statement took over from the account, in cents. What is left of ``debt`` after its rolled-over statements was on none."""

    account: int | None  # none for one that was deleted since
    debt: int = 0
    credit: int = 0  # used up by this statement
    off: int = 0  # a payment or a credit typed on the statement, which counts for the oldest debt first


def _cents(shown: str | None) -> int:
    """An amount as a statement shows it: "$5.00", "-$5.00", "$5.00CR", or a dash for none."""
    return read_signed_cents((shown or "").removesuffix("CR").removesuffix("\u2014")) or 0


def _carried(bill: Row) -> Carried:
    if bill["carried_debt_cents"] is not None:
        return Carried(bill["carried_from"], bill["carried_debt_cents"], bill["carried_credit_cents"], bill["carried_off_cents"])
    meta = bill["statement_meta"] or {}
    # A statement from before this was kept says it only in what it shows. Any other bill carries nothing.
    before = _cents(meta.get("previous_balance_display")) + _cents(meta.get("credit_left_display"))
    before += sum(_cents(line.get("amount")) for line in bill["line_items"] or [] if line.get("label") in (CERTIFIED_LINE, GIVEN_BACK_LINE))
    off = _cents(meta.get("payments_display")) - min(0, _cents(meta.get("adjustments_display")))
    return Carried(bill["utility_account_id"], max(0, before), max(0, -before), off)


def _kept(carried: Carried) -> dict:
    """The columns that keep it (``bill_parts.py``)."""
    return {
        "carried_from": carried.account, "carried_debt_cents": carried.debt, "carried_credit_cents": carried.credit,
        "carried_off_cents": carried.off,
    }


def roll_over_earlier_statements(conn: Conn, statement: Row, *, balance_cents: int, credit_left_cents: int, off_cents: int) -> list[str]:
    """Close the account's other open utility bills, whose balance the new statement carries. Gives their numbers.

    `balance_cents` is what the account owed before it, and `credit_left_cents` the credit it did not use up.
    """
    closed = conn.execute(
        "UPDATE municipal_bills SET payment_status = 'rolled_over', updated_at = now() "
        "WHERE bill_type = 'utility' AND utility_account_id = %s "
        "AND id <> %s AND payment_status IN ('unpaid', 'partial') RETURNING id, reference_number, amount_due_cents, amount_paid_cents",
        (statement["utility_account_id"], statement["id"]),
    ).fetchall()
    for bill in closed:
        save_parts(conn, bill["id"], {"rolled_into": statement["id"]})
    on_bills = sum(unpaid_cents(bill) for bill in closed)
    on_none = balance_cents + credit_left_cents - on_bills
    save_parts(conn, statement["id"], _kept(Carried(
        statement["utility_account_id"], on_bills + max(0, on_none), max(0, -on_none), off_cents
    )))
    return [bill["reference_number"] for bill in closed]


def _rolled_into(conn: Conn, statement: Row) -> list[Row]:
    """The statements that it carries, oldest first."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills WHERE payment_status = 'rolled_over' "  # harmless: the mark is taken off with the status
            "AND id IN (SELECT bill_id FROM utility_statements WHERE rolled_into = %s) ORDER BY id FOR UPDATE"
        ).format(sql.SQL(BILL_COLS)),
        (statement["id"],),
    ).fetchall()


# ------------------------------------------------------------------ taking part of it off


def _signed_own_cents(bill: Row) -> int:
    """Its own charges. Below zero when staff lowered the statement by more than those."""
    carried = _carried(bill)
    return (bill["amount_due_cents"] or 0) + carried.credit + carried.off - carried.debt


def own_unpaid_cents(bill: Row) -> int:
    """What is still owed of a bill's own charges. A payment counts for the oldest debt first."""
    return min(unpaid_cents(bill), max(0, _signed_own_cents(bill)))


def _lower(conn: Conn, bill: Row, lines: dict[str, int], carried: Carried, after_due: str = "") -> Row:
    """Lower a statement by the cents of each of these lines, which it then shows. `after_due` is its new amount if paid late."""
    items = [*(bill["line_items"] or []), *({"label": label, "amount": format_cents(-cents)} for label, cents in lines.items() if cents)]
    meta = {key: value for key, value in (bill["statement_meta"] or {}).items() if key != "after_due_date_amount"}
    if after_due:
        meta["after_due_date_amount"] = after_due
    save_parts(conn, bill["id"], {"statement_meta": Jsonb(meta), **_kept(carried)})
    return returned_row(conn.execute(
        f"UPDATE municipal_bills SET amount_due_cents = %s, line_items = %s, updated_at = now() WHERE id = %s RETURNING {BILL_COLS}",
        ((bill["amount_due_cents"] or 0) - sum(lines.values()), Jsonb(items), bill["id"]),
    ))


def _take_off_older(conn: Conn, bill: Row, cents: int, label: str) -> Row:
    """Lower a statement that a later one carries. What it carries itself is older, so that goes first."""
    older = min(cents, unpaid_cents(bill) - own_unpaid_cents(bill))
    return _lower(conn, bill, {label: cents}, _take_off_carried(conn, bill, older, label))


def _take_off_carried(conn: Conn, bill: Row, cents: int, label: str) -> Carried:
    """Take this much off what a statement carries, on the statements that it came from too. Gives what it carries then."""
    carried, olds = _carried(bill), _rolled_into(conn, bill)
    left = cents - min(cents, max(0, carried.debt - sum(map(unpaid_cents, olds))))
    for old in olds:
        part = min(left, unpaid_cents(old))
        left -= part
        if part and part == unpaid_cents(old) and label == CERTIFIED_LINE:
            _certify(conn, old)
        elif part:
            _take_off_older(conn, old, part, label)
    return carried._replace(debt=carried.debt - cents)


def _certify(conn: Conn, bill: Row) -> None:
    conn.execute("UPDATE municipal_bills SET payment_status = 'certified_to_tax', updated_at = now() WHERE id = %s", (bill["id"],))


def is_partly_certified(bill: Row) -> bool:
    return any(line.get("label") in (CERTIFIED_LINE, CERTIFIED_CHARGES_LINE) for line in bill["line_items"] or [])


def has_later_payment(bill: Row) -> bool:
    """Whether something typed on a later statement counts for this one, so that it is not deleted with it."""
    return any(line.get("label") == TAKEN_OFF_LINE for line in bill["line_items"] or [])


def not_yet_due_cents(conn: Conn, account_ids: Iterable[int], today: date) -> dict[int, int]:
    """The charges not yet past due in the balance of each of these accounts.

    A statement rolled into a newer one still has its own due date. A bill with no due date is never past due.
    """
    rows = conn.execute(
        f"SELECT {BILL_COLS} FROM municipal_bills "
        "WHERE bill_type = 'utility' "
        "AND utility_account_id = ANY(%s) "  # harmless: the totals are kept by account, and the caller asks for its own
        "AND ((payment_status IN ('unpaid', 'partial') AND (due_date IS NULL OR due_date >= %s)) "
        "OR (payment_status = 'rolled_over' AND due_date >= %s))",
        (sorted(account_ids), today, today),
    ).fetchall()
    totals: dict[int, int] = {}
    for bill in rows:
        account = bill["utility_account_id"]
        totals[account] = totals.get(account, 0) + own_unpaid_cents(bill)
    return totals


def certify_open_statements(conn: Conn, account_id: int, today: date, after_due: Callable[[int], str]) -> None:
    """Move what is past due on the account's open utility bills to county property taxes.

    What is not past due stays payable: the bill's own charges, and those of an earlier statement that it carries. A bill
    with nothing else is closed. ``after_due`` gives the new amount of the others if paid late.
    """
    bills = conn.execute(
        f"SELECT {BILL_COLS} FROM municipal_bills "
        "WHERE bill_type = 'utility' AND utility_account_id = %s "
        "AND payment_status IN ('unpaid', 'partial') ORDER BY id DESC FOR UPDATE",
        (account_id,),
    ).fetchall()
    late = {bill["id"] for bill in bills if bill["due_date"] and bill["due_date"] < today}
    not_due = not_yet_due_cents(conn, [account_id], today).get(account_id, 0)
    # Of statements rolled into these, whose own due date has not come.
    carried_not_due = not_due - sum(own_unpaid_cents(bill) for bill in bills if bill["id"] not in late)
    for bill in bills:
        owed, own = unpaid_cents(bill), own_unpaid_cents(bill)
        past_due = owed if bill["id"] in late else owed - own
        stays = min(past_due, max(0, carried_not_due))
        carried_not_due -= stays
        certified = past_due - stays
        if certified >= owed:
            _certify(conn, bill)
        elif certified:
            charges = min(certified, own) if bill["id"] in late else 0
            older = certified - charges
            _lower(
                conn, bill, {CERTIFIED_CHARGES_LINE: charges, CERTIFIED_LINE: older},
                _take_off_carried(conn, bill, older, CERTIFIED_LINE), after_due(owed - certified),
            )


# ------------------------------------------------------------------ undoing the statement


def _move_payment(conn: Conn, statement: Row, old: Row, cents: int) -> Row:
    """What was paid of an older statement on a later one counts on the older one, on the day and by the way it was paid."""
    for bill, kind, other in ((statement, "moved_out", old), (old, "moved_in", statement)):
        moved = returned_row(conn.execute(
            "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by, created_at) "
            "SELECT %(bill)s, %(kind)s, %(cents)s, COALESCE(p.payment_method, ''), COALESCE(p.payment_ref, ''), %(reason)s, "
            "COALESCE(p.recorded_by, ''), COALESCE(p.created_at, now()) FROM (SELECT 1) one LEFT JOIN LATERAL ("
            "SELECT * FROM bill_transactions WHERE bill_id = %(paid_on)s AND kind IN ('payment', 'moved_in') ORDER BY id DESC LIMIT 1) p ON TRUE "
            "RETURNING payment_method, payment_ref, created_at",
            {"bill": bill["id"], "kind": kind, "cents": cents, "paid_on": statement["id"],
             "reason": f"{'To' if kind == 'moved_out' else 'Paid on'} {other['reference_number']}"},
        ))
    conn.execute(
        "UPDATE municipal_bills SET amount_paid_cents = amount_paid_cents - %s, updated_at = now() WHERE id = %s", (cents, statement["id"]),
    )
    return returned_row(conn.execute(
        "UPDATE municipal_bills SET amount_paid_cents = COALESCE(amount_paid_cents, 0) + %s, payment_method = %s, "
        f"payment_ref = %s, paid_at = %s, updated_at = now() WHERE id = %s RETURNING {BILL_COLS}",
        (cents, moved["payment_method"], moved["payment_ref"], moved["created_at"], old["id"]),
    ))


def _open_again(conn: Conn, old: Row, moved: int) -> str:
    """Take the older statement out of the one that carried it, and say what it asks for."""
    unpaid = unpaid_cents(old)
    status = open_status(old["amount_due_cents"] or 0, old["amount_paid_cents"] or 0) if unpaid else "paid"
    save_parts(conn, old["id"], {"rolled_into": None})
    opened = returned_row(conn.execute(
        "UPDATE municipal_bills SET payment_status = %s, "
        f"paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) END, updated_at = now() WHERE id = %s RETURNING {BILL_COLS}",
        (status, status, old["id"]),
    ))
    follow_bill(conn, old, opened)
    number = old["reference_number"]
    if moved:
        return f"{format_cents(moved)} of what was paid counts for {number}, " + (
            f"which is open again with {format_cents(unpaid)} to pay." if unpaid else "which is now paid."
        )
    return f"{number} is open again with {format_cents(unpaid)} to pay." if unpaid else f"{number} is now paid."


def _on_account(conn: Conn, cents: int, account_id: int | None) -> str:
    """What no older statement asks for: an opening balance, or a credit."""
    if not cents or not account_id:
        return ""
    return f"{format_cents(abs(cents))}{' of credit' if cents < 0 else ''} goes back on account {account_name(conn, account_id)}."


def give_back(conn: Conn, statement: Row, *, deleted: bool = False) -> tuple[Row, str]:
    """Undo what a statement took over, when it is waived, refunded and cancelled, refunded after that, or about to be deleted.

    Gives the statement with only its own charges, and what to tell staff, "" when it carried nothing. What was paid on it, and
    typed off it, counts for the oldest debt first. The rest is asked for where it was before, and a credit it used is back
    on the account. A deleted statement has no payments, and what was typed on it goes with it.
    """
    carried, olds = _carried(statement), _rolled_into(conn, statement)
    if not (carried.debt or carried.credit or olds):
        return statement, ""
    on_none = carried.debt - sum(map(unpaid_cents, olds))
    # A statement from before shows the debt less the credit that was beside it.
    if on_none < 0:  # harmless: at exactly nothing, nothing is added to either
        carried, on_none = carried._replace(debt=carried.debt - on_none, credit=carried.credit - on_none), 0
    off = 0 if deleted else carried.off + max(0, -_signed_own_cents(statement))
    typed_off = min(off, on_none)
    on_none -= typed_off
    paid = statement["amount_paid_cents"] or 0
    stays_paid = min(paid, on_none)  # older debt with no bill of its own to count it on
    paid -= stays_paid
    asked = on_none - stays_paid
    said = []
    moved_out = 0
    for old in olds:
        cents = min(off - typed_off, unpaid_cents(old))
        typed_off += cents
        if cents:
            old = _take_off_older(conn, old, cents, TAKEN_OFF_LINE)
        moved = min(paid - moved_out, unpaid_cents(old))
        moved_out += moved
        if moved:
            old = _move_payment(conn, statement, old, moved)
        asked += unpaid_cents(old)
        said.append(_open_again(conn, old, moved))
    to_account = on_none - stays_paid - carried.credit
    carry_charge_forward(conn, carried.account, to_account)
    if not deleted:
        statement = _lower(
            conn, statement, {GIVEN_BACK_LINE: carried.debt - typed_off - stays_paid, CREDIT_BACK_LINE: -carried.credit},
            Carried(carried.account, debt=stays_paid),
        )
    first = f"It carried {format_cents(asked)} from before." if asked else ""
    return statement, " ".join(line for line in (first, *said, _on_account(conn, to_account, carried.account)) if line)
