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

from datetime import date

from psycopg import sql

from ...db.rows import Conn, Row, require_row
from ...saving.writes import NOW, insert_row, update_row
from ...text.search_words import each_word
from .totals import WITH_TOTALS


def find_approval(conn: Conn, approval_id: int) -> Row | None:
    return conn.execute(sql.SQL("{} WHERE a.id = %s").format(sql.SQL(WITH_TOTALS)), (approval_id,)).fetchone()


def lock_approval(conn: Conn, approval_id: int) -> Row | None:
    """Two invoices at once wait for each other, or together they could pass the limit unasked."""
    if not conn.execute("SELECT 1 FROM spending_approvals WHERE id = %s FOR UPDATE", (approval_id,)).fetchone():
        return None
    return find_approval(conn, approval_id)


def matching_approvals(conn: Conn, *, show: str, words: str, limit: int, offset: int) -> list[Row]:
    """`show` is a status, or a level of the open ones."""
    return conn.execute(
        sql.SQL(
            "SELECT * FROM ({}) listed WHERE (%s = '' OR status = %s OR (status = 'open' AND level = %s)) "
            "AND concat_ws(' ', code, purpose, vendor, account_code, reference) ILIKE ALL(%s) "
            "ORDER BY status = 'closed', id DESC LIMIT %s OFFSET %s"
        ).format(sql.SQL(WITH_TOTALS)),
        (show, show, show, each_word(words), limit, offset),
    ).fetchall()


def decisions_of(conn: Conn, approval_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, decided_on, reference, limit_cents, month_limit_cents, quarter_limit_cents, created_by FROM spending_decisions WHERE approval_id = %s ORDER BY id DESC", (approval_id,)
    ).fetchall()


def invoices_of(conn: Conn, approval_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, number, invoiced_on, amount_cents, note, permit_number, past_reason, created_by FROM spending_invoices "
        "WHERE approval_id = %s ORDER BY invoiced_on DESC, id DESC", (approval_id,)
    ).fetchall()


def insert_approval(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spending_approvals", values)["id"]


def change_approval(conn: Conn, approval_id: int, changes: dict) -> Row | None:
    return update_row(conn, "spending_approvals", {**changes, "updated_at": NOW}, {"id": approval_id})


def delete_approval_row(conn: Conn, approval_id: int) -> None:
    conn.execute("DELETE FROM spending_approvals WHERE id = %s", (approval_id,))


def insert_decision(conn: Conn, approval_id: int, values: dict) -> int:
    return insert_row(conn, "spending_decisions", {"approval_id": approval_id, **values})["id"]


def spent_around(conn: Conn, approval_id: int, day: date) -> tuple[int, int]:
    """What is spent in the month and in the quarter of this day."""
    row = require_row(conn.execute(
        "SELECT COALESCE(SUM(amount_cents) FILTER (WHERE date_trunc('month', invoiced_on) = date_trunc('month', %(day)s::date)), 0)::bigint AS in_month, "
        "  COALESCE(SUM(amount_cents) FILTER (WHERE date_trunc('quarter', invoiced_on) = date_trunc('quarter', %(day)s::date)), 0)::bigint AS in_quarter "
        "FROM spending_invoices WHERE approval_id = %(approval_id)s",
        {"day": day, "approval_id": approval_id},
    ).fetchone())
    return row["in_month"], row["in_quarter"]


def invoice_with_number(conn: Conn, approval_id: int, number: str) -> Row | None:
    return conn.execute(
        "SELECT invoiced_on, amount_cents FROM spending_invoices WHERE approval_id = %s AND lower(number) = lower(%s)", (approval_id, number)
    ).fetchone()


def insert_invoice(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spending_invoices", values)["id"]


def keep_reason(conn: Conn, invoice_id: int, reason: str) -> None:
    conn.execute("UPDATE spending_invoices SET past_reason = %s WHERE id = %s", (reason, invoice_id))


def delete_invoice_row(conn: Conn, approval_id: int, invoice_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM spending_invoices WHERE approval_id = %s AND id = %s RETURNING number, amount_cents", (approval_id, invoice_id)
    ).fetchone()
