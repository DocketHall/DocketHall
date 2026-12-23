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

from ..writes import insert_row, insert_row_if_new, update_row
from ..rows import Conn, Row, require_row

# The other bills, "misc", need no module.
BILL_TYPE_MODULES = {"utility": "utilities", "citation": "citations", "license": "licensing"}


def insert_bill(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "municipal_bills", values, returning)


def insert_numbered_bill(conn: Conn, values: dict, number_for: Callable[[int], str], returning: str = "id, reference_number") -> Row:
    """Insert under the temporary `reference_number` in `values`, then number the bill from its ID."""
    bill_id = insert_bill(conn, values)["id"]
    return require_row(update_row(conn, "municipal_bills", {"reference_number": number_for(bill_id)}, {"id": bill_id}, returning))


def insert_bill_if_new(conn: Conn, values: dict) -> Row | None:
    """Insert unless a bill already has this reference number; then None."""
    return insert_row_if_new(conn, "municipal_bills", "reference_number", values)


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
        "RETURNING amount_due_cents",
        values,
    ).fetchone()


def bill_by_reference(conn: Conn, reference_number: str) -> Row | None:
    return conn.execute(
        "SELECT id, bill_type, payment_status, account_number FROM municipal_bills WHERE reference_number = %s",
        (reference_number,),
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


def roll_over_earlier_statements(conn: Conn, account_number: str, new_bill_id: int) -> None:
    """Close the account's other open utility bills, whose balance the new statement carries."""
    conn.execute(
        "UPDATE municipal_bills SET payment_status = 'rolled_over', updated_at = now() "
        "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
        "AND id <> %s AND payment_status IN ('unpaid', 'partial')",
        (account_number, new_bill_id),
    )


def certify_open_statements(conn: Conn, account_number: str) -> None:
    """Close the account's open utility bills, now collected with county property taxes."""
    conn.execute(
        "UPDATE municipal_bills SET payment_status = 'certified_to_tax', updated_at = now() "
        "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
        "AND payment_status IN ('unpaid', 'partial')",
        (account_number,),
    )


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
