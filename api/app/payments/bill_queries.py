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

"""The SQL that adds and changes bills, shared by the billing screens, imports, utilities and the assistant."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date
import json

from psycopg import sql
from psycopg.types.json import Jsonb

from ..search_words import each_word
from ..money import format_cents, read_signed_cents
from ..writes import insert_row, insert_row_if_new, update_row
from ..rows import Conn, Row, require_row, returned_row
from .bill_status import unpaid_cents

BILL_COLS = (
    "id, reference_number, bill_type, account_number, payer_name, payer_email, "
    "service_address, description, amount_due_cents, due_date, payment_status, paid_at, "
    "payment_method, payment_ref, notes, created_by, created_at, updated_at, "
    "line_items, amount_paid_cents, late_fee_applied, dispute_status, dispute_notes, dispute_contact_email, dispute_contact_phone, "
    "gl_account_code, statement_meta, "
    "mail_provider, mail_job_id, mail_status, mailed_at, notice_held"
)
# What a row of an imported file sets on a bill.
IMPORTED_COLS = (
    "bill_type, account_number, payer_name, payer_email, service_address, description, amount_due_cents, due_date"
)
# Where the ledger looks for what staff type.
SEARCHED_COLUMNS = ("reference_number", "account_number", "payer_name", "payer_email", "service_address", "description")
_DISPUTES = {
    "contested": "dispute_status = 'contested'",
    "resolved": "dispute_status IN ('upheld', 'dismissed', 'waived')",
    "any": "dispute_status <> ''",
}


def card_payments(conn: Conn, item_types: Iterable[str]) -> list[dict]:
    """The card payments credited to items of these types, as plain JSON values for another module's query."""
    rows = conn.execute(
        "SELECT item_type, item_id, session_id, processed_at FROM stripe_processed_sessions WHERE item_type = ANY(%s)",
        (list(item_types),),
    ).fetchall()
    return [{**dict(r), "processed_at": r["processed_at"].isoformat()} for r in rows]


def insert_bill(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "municipal_bills", _paid_if_nothing_is_due(values), returning)


def _paid_if_nothing_is_due(values: dict) -> dict:
    """A statement that comes to nothing owes nothing: it is not unpaid, overdue or due a late fee."""
    return {**values, "payment_status": "paid"} if values.get("amount_due_cents") == 0 else values


def insert_numbered_bill(conn: Conn, values: dict, number_for: Callable[[int], str], returning: str = "id, reference_number") -> Row:
    """Insert under the temporary `reference_number` in `values`, then number the bill from its ID."""
    bill_id = insert_bill(conn, values)["id"]
    return require_row(update_row(conn, "municipal_bills", {"reference_number": number_for(bill_id)}, {"id": bill_id}, returning))


def insert_bill_if_new(conn: Conn, values: dict) -> Row | None:
    """Insert unless a bill already has this reference number; then None."""
    return insert_row_if_new(conn, "municipal_bills", "reference_number", _paid_if_nothing_is_due(values))


def upsert_open_bill(conn: Conn, values: dict) -> Row | None:
    """Add the bill, or change the one with this reference number. None if that one is already settled.

    The amount changes only while nothing has been paid.
    """
    return conn.execute(
        "INSERT INTO municipal_bills "
        "(reference_number, bill_type, account_number, payer_name, payer_email, "
        " service_address, description, amount_due_cents, due_date, created_by) "
        "VALUES (%(reference_number)s, %(bill_type)s, %(account_number)s, %(payer_name)s, %(payer_email)s, "
        " %(service_address)s, %(description)s, %(amount_due_cents)s, %(due_date)s, %(created_by)s) "
        "ON CONFLICT (reference_number) DO UPDATE SET "
        "bill_type = EXCLUDED.bill_type, account_number = EXCLUDED.account_number, "
        "payer_name = EXCLUDED.payer_name, payer_email = EXCLUDED.payer_email, "
        "service_address = EXCLUDED.service_address, description = EXCLUDED.description, "
        "amount_due_cents = CASE WHEN municipal_bills.payment_status = 'unpaid' THEN EXCLUDED.amount_due_cents ELSE municipal_bills.amount_due_cents END, "
        "due_date = EXCLUDED.due_date, updated_at = now() "
        "WHERE municipal_bills.payment_status NOT IN ('paid', 'certified_to_tax', 'rolled_over') "
        f"RETURNING reference_number, payment_status, amount_paid_cents, {IMPORTED_COLS}",
        values,
    ).fetchone()


def find_bills(
    conn: Conn,
    bill_types: Iterable[str],
    *,
    text: str = "",
    searched: Iterable[str] = SEARCHED_COLUMNS,
    payment_status: str = "",
    dispute: str = "",
    limit: int,
    offset: int = 0,
) -> list[Row]:
    """Bills of these types as staff see them, newest first. The caller checks that the person may see each type."""
    clauses: list[sql.Composable] = [sql.SQL("bill_type = ANY(%s)")]
    params: list = [sorted(bill_types)]
    if payment_status:
        clauses.append(sql.SQL("payment_status = %s"))
        params.append(payment_status)
    if dispute:
        clauses.append(sql.SQL(_DISPUTES[dispute]))
    if text:
        clauses.append(sql.SQL("concat_ws(' ', {}) ILIKE ALL(%s)").format(sql.SQL(", ").join(map(sql.Identifier, searched))))
        params.append(each_word(text))
    return conn.execute(
        sql.SQL("SELECT {} FROM municipal_bills WHERE {} ORDER BY id DESC LIMIT %s OFFSET %s").format(
            sql.SQL(BILL_COLS), sql.SQL(" AND ").join(clauses)
        ),
        (*params, limit, offset),
    ).fetchall()


def locked_bill_by_reference(conn: Conn, reference_number: str) -> Row | None:
    """The bill with exactly this number, in the same capitals. Lock its utility account first."""
    return conn.execute(
        f"SELECT id, payment_status, {IMPORTED_COLS} FROM municipal_bills WHERE reference_number = %s FOR UPDATE",
        (reference_number,),
    ).fetchone()


def change_charge(
    conn: Conn,
    bill_id: int,
    *,
    amount_cents: int,
    line_items: list[dict],
    description: str,
    service_address: str,
    due_date: str,
    details: dict,
) -> None:
    """Change what a bill is for. A blank due date keeps the one it has, and ``details`` join its other details."""
    conn.execute(
        "UPDATE municipal_bills SET amount_due_cents = %s, "
        "due_date = COALESCE(NULLIF(%s, ''), due_date), "
        "service_address = %s, description = %s, line_items = %s::jsonb, "
        "statement_meta = statement_meta || %s::jsonb, updated_at = now() "
        "WHERE id = %s",
        (amount_cents, due_date, service_address, description, json.dumps(line_items), json.dumps(details), bill_id),
    )


def waive_fine(conn: Conn, bill_id: int) -> Row:
    """Cancel the bill of a fine that was cleared, keeping it on record with a fine of 0."""
    return returned_row(conn.execute(
        "UPDATE municipal_bills SET payment_status = 'waived', "
        "statement_meta = statement_meta || '{\"citation_fine_cents\": 0}'::jsonb, updated_at = now() WHERE id = %s "
        "RETURNING bill_type, reference_number, payer_name, payer_email, description, amount_due_cents, amount_paid_cents, notice_held",
        (bill_id,),
    ))


def waive_for_revocation(conn: Conn, reference_start: str) -> list[Row]:
    """Stop collecting on the open bills whose reference starts this way. Money already received stays recorded.

    Each is marked, so that ``restore_revocation_waivers`` can tell it from one that staff waived.
    """
    return conn.execute(
        "UPDATE municipal_bills SET payment_status = 'waived', "
        "statement_meta = statement_meta || '{\"waived_on_revocation\": true}'::jsonb, updated_at = now() "
        "WHERE reference_number LIKE %s AND payment_status IN ('unpaid', 'partial') "
        "RETURNING id, reference_number, COALESCE(amount_paid_cents, 0) AS paid_cents",
        (reference_start + "%",),
    ).fetchall()


def standing_bills(conn: Conn, references: list[str]) -> list[Row]:
    """The bills with these references, leaving out any that was refunded or waived because of a revocation."""
    return conn.execute(
        "SELECT id, reference_number, payment_status, amount_due_cents, amount_paid_cents FROM municipal_bills "
        "WHERE reference_number = ANY(%s) "
        "AND payment_status <> 'refunded' AND NOT (payment_status = 'waived' AND statement_meta ? 'waived_on_revocation')",
        (references,),
    ).fetchall()


def restore_revocation_waivers(conn: Conn, reference_start: str) -> list[Row]:
    """Open again the bills that ``waive_for_revocation`` waived."""
    return conn.execute(
        "UPDATE municipal_bills SET "
        "payment_status = CASE WHEN amount_paid_cents > 0 THEN 'partial' ELSE 'unpaid' END, "
        "statement_meta = statement_meta - 'waived_on_revocation', updated_at = now() "
        "WHERE reference_number LIKE %s AND payment_status = 'waived' AND statement_meta ? 'waived_on_revocation' "
        "RETURNING id, reference_number",
        (reference_start + "%",),
    ).fetchall()


def contest_bill(
    conn: Conn, bill_type: str, reference_number: str, reason: str, *, contact_email: str, contact_phone: str
) -> Row | None:
    """Mark an unpaid bill as contested. None if there is none of this type and number, or it was contested before.

    How to reach the person who contests is kept apart from ``payer_email``, which opens the bill to its owner's account.
    """
    return conn.execute(
        sql.SQL(
            "UPDATE municipal_bills SET dispute_status = 'contested', dispute_notes = %s, "
            "dispute_contact_email = %s, dispute_contact_phone = %s, updated_at = now() "
            "WHERE UPPER(reference_number) = %s AND bill_type = %s AND payment_status = 'unpaid' "
            "  AND COALESCE(dispute_status, '') = '' "
            "RETURNING {}"
        ).format(sql.SQL(BILL_COLS)),
        (reason, contact_email, contact_phone, reference_number, bill_type),
    ).fetchone()


def utility_accounts_billed(conn: Conn, reference_numbers: list[str]) -> list[str]:
    """The account number on each utility bill among these."""
    rows = conn.execute(
        "SELECT account_number FROM municipal_bills WHERE bill_type = 'utility' AND reference_number = ANY(%s)",
        (reference_numbers,),
    ).fetchall()
    return [r["account_number"] for r in rows]


def open_utility_cents(conn: Conn, account_numbers: Iterable[str]) -> dict[str, int]:
    """What is still owed on the open utility bills of these accounts, by account number in capitals."""
    rows = conn.execute(
        "SELECT UPPER(account_number) AS number, SUM(GREATEST(0, amount_due_cents - COALESCE(amount_paid_cents, 0)))::bigint AS cents "
        "FROM municipal_bills WHERE bill_type = 'utility' AND payment_status IN ('unpaid', 'partial') "
        "AND UPPER(account_number) = ANY(%s) GROUP BY UPPER(account_number)",
        (sorted(account_numbers),),
    ).fetchall()
    return {r["number"]: r["cents"] for r in rows}


def roll_over_earlier_statements(conn: Conn, account_number: str, new_bill_id: int) -> list[str]:
    """Close the account's other open utility bills, whose balance the new statement carries. Gives their numbers.

    Each keeps the statement it went into, so that undoing that one opens it again (`carried_debt.py`).
    """
    closed = conn.execute(
        "UPDATE municipal_bills SET payment_status = 'rolled_over', "
        "statement_meta = statement_meta || jsonb_build_object('rolled_into', %s::int), updated_at = now() "
        "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
        "AND id <> %s AND payment_status IN ('unpaid', 'partial') RETURNING reference_number",
        (new_bill_id, account_number, new_bill_id),
    ).fetchall()
    return [row["reference_number"] for row in closed]


CERTIFIED_LINE = "Past-due balance certified to property taxes"
# Beside it when the charges of the statement itself are certified, but not all that it carries.
CERTIFIED_CHARGES_LINE = "Past-due charges certified to property taxes"
# When the statement is waived or refunded, and the older debt is asked for again (`carried_debt.py`).
GIVEN_BACK_LINE = "Earlier balance, asked for apart from this statement again"
NOT_OWN_LINES = (CERTIFIED_LINE, GIVEN_BACK_LINE)


def is_partly_certified(bill: Row) -> bool:
    return any(line.get("label") in (CERTIFIED_LINE, CERTIFIED_CHARGES_LINE) for line in bill["line_items"] or [])


def own_charge_cents(bill: Row) -> int:
    """What a bill charges itself, leaving out the balance a utility statement brought forward."""
    amount = bill["amount_due_cents"] or 0
    before = read_signed_cents((bill["statement_meta"] or {}).get("previous_balance_display"))
    if before is None:  # not a statement: nothing brought forward
        return amount
    # A line is a charge, unless it takes off part of what was brought forward.
    charges = sum(read_signed_cents(line.get("amount")) or 0 for line in bill["line_items"] if line.get("label") not in NOT_OWN_LINES)
    return max(0, min(amount, charges))


def take_off_statement(conn: Conn, bill: Row, lines: dict[str, int], after_due: str = "") -> Row:
    """Lower a statement by the cents of each of these lines, which it then shows. `after_due` is its new amount if paid late."""
    items = [*bill["line_items"], *({"label": label, "amount": format_cents(-cents)} for label, cents in lines.items() if cents)]
    meta = {key: value for key, value in (bill["statement_meta"] or {}).items() if key != "after_due_date_amount"}
    if after_due:
        meta["after_due_date_amount"] = after_due
    return returned_row(conn.execute(
        f"UPDATE municipal_bills SET amount_due_cents = %s, line_items = %s, statement_meta = %s, updated_at = now() WHERE id = %s RETURNING {BILL_COLS}",
        (bill["amount_due_cents"] - sum(lines.values()), Jsonb(items), Jsonb(meta), bill["id"]),
    ))


def not_yet_due_cents(conn: Conn, account_numbers: Iterable[str], today: date) -> dict[str, int]:
    """The charges not yet past due in each account's balance, by account number in capitals.

    A statement rolled into a newer one still has its own due date. A bill with no due date is never past due.
    """
    rows = conn.execute(
        "SELECT UPPER(account_number) AS number, amount_due_cents, line_items, statement_meta FROM municipal_bills "
        "WHERE bill_type = 'utility' AND UPPER(account_number) = ANY(%s) "
        "AND ((payment_status IN ('unpaid', 'partial') AND (COALESCE(due_date, '') = '' OR due_date >= %s)) "
        "OR (payment_status = 'rolled_over' AND due_date >= %s))",
        (sorted(n.upper() for n in account_numbers), today.isoformat(), today.isoformat()),
    ).fetchall()
    totals: dict[str, int] = {}
    for r in rows:
        totals[r["number"]] = totals.get(r["number"], 0) + own_charge_cents(r)
    return totals


def certify_open_statements(conn: Conn, account_number: str, today: date, after_due: Callable[[int], str]) -> None:
    """Move what is past due on the account's open utility bills to county property taxes.

    What is not past due stays payable: the bill's own charges, and those of an earlier statement that it carries. A bill
    with nothing else is closed. ``after_due`` gives the new amount of the others if paid late.
    """
    bills = conn.execute(
        f"SELECT {BILL_COLS} FROM municipal_bills "
        "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
        "AND payment_status IN ('unpaid', 'partial') ORDER BY id DESC FOR UPDATE",
        (account_number,),
    ).fetchall()
    late = {bill["id"] for bill in bills if bill["due_date"] and bill["due_date"] < today.isoformat()}
    not_due = not_yet_due_cents(conn, [account_number], today).get(account_number.upper(), 0)
    # Of statements rolled into these, whose own due date has not come.
    carried_not_due = not_due - sum(own_charge_cents(bill) for bill in bills if bill["id"] not in late)
    for bill in bills:
        owed, own = unpaid_cents(bill), own_charge_cents(bill)
        past_due = owed if bill["id"] in late else max(0, owed - own)
        stays = min(past_due, max(0, carried_not_due))
        carried_not_due -= stays
        certified = past_due - stays
        if certified >= owed:
            conn.execute(
                "UPDATE municipal_bills SET payment_status = 'certified_to_tax', updated_at = now() WHERE id = %s",
                (bill["id"],),
            )
        elif certified:
            charges = min(certified, own) if bill["id"] in late else 0
            take_off_statement(
                conn, bill, {CERTIFIED_CHARGES_LINE: charges, CERTIFIED_LINE: certified - charges}, after_due(owed - certified),
            )


def mark_released(conn: Conn, bill_ids: list[int]) -> None:
    """The payers have been emailed, so these no longer wait for it."""
    conn.execute("UPDATE municipal_bills SET notice_held = FALSE, updated_at = now() WHERE id = ANY(%s)", (bill_ids,))


def claim_for_mailing(conn: Conn, bill_id: int, vendor: str) -> bool:
    """Mark a bill as being mailed. False if it was mailed, or someone else is mailing it."""
    return conn.execute(
        "UPDATE municipal_bills SET mail_provider = %s, mail_status = 'sending', updated_at = now() "
        "WHERE id = %s AND COALESCE(mail_job_id, '') = '' "
        "AND COALESCE(mail_status, '') NOT IN ('sending', 'mailed', 'in_transit', 'delivered') "
        "RETURNING id",
        (vendor, bill_id),
    ).fetchone() is not None


def mark_mailed(conn: Conn, bill_id: int, vendor: str, job_id: str) -> None:
    conn.execute(
        "UPDATE municipal_bills SET mail_provider = %s, mail_job_id = %s, "
        "mail_status = 'mailed', mailed_at = now(), updated_at = now() WHERE id = %s",
        (vendor, job_id, bill_id),
    )


def mark_mailing_failed(conn: Conn, bill_id: int, vendor: str) -> None:
    conn.execute(
        "UPDATE municipal_bills SET mail_provider = %s, mail_status = 'failed', updated_at = now() WHERE id = %s",
        (vendor, bill_id),
    )


def record_mail_progress(conn: Conn, job_id: str, status: str) -> bool:
    """Save what the mail service reported. False if no bill has this job, or its letter already arrived or came back."""
    return conn.execute(
        "UPDATE municipal_bills SET mail_status = %s, updated_at = now() "
        "WHERE mail_job_id = %s AND COALESCE(mail_status, '') NOT IN ('delivered', 'returned') "
        "RETURNING id",
        (status, job_id),
    ).fetchone() is not None
