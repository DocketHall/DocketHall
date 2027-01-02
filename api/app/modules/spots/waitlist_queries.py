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
"""The SQL of the waiting lists. The rules are in ``waitlist``."""
from __future__ import annotations

from datetime import date, datetime

from ...db.rows import Conn, Row, returned_row
from ...saving.writes import insert_row, update_row

_LISTED = (
    "SELECT w.id, w.map_id, w.name, w.email, w.phone, w.note, w.staff_note, w.joined_on, w.offered_until, "
    "       w.offered_until IS NOT NULL AND w.offered_until > now() AND w.offered_spot_id IS NOT NULL AND w.offered_period_id IS NOT NULL AS offer_open, "
    "       COALESCE(s.label, '') AS spot, COALESCE(p.name, '') AS period, m.name AS map_name, "
    "       (SELECT COUNT(*) FROM spot_waitlist b WHERE b.map_id = w.map_id AND (b.joined_on, b.id) <= (w.joined_on, w.id)) AS place "
    "FROM spot_waitlist w JOIN spot_maps m ON m.id = w.map_id "
    "LEFT JOIN spots s ON s.id = w.offered_spot_id LEFT JOIN spot_periods p ON p.id = w.offered_period_id "
)


def count_waiting(conn: Conn, map_id: int) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) AS n FROM spot_waitlist WHERE map_id = %s", (map_id,)))["n"]


def everyone_waiting(conn: Conn, map_id: int) -> list[Row]:
    return conn.execute(_LISTED + "WHERE w.map_id = %s ORDER BY w.joined_on, w.id", (map_id,)).fetchall()


def entry(conn: Conn, entry_id: int) -> Row | None:
    return conn.execute(_LISTED + "WHERE w.id = %s", (entry_id,)).fetchone()


def entry_of(conn: Conn, map_id: int, email: str) -> Row | None:
    """The place of whoever owns this address. Nobody's when there is no address."""
    return conn.execute(_LISTED + "WHERE w.map_id = %s AND w.email <> '' AND lower(w.email) = lower(%s)", (map_id, email)).fetchone()


def lock_entry(conn: Conn, entry_id: int) -> bool:
    return conn.execute("SELECT 1 FROM spot_waitlist WHERE id = %s FOR UPDATE", (entry_id,)).fetchone() is not None


def insert_entry(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spot_waitlist", values)["id"]


def update_entry(conn: Conn, entry_id: int, changes: dict) -> None:
    update_row(conn, "spot_waitlist", changes, {"id": entry_id})


def offer(conn: Conn, entry_id: int, period_id: int | None, spot_id: int | None, until: datetime | None) -> None:
    """Keep a spot for somebody, or with None no longer."""
    conn.execute(
        "UPDATE spot_waitlist SET offered_period_id = %s, offered_spot_id = %s, offered_until = %s WHERE id = %s", (period_id, spot_id, until, entry_id)
    )


def delete_entry(conn: Conn, entry_id: int) -> None:
    conn.execute("DELETE FROM spot_waitlist WHERE id = %s", (entry_id,))


def delete_placed(conn: Conn, order_id: int) -> list[tuple[int, str, date]]:
    """Take the buyer of an order off the lists of the maps where they now have a spot."""
    rows = conn.execute(
        "DELETE FROM spot_waitlist w USING spot_orders o WHERE o.id = %s AND w.email <> '' AND lower(w.email) = lower(o.buyer_email) "
        "AND EXISTS (SELECT 1 FROM spot_bookings b JOIN spots s ON s.id = b.spot_id WHERE b.order_id = o.id AND s.map_id = w.map_id) "
        "RETURNING w.id, w.name, w.joined_on",
        (order_id,),
    ).fetchall()
    return [(r["id"], r["name"], r["joined_on"]) for r in rows]


def spots_for_the_list(conn: Conn, period_id: int) -> list[int]:
    """The spots on the maps of a period where somebody waits. Nobody can buy these online without an offer."""
    rows = conn.execute(
        "SELECT s.id FROM spots s JOIN spot_maps m ON m.id = s.map_id JOIN spot_period_maps pm ON pm.map_id = m.id "
        "WHERE pm.period_id = %s "  # harmless: nobody can reserve the spots of any other map in this period
        "AND m.waitlist <> '' AND EXISTS (SELECT 1 FROM spot_waitlist w WHERE w.map_id = m.id)",
        (period_id,),
    ).fetchall()
    return [r["id"] for r in rows]


def open_offers(conn: Conn, period_id: int) -> dict[int, str]:
    """Each spot of a period that is offered to somebody now, with their address."""
    rows = conn.execute(
        "SELECT offered_spot_id, email FROM spot_waitlist "
        "WHERE offered_period_id = %s AND offered_spot_id IS NOT NULL AND offered_until > now()",
        (period_id,),
    ).fetchall()
    return {r["offered_spot_id"]: r["email"].strip().lower() for r in rows}


def lock_spot(conn: Conn, spot_id: int) -> None:
    """Make another offer of the same spot wait."""
    conn.execute("SELECT 1 FROM spots WHERE id = %s FOR UPDATE", (spot_id,))  # harmless: only takes a lock, and would take more of them
