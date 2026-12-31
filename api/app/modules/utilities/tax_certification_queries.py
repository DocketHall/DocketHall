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

"""The SQL behind the county tax roll. The rules are in tax_certification."""
from __future__ import annotations

from psycopg import sql

from ...db.rows import Conn, Row
from ...payments.bill_status import IS_OPEN
from .common import _ACCOUNT_COLS

_NOT_YET_CERTIFIED = "previous_balance_cents > %s AND (tax_certified_year IS NULL OR tax_certified_year < %s)"


def certified_roll(conn: Conn, year: int) -> list[Row]:
    """What was sent to the county for `year`."""
    return conn.execute(
        "SELECT account_id, account_number, parcel_id, service_address, customer_name, account_status, "
        "balance_cents, admin_fee_cents, certified_at FROM utility_tax_certifications WHERE tax_year = %s "
        "ORDER BY parcel_id ASC, service_address ASC, account_number ASC",
        (year,),
    ).fetchall()


def accounts_owing(conn: Conn, more_than_cents: int, year: int) -> list[Row]:
    """Accounts that owe more than this and are not certified for `year`, in the order of the roll."""
    return conn.execute(
        sql.SQL(
            f"SELECT {{}} FROM utility_accounts WHERE {_NOT_YET_CERTIFIED} "
            "ORDER BY parcel_id ASC, service_address ASC, account_number ASC"
        ).format(sql.SQL(_ACCOUNT_COLS)),
        (more_than_cents, year),
    ).fetchall()


def lock_accounts_owing(conn: Conn, more_than_cents: int, year: int) -> list[Row]:
    """The same accounts, locked in id order as everything that locks accounts does."""
    return conn.execute(
        sql.SQL(f"SELECT {{}} FROM utility_accounts WHERE {_NOT_YET_CERTIFIED} ORDER BY id ASC FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
        (more_than_cents, year),
    ).fetchall()


def lock_open_bills(conn: Conn, account_id: int) -> None:
    conn.execute(
        "SELECT id FROM municipal_bills "
        "WHERE utility_account_id = %s AND " + IS_OPEN + " FOR UPDATE",
        (account_id,),
    ).fetchall()


def take_off_ledger(conn: Conn, account_id: int, balance_cents: int, year: int) -> bool:
    """Mark the account certified for `year` and lower its balance. False when it already was certified."""
    return conn.execute(
        "UPDATE utility_accounts SET tax_certified_year = %s, tax_certified_at = now(), "
        "previous_balance_cents = previous_balance_cents - %s, updated_at = now() "
        "WHERE id = %s AND (tax_certified_year IS NULL OR tax_certified_year < %s) RETURNING id",
        (year, balance_cents, account_id, year),
    ).fetchone() is not None


def add_to_certified_roll(conn: Conn, year: int, account: dict, username: str) -> None:
    conn.execute(
        "INSERT INTO utility_tax_certifications (tax_year, account_id, account_number, parcel_id, service_address, "
        "customer_name, account_status, balance_cents, admin_fee_cents, certified_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            year, account["account_id"], account["account_number"], account["parcel_id"], account["service_address"],
            account["customer_name"], account["status"], account["balance_cents"], account["admin_fee_cents"], username,
        ),
    )
