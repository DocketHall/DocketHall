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

from ..registry import find_billed_accounts
from ..text.search_words import each_word
from ..saving.writes import insert_row, insert_row_if_new, NOW, update_row
from ..db.rows import Conn, Row, require_row, returned_row
from .bill_parts import PART_COLS, save_parts, split
from .bill_kinds import kind_of
from .bill_status import OPEN_BILL_STATUSES

OWN_COLS = (
    "id, reference_number, bill_type, account_number, payer_name, payer_email, "
    "service_address, description, amount_due_cents, due_date, payment_status, paid_at, "
    "payment_method, payment_ref, notes, created_by, created_at, updated_at, "
    "line_items, amount_paid_cents, late_fee_applied, gl_account_code, notice_held, utility_account_id, last_notice_on"
)
BILL_COLS = f"{OWN_COLS}, {PART_COLS}"
# A utility statement that staff are still to email, after checking it.
TO_BE_EMAILED = "notice_held AND payer_email <> ''"
# Nobody has told this customer what they owe: not by email, and no letter went out. One without an address for email
# gets paper, and nobody records here when that went out.
NOT_SENT_YET = (
    f"{TO_BE_EMAILED} AND NOT EXISTS (SELECT 1 FROM utility_statements letter "
    "WHERE letter.bill_id = municipal_bills.id AND letter.mailed_at IS NOT NULL AND letter.mail_status <> 'canceled')"
)
# What a row of an imported file sets on a bill.
IMPORTED_COLS = (
    "bill_type, account_number, payer_name, payer_email, service_address, description, amount_due_cents, due_date"
)
# Where the ledger looks for what staff type.
SEARCHED_COLUMNS = ("reference_number", "account_number", "payer_name", "payer_email", "service_address", "description")
_DISPUTES = {"contested": ["contested"], "resolved": ["upheld", "dismissed", "waived"], "any": ["contested", "upheld", "dismissed", "waived"]}
CONTESTED = "id IN (SELECT bill_id FROM citation_bills WHERE dispute_status = ANY(%s))"


def card_payments(conn: Conn, item_types: Iterable[str]) -> list[dict]:
    """The card payments credited to items of these types, as plain JSON values for another module's query."""
    rows = conn.execute(
        "SELECT item_type, item_id, session_id, processed_at FROM stripe_processed_sessions WHERE item_type = ANY(%s)",
        (list(item_types),),
    ).fetchall()
    return [{**dict(r), "processed_at": r["processed_at"].isoformat()} for r in rows]


def insert_bill(conn: Conn, values: dict, returning: str = "id") -> Row:
    """Add a bill. The values may be columns of its parts too (``bill_parts.py``)."""
    own, parts = split(_with_account(conn, _paid_if_nothing_is_due(values)))
    bill_id = insert_row(conn, "municipal_bills", own)["id"]
    save_parts(conn, bill_id, parts)
    return returned_row(conn.execute(
        sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s").format(sql.SQL(returning)), (bill_id,)
    ))


def _with_account(conn: Conn, values: dict) -> dict:
    """The values with the utility account that the number on the bill names now. None for any other type of bill."""
    accounts = find_billed_accounts()
    number = (values.get("account_number") or "").strip()
    found = accounts.find(conn, number) if accounts and number and kind_of(values["bill_type"]).accounts else None
    return {**values, "utility_account_id": found}


def give_bills_their_account(conn: Conn, numbers: dict[int, str]) -> None:
    """New accounts take over the bills that already had their number. Give the number of each account by its ID."""
    conn.execute(
        "UPDATE municipal_bills b SET utility_account_id = a.id FROM unnest(%s::bigint[], %s::text[]) AS a(id, number) "
        "WHERE b.bill_type = 'utility' AND b.utility_account_id IS NULL AND UPPER(BTRIM(b.account_number)) = UPPER(BTRIM(a.number))",
        (list(numbers), list(numbers.values())),
    )


def _paid_if_nothing_is_due(values: dict) -> dict:
    """A statement that comes to nothing owes nothing: it is not unpaid, overdue or due a late fee."""
    return {**values, "payment_status": "paid"} if values.get("amount_due_cents") == 0 else values


def insert_numbered_bill(conn: Conn, values: dict, number_for: Callable[[int], str], returning: str = "id, reference_number") -> Row:
    """Insert under the temporary `reference_number` in `values`, then number the bill from its ID."""
    bill_id = insert_bill(conn, values)["id"]
    return require_row(update_row(conn, "municipal_bills", {"reference_number": number_for(bill_id)}, {"id": bill_id}, returning))


def remember_where_carried_from(conn: Conn) -> None:
    """Statements from before kept what they carried by the number of the account."""
    conn.execute(
        "UPDATE utility_statements s SET carried_from = b.utility_account_id FROM municipal_bills b "
        "WHERE b.id = s.bill_id AND s.carried_debt_cents IS NOT NULL AND s.carried_from IS NULL"
    )


def insert_bill_if_new(conn: Conn, values: dict) -> Row | None:
    """Insert unless a bill already has this reference number; then None."""
    return insert_row_if_new(conn, "municipal_bills", "reference_number", _with_account(conn, _paid_if_nothing_is_due(values)))


def upsert_open_bill(conn: Conn, values: dict) -> Row | None:
    """Add the bill, or change the one with this reference number. None if that one is not open: paid, waived or closed in another way.

    `payment_status` is what the new amount makes of the bill.
    """
    return conn.execute(
        "INSERT INTO municipal_bills "
        "(reference_number, bill_type, account_number, payer_name, payer_email, "
        " service_address, description, amount_due_cents, due_date, created_by, payment_status, utility_account_id) "
        "VALUES (%(reference_number)s, %(bill_type)s, %(account_number)s, %(payer_name)s, %(payer_email)s, "
        " %(service_address)s, %(description)s, %(amount_due_cents)s, %(due_date)s, %(created_by)s, %(payment_status)s, %(utility_account_id)s) "
        "ON CONFLICT (reference_number) DO UPDATE SET "
        "bill_type = EXCLUDED.bill_type, account_number = EXCLUDED.account_number, utility_account_id = EXCLUDED.utility_account_id, "
        "payer_name = EXCLUDED.payer_name, payer_email = EXCLUDED.payer_email, "
        "service_address = EXCLUDED.service_address, description = EXCLUDED.description, "
        "amount_due_cents = EXCLUDED.amount_due_cents, payment_status = EXCLUDED.payment_status, "
        "paid_at = CASE WHEN EXCLUDED.payment_status = 'paid' THEN now() ELSE municipal_bills.paid_at END, "
        "due_date = EXCLUDED.due_date, updated_at = now() "
        "WHERE municipal_bills.payment_status IN ('unpaid', 'partial') "
        f"RETURNING reference_number, payment_status, amount_paid_cents, {IMPORTED_COLS}",
        _with_account(conn, values),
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
        clauses.append(sql.SQL(CONTESTED))
        params.append(_DISPUTES[dispute])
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
    fine_cents: int,
) -> None:
    """Change what the citation of a case is for. A blank due date keeps the one it has."""
    save_parts(conn, bill_id, {"citation_fine_cents": fine_cents})
    conn.execute(
        "UPDATE municipal_bills SET amount_due_cents = %s, "
        "due_date = COALESCE(%s, due_date), "
        "service_address = %s, description = %s, line_items = %s::jsonb, updated_at = now() "
        "WHERE id = %s",
        (amount_cents, due_date, service_address, description, json.dumps(line_items), bill_id),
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
    changes, parts = split(changes)
    save_parts(conn, bill_id, parts)
    if {"bill_type", "account_number"} & changes.keys():
        kept = returned_row(conn.execute("SELECT bill_type, account_number FROM municipal_bills WHERE id = %s", (bill_id,)))
        changes["utility_account_id"] = _with_account(conn, {**kept, **changes})["utility_account_id"]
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
    # Asked for again, it is no longer dismissed: it can be contested, and be late, like any other.
    conn.execute("UPDATE citation_bills SET dispute_status = '' WHERE bill_id = %s AND dispute_status IN ('dismissed', 'waived')", (bill_id,))
    return returned_row(conn.execute(
        "UPDATE municipal_bills SET payment_status = %s, amount_paid_cents = %s, "
        "paid_at = CASE WHEN %s = 'paid' THEN paid_at ELSE NULL END, updated_at = now(), "
        # Waived again later, it is staff's own waiver, which reinstating a contractor must not undo.
        "waived_on_revocation = FALSE "
        f"WHERE id = %s RETURNING {BILL_COLS}",
        (status, paid_cents, status, bill_id),
    ))


def delete_bill(conn: Conn, bill_id: int) -> None:
    conn.execute("DELETE FROM municipal_bills WHERE id = %s", (bill_id,))


def waive_fine(conn: Conn, bill_id: int) -> Row:
    """Cancel the bill of a fine that was cleared, keeping it on record with a fine of 0."""
    save_parts(conn, bill_id, {"citation_fine_cents": 0})
    return returned_row(conn.execute(
        "UPDATE municipal_bills SET payment_status = 'waived', updated_at = now() WHERE id = %s "
        "RETURNING bill_type, reference_number, payer_name, payer_email, description, amount_due_cents, amount_paid_cents, notice_held",
        (bill_id,),
    ))


def waive_for_revocation(conn: Conn, reference_start: str) -> list[Row]:
    """Stop collecting on the open bills whose reference starts this way. Money already received stays recorded.

    Each is marked, so that ``restore_revocation_waivers`` can tell it from one that staff waived.
    """
    return conn.execute(
        "UPDATE municipal_bills SET payment_status = 'waived', waived_on_revocation = TRUE, updated_at = now() "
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
        "AND payment_status <> 'refunded' AND NOT (payment_status = 'waived' AND waived_on_revocation)",
        (references,),
    ).fetchall()


def restore_revocation_waivers(conn: Conn, reference_start: str) -> list[Row]:
    """Open again the bills that ``waive_for_revocation`` waived."""
    return conn.execute(
        "UPDATE municipal_bills SET "
        "payment_status = CASE WHEN amount_paid_cents > 0 THEN 'partial' ELSE 'unpaid' END, "
        "waived_on_revocation = FALSE, updated_at = now() "
        "WHERE reference_number LIKE %s AND payment_status = 'waived' AND waived_on_revocation "
        "RETURNING id, reference_number",
        (reference_start + "%",),
    ).fetchall()


def contest_bill(
    conn: Conn, bill_type: str, reference_number: str, reason: str, *, contact_email: str, contact_phone: str
) -> Row | None:
    """Mark a bill that is still owed, all or in part, as contested. None if there is none of this type and number, or it was contested before.

    How to reach the person who contests is kept apart from ``payer_email``, which opens the bill to its owner's account.
    """
    bill = conn.execute(
        "SELECT id FROM municipal_bills WHERE UPPER(reference_number) = %s AND bill_type = %s AND payment_status = ANY(%s) FOR UPDATE",
        (reference_number, bill_type, list(OPEN_BILL_STATUSES)),
    ).fetchone()
    if not bill or not conn.execute(
        "INSERT INTO citation_bills (bill_id, dispute_status, dispute_notes, dispute_contact_email, dispute_contact_phone) "
        "VALUES (%s, 'contested', %s, %s, %s) ON CONFLICT (bill_id) DO UPDATE SET dispute_status = EXCLUDED.dispute_status, "
        "dispute_notes = EXCLUDED.dispute_notes, dispute_contact_email = EXCLUDED.dispute_contact_email, "
        "dispute_contact_phone = EXCLUDED.dispute_contact_phone WHERE citation_bills.dispute_status = '' RETURNING bill_id",
        (bill["id"], reason, contact_email, contact_phone),
    ).fetchone():
        return None
    return conn.execute(f"UPDATE municipal_bills SET updated_at = now() WHERE id = %s RETURNING {BILL_COLS}", (bill["id"],)).fetchone()


def utility_accounts_billed(conn: Conn, reference_numbers: list[str]) -> list[int]:
    """The accounts of the utility bills among these."""
    rows = conn.execute(
        "SELECT DISTINCT utility_account_id AS id FROM municipal_bills "
        "WHERE bill_type = 'utility' AND utility_account_id IS NOT NULL AND reference_number = ANY(%s)",
        (reference_numbers,),
    ).fetchall()
    return [r["id"] for r in rows]


def open_utility_cents(conn: Conn, account_ids: Iterable[int]) -> dict[int, int]:
    """What is still owed on the open utility bills of each of these accounts."""
    rows = conn.execute(
        "SELECT utility_account_id AS account, SUM(GREATEST(0, amount_due_cents - COALESCE(amount_paid_cents, 0)))::bigint AS cents "
        "FROM municipal_bills WHERE bill_type = 'utility' AND payment_status IN ('unpaid', 'partial') "
        "AND utility_account_id = ANY(%s) GROUP BY utility_account_id",
        (sorted(account_ids),),
    ).fetchall()
    return {r["account"]: r["cents"] for r in rows}


def mark_released(conn: Conn, bill_ids: list[int]) -> None:
    """The payers have been emailed, so these no longer wait for it."""
    conn.execute("UPDATE municipal_bills SET notice_held = FALSE, updated_at = now() WHERE id = ANY(%s)", (bill_ids,))


def claim_for_mailing(conn: Conn, bill_id: int, vendor: str) -> bool:
    """Mark a bill as being mailed. False if it was mailed, or someone else is mailing it."""
    return conn.execute(
        "INSERT INTO utility_statements (bill_id, mail_provider, mail_status) VALUES (%s, %s, 'sending') "
        "ON CONFLICT (bill_id) DO UPDATE SET mail_provider = EXCLUDED.mail_provider, mail_status = 'sending' "
        "WHERE utility_statements.mail_job_id = '' "
        "AND utility_statements.mail_status NOT IN ('sending', 'mailed', 'in_transit', 'delivered') "
        "RETURNING bill_id",
        (bill_id, vendor),
    ).fetchone() is not None


def mark_mailed(conn: Conn, bill_id: int, vendor: str, job_id: str) -> None:
    save_parts(conn, bill_id, {"mail_provider": vendor, "mail_job_id": job_id, "mail_status": "mailed", "mailed_at": NOW})


def mark_mailing_failed(conn: Conn, bill_id: int, vendor: str) -> None:
    save_parts(conn, bill_id, {"mail_provider": vendor, "mail_status": "failed"})


def record_mail_progress(conn: Conn, job_id: str, status: str) -> bool:
    """Save what the mail service reported. False if no bill has this job, or its letter already arrived or came back."""
    return conn.execute(
        "UPDATE utility_statements SET mail_status = %s "
        "WHERE mail_job_id = %s AND mail_status NOT IN ('delivered', 'returned') RETURNING bill_id",
        (status, job_id),
    ).fetchone() is not None
