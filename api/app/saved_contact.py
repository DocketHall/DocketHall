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

"""What people keep on their own account to save typing: a phone number, how to reach them, and their addresses.

Nobody checks any of it. It fills in forms, and must never decide which bills, permits or other records
someone may see. Only the person it belongs to is sent it; the staff user screens leave it out.
"""
from __future__ import annotations

from .rows import Conn, Row
from .writes import NOW, insert_row, update_row

MAX_ADDRESSES = 10

STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "AS", "GU", "MP", "PR", "VI", "AA", "AE", "AP",
}

_ADDRESS_COLUMNS = "id, label, line1, line2, city, state, zip_code, connection, is_mailing"


def _address(row: Row) -> dict:
    return {
        "id": row["id"],
        "label": row["label"],
        "line1": row["line1"],
        "line2": row["line2"],
        "city": row["city"],
        "state": row["state"],
        "zip_code": row["zip_code"],
        "connection": row["connection"],
        "is_mailing": row["is_mailing"],
    }


def addresses_of(conn: Conn, user_id: int) -> list[dict]:
    """The account's addresses, in the order they were added."""
    rows = conn.execute(
        f"SELECT {_ADDRESS_COLUMNS} FROM user_addresses WHERE user_id = %s ORDER BY id", (user_id,)
    ).fetchall()
    return [_address(row) for row in rows]


def contact_details(conn: Conn, user_id: int) -> dict:
    """For the person themselves only. Empty for platform support, which has no account in the city."""
    row = conn.execute("SELECT phone, preferred_contact FROM users WHERE id = %s", (user_id,)).fetchone()
    return {
        "phone": row["phone"] if row else "",
        "preferred_contact": row["preferred_contact"] if row else "",
        "addresses": addresses_of(conn, user_id),
    }


def lock_account(conn: Conn, user_id: int) -> None:
    """Make two changes to one person's addresses wait for each other, so that the limit and the one mailing address hold."""
    conn.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", (user_id,))


def count_addresses(conn: Conn, user_id: int) -> int:
    row = conn.execute("SELECT count(*) AS n FROM user_addresses WHERE user_id = %s", (user_id,)).fetchone()
    return row["n"] if row else 0


def _clear_mailing(conn: Conn, user_id: int) -> None:
    conn.execute("UPDATE user_addresses SET is_mailing = FALSE WHERE user_id = %s AND is_mailing", (user_id,))


def add_address(conn: Conn, user_id: int, values: dict) -> None:
    if values["is_mailing"]:
        _clear_mailing(conn, user_id)
    insert_row(conn, "user_addresses", {"user_id": user_id, **values})


def change_address(conn: Conn, user_id: int, address_id: int, values: dict) -> bool:
    """False, with nothing changed, if the account has no such address."""
    where = {"id": address_id, "user_id": user_id}
    if update_row(conn, "user_addresses", {}, where) is None:
        return False
    if values["is_mailing"]:
        _clear_mailing(conn, user_id)
    return update_row(conn, "user_addresses", {**values, "updated_at": NOW}, where) is not None


def delete_address(conn: Conn, user_id: int, address_id: int) -> bool:
    return conn.execute(
        "DELETE FROM user_addresses WHERE id = %s AND user_id = %s RETURNING id", (address_id, user_id)
    ).fetchone() is not None
