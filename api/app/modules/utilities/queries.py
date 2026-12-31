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

"""The SQL behind statements, batches and late fees. The rules are in billing."""
from __future__ import annotations

from psycopg import sql

from ...payments import _BILL_COLS
from ...payments.bill_queries import TO_BE_EMAILED, find_bills
from ...payments.bill_status import IS_OPEN
from ...rows import Conn, Row, returned_row
from ...writes import NOW, update_row
from .common import _ACCOUNT_COLS, _SETTINGS_COLS


# Statements whose customer is still to be emailed. One that was paid or replaced meanwhile needs no email.
_TO_RELEASE = f"{TO_BE_EMAILED} AND {IS_OPEN}"


def billing_settings(conn: Conn) -> Row:
    """The city's billing settings, added with their defaults if they are missing."""
    conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    return returned_row(conn.execute(
        sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))
    ))


def locked_account(conn: Conn, account_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
        (account_id,),
    ).fetchone()


def account_numbered(conn: Conn, account_number: str) -> int | None:
    row = conn.execute("SELECT id FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)", (account_number.strip(),)).fetchone()
    return row["id"] if row else None


def is_outside_city(conn: Conn, account_number: str) -> bool:
    """Where the account with this number is. False when there is none."""
    row = conn.execute("SELECT outside_city FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)", (account_number,)).fetchone()
    return bool(row and row["outside_city"])


def update_account(conn: Conn, account_id: int, changes: dict) -> None:
    update_row(conn, "utility_accounts", {**changes, "updated_at": NOW}, {"id": account_id})


def newest_batches(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT statement_meta->>'batch_id' AS batch_id, "
        "COUNT(*) AS bill_count, "
        "COUNT(*) FILTER (WHERE payment_status = 'paid') AS paid_count, "
        f"COUNT(*) FILTER (WHERE {_TO_RELEASE}) AS held_count, "
        "MIN(created_at) AS created_at, "
        "MAX(statement_meta->>'billing_date') AS billing_date "
        "FROM municipal_bills "
        "WHERE bill_type = 'utility' AND COALESCE(statement_meta->>'batch_id', '') <> '' "
        "GROUP BY statement_meta->>'batch_id' "
        "ORDER BY MIN(created_at) DESC LIMIT 25"
    ).fetchall()


def lock_held_statements(conn: Conn, batch_id: str, bill_id: int | None) -> list[Row]:
    """Those of a batch, or the one with this id, that are still to be emailed."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills WHERE bill_type = 'utility' AND {} "
            "AND (id = %s OR (%s <> '' AND statement_meta->>'batch_id' = %s)) ORDER BY id FOR UPDATE"
        ).format(sql.SQL(_BILL_COLS), sql.SQL(_TO_RELEASE)),
        (bill_id, batch_id, batch_id),
    ).fetchall()


def search_statements(conn: Conn, text: str, payment_status: str, limit: int) -> list[Row]:
    """The newest utility bills. ``text`` is looked for in the number, the account, the customer and the address."""
    searched = ("reference_number", "account_number", "payer_name", "service_address")
    return find_bills(conn, ["utility"], text=text, searched=searched, payment_status=payment_status, limit=limit)


def statements_in_batch(conn: Conn, batch_id: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills "
            "WHERE bill_type = 'utility' AND statement_meta->>'batch_id' = %s "
            "ORDER BY id ASC LIMIT %s OFFSET %s"
        ).format(sql.SQL(_BILL_COLS)),
        (batch_id, limit, offset),
    ).fetchall()
