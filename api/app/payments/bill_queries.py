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

from datetime import date
from collections.abc import Callable, Iterable
import json

from psycopg import sql

from ..search_words import each_word
from ..writes import insert_row, insert_row_if_new, update_row
from ..rows import Conn, Row, require_row, returned_row
from .bill_status import OPEN_BILL_STATUSES

BILL_COLS = (
    "id, reference_number, bill_type, account_number, payer_name, payer_email, "
    "service_address, description, amount_due_cents, due_date, payment_status, paid_at, "
    "payment_method, payment_ref, notes, created_by, created_at, updated_at, "
    "line_items, amount_paid_cents, late_fee_applied, dispute_status, dispute_notes, dispute_contact_email, dispute_contact_phone, "
    "gl_account_code, statement_meta, "
    "mail_provider, mail_job_id, mail_status, mailed_at, notice_held"
)
# A utility statement that staff are still to email, after checking it.
TO_BE_EMAILED = "notice_held AND payer_email <> ''"
# Nobody has told this customer what they owe: not by email, and no letter went out. One without an address for email
# gets paper, and nobody records here when that went out.
NOT_SENT_YET = f"{TO_BE_EMAILED} AND (mailed_at IS NULL OR mail_status = 'canceled')"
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
    """Add the bill, or change the one with this reference number. None if that one is not open: paid, waived or closed in another way.

    `payment_status` is what the new amount makes of the bill.
    """
    return conn.execute(
        "INSERT INTO municipal_bills "
        "(reference_number, bill_type, account_number, payer_name, payer_email, "
        " service_address, description, amount_due_cents, due_date, created_by, payment_status) "
        "VALUES (%(reference_number)s, %(bill_type)s, %(account_number)s, %(payer_name)s, %(payer_email)s, "
        " %(service_address)s, %(description)s, %(amount_due_cents)s, %(due_date)s, %(created_by)s, %(payment_status)s) "
        "ON CONFLICT (reference_number) DO UPDATE SET "
        "bill_type = EXCLUDED.bill_type, account_number = EXCLUDED.account_number, "
        "payer_name = EXCLUDED.payer_name, payer_email = EXCLUDED.payer_email, "
        "service_address = EXCLUDED.service_address, description = EXCLUDED.description, "
        "amount_due_cents = EXCLUDED.amount_due_cents, payment_status = EXCLUDED.payment_status, "
        "paid_at = CASE WHEN EXCLUDED.payment_status = 'paid' THEN now() ELSE municipal_bills.paid_at END, "
        "due_date = EXCLUDED.due_date, updated_at = now() "
        "WHERE municipal_bills.payment_status IN ('unpaid', 'partial') "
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
        f"SELECT id, payment_status, amount_paid_cents, line_items, {IMPORTED_COLS} FROM municipal_bills WHERE reference_number = %s FOR UPDATE",
        (reference_number,),
    ).fetchone()


def partly_paid_bills(conn: Conn, reference_numbers: Iterable[str]) -> list[int]:
    """The ids of those with these numbers that are paid in part."""
    rows = conn.execute(
        "SELECT id FROM municipal_bills WHERE reference_number = ANY(%s) AND payment_status = 'partial' ORDER BY id", (list(reference_numbers),),
    ).fetchall()
    return [row["id"] for row in rows]


def change_charge(
    conn: Conn,
    bill_id: int,
    *,
    amount_cents: int,
    line_items: list[dict],
    description: str,
    service_address: str,
    due_date: date | None,
    details: dict,
) -> None:
    """Change what a bill is for. A blank due date keeps the one it has, and ``details`` join its other details."""
    conn.execute(
        "UPDATE municipal_bills SET amount_due_cents = %s, "
        "due_date = COALESCE(%s, due_date), "
        "service_address = %s, description = %s, line_items = %s::jsonb, "
        "statement_meta = statement_meta || %s::jsonb, updated_at = now() "
        "WHERE id = %s",
        (amount_cents, due_date, service_address, description, json.dumps(line_items), json.dumps(details), bill_id),
    )


def get_bill(conn: Conn, bill_id: int) -> Row | None:
    return conn.execute(f"SELECT {BILL_COLS} FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()


def lock_bill(conn: Conn, bill_id: int) -> Row | None:
    """The bill, locked. Lock its utility account first."""
    return conn.execute(f"SELECT {BILL_COLS} FROM municipal_bills WHERE id = %s FOR UPDATE", (bill_id,)).fetchone()


def lock_bill_to_delete(conn: Conn, bill_id: int) -> Row | None:
    """The same, with `has_transactions`."""
    return conn.execute(
        f"SELECT {BILL_COLS}, EXISTS (SELECT 1 FROM bill_transactions t WHERE t.bill_id = municipal_bills.id) AS has_transactions "
        "FROM municipal_bills WHERE id = %s FOR UPDATE",
        (bill_id,),
    ).fetchone()


def bill_type_of(conn: Conn, bill_id: int) -> str | None:
    """None if there is no such bill."""
    row = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
    return row["bill_type"] if row else None


def bill_with_reference(conn: Conn, reference_number: str) -> Row | None:
    """The bill with this number, in any capitals."""
    return conn.execute(
        "SELECT id, bill_type, reference_number, payer_email FROM municipal_bills WHERE UPPER(reference_number) = UPPER(%s)",
        (reference_number,),
    ).fetchone()


def change_bill(conn: Conn, bill_id: int, changes: dict) -> Row | None:
    """Save what staff corrected. `payment_status` is always in it, and decides when the bill was paid."""
    sets: list[sql.Composable] = [sql.SQL("updated_at = now()")]
    sets += [sql.SQL("{} = %s").format(sql.Identifier(column)) for column in changes]
    if changes["payment_status"] == "paid":
        sets.append(sql.SQL("paid_at = COALESCE(paid_at, now())"))
    elif changes["payment_status"] in OPEN_BILL_STATUSES:
        sets.append(sql.SQL("paid_at = NULL"))
    return conn.execute(
        sql.SQL("UPDATE municipal_bills SET {} WHERE id = %s RETURNING {}").format(sql.SQL(", ").join(sets), sql.SQL(BILL_COLS)),
        (*changes.values(), bill_id),
    ).fetchone()


def save_payment(conn: Conn, bill_id: int, *, paid_cents: int, status: str, method: str, payment_ref: str, notes: str) -> Row:
    """Set what has been paid on a locked bill. Blank notes keep those it has."""
    return returned_row(conn.execute(
        "UPDATE municipal_bills SET "
        "amount_paid_cents = %s, payment_method = %s, payment_ref = %s, "
        "payment_status = %s, "
        "paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) ELSE paid_at END, "
        "notes = COALESCE(NULLIF(%s, ''), notes), "
        f"updated_at = now() WHERE id = %s RETURNING {BILL_COLS}",
        (paid_cents, method, payment_ref, status, status, notes, bill_id),
    ))


def save_refund(conn: Conn, bill_id: int, *, paid_cents: int, status: str) -> Row:
    """Set what is still paid on a locked bill after a refund."""
    return returned_row(conn.execute(
        "UPDATE municipal_bills SET "
        "amount_paid_cents = %s, payment_status = %s, "
        "paid_at = CASE WHEN %s = 'paid' THEN paid_at ELSE NULL END, "
        f"updated_at = now() WHERE id = %s RETURNING {BILL_COLS}",
        (paid_cents, status, status, bill_id),
    ))


def reopen_bill(conn: Conn, bill_id: int, *, paid_cents: int | None, status: str) -> Row:
    """Ask for a locked bill again."""
    return returned_row(conn.execute(
        "UPDATE municipal_bills SET payment_status = %s, amount_paid_cents = %s, "
        "paid_at = CASE WHEN %s = 'paid' THEN paid_at ELSE NULL END, updated_at = now(), "
        # Waived again later, it is staff's own waiver, which reinstating a contractor must not undo.
        "statement_meta = statement_meta - 'waived_on_revocation', "
        # Asked for again, it is no longer dismissed: it can be contested, and be late, like any other.
        "dispute_status = CASE WHEN dispute_status IN ('dismissed', 'waived') THEN '' ELSE dispute_status END "
        f"WHERE id = %s RETURNING {BILL_COLS}",
        (status, paid_cents, status, bill_id),
    ))


def delete_bill(conn: Conn, bill_id: int) -> None:
    conn.execute("DELETE FROM municipal_bills WHERE id = %s", (bill_id,))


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


def open_bill_numbers(conn: Conn, reference_start: str) -> list[str]:
    """The numbers of the open bills whose reference starts this way."""
    rows = conn.execute(
        "SELECT reference_number FROM municipal_bills "
        "WHERE starts_with(reference_number, %s) AND payment_status IN ('unpaid', 'partial') ORDER BY reference_number",
        (reference_start,),
    ).fetchall()
    return [r["reference_number"] for r in rows]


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
    """Mark a bill that is still owed, all or in part, as contested. None if there is none of this type and number, or it was contested before.

    How to reach the person who contests is kept apart from ``payer_email``, which opens the bill to its owner's account.
    """
    return conn.execute(
        sql.SQL(
            "UPDATE municipal_bills SET dispute_status = 'contested', dispute_notes = %s, "
            "dispute_contact_email = %s, dispute_contact_phone = %s, updated_at = now() "
            "WHERE UPPER(reference_number) = %s AND bill_type = %s AND payment_status = ANY(%s) "
            "  AND COALESCE(dispute_status, '') = '' "
            "RETURNING {}"
        ).format(sql.SQL(BILL_COLS)),
        (reason, contact_email, contact_phone, reference_number, bill_type, list(OPEN_BILL_STATUSES)),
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
