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

"""The SQL behind the spot reservation screens. The rules are in layout, periods, buying and staff_orders."""
from __future__ import annotations

from datetime import datetime

from psycopg.types.json import Jsonb

from ...rows import Conn, Row, returned_row
from ...writes import NOW, insert_row, update_row

_PERIOD_COLS = (
    "id, name, sales_open_at, starts_at, ends_at, price_cents, hold_minutes, fields, waiver_text, "
    "address_required, attachment_required, attachment_label, is_active, pay_later_days, pay_later_instructions, "
    "link_name"
)
_ORDER_COLS = (
    "id, order_number, period_id, buyer_name, buyer_email, buyer_phone, buyer_address, total_cents, status, "
    "payment_status, payment_method, payment_ref, attachment_key, attachment_name, created_at, hold_expires_at, "
    "details_completed_at"
)


# ------------------------------------------------------------------ maps, groups and spots


def map_ids(conn: Conn) -> list[int]:
    return [r["id"] for r in conn.execute("SELECT id FROM spot_maps ORDER BY sort_order, name").fetchall()]


def map_row(conn: Conn, map_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, name, description, permit_type_id, is_active, sort_order, scene_above, scene_below, group_style "
        "FROM spot_maps WHERE id = %s",
        (map_id,),
    ).fetchone()


def active_maps(conn: Conn) -> list[Row]:
    return conn.execute("SELECT id, name, description FROM spot_maps WHERE is_active").fetchall()


def count_maps(conn: Conn, ids: list[int]) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) AS n FROM spot_maps WHERE id = ANY(%s)", (ids,)))["n"]


def insert_map(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spot_maps", values)["id"]


def update_map(conn: Conn, map_id: int, changes: dict) -> None:
    update_row(conn, "spot_maps", changes, {"id": map_id})


def delete_map(conn: Conn, map_id: int) -> None:
    conn.execute("DELETE FROM spot_maps WHERE id = %s", (map_id,))


def groups_on_map(conn: Conn, map_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, label, pos_row, pos_col, price_cents FROM spot_groups "
        "WHERE map_id = %s ORDER BY pos_row, pos_col, id",
        (map_id,),
    ).fetchall()


def map_of_group(conn: Conn, group_id: int) -> int | None:
    row = conn.execute("SELECT map_id FROM spot_groups WHERE id = %s", (group_id,)).fetchone()
    return row["map_id"] if row else None


def insert_group(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spot_groups", values)["id"]


def update_group(conn: Conn, group_id: int, changes: dict) -> None:
    update_row(conn, "spot_groups", changes, {"id": group_id})


def delete_group(conn: Conn, group_id: int) -> None:
    conn.execute("DELETE FROM spot_groups WHERE id = %s", (group_id,))


def spots_on_map(conn: Conn, map_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, group_id, label, row_num, col_num, is_blocked FROM spots "
        "WHERE map_id = %s ORDER BY row_num, col_num, id",
        (map_id,),
    ).fetchall()


def map_of_spot(conn: Conn, spot_id: int) -> int | None:
    row = conn.execute("SELECT map_id FROM spots WHERE id = %s", (spot_id,)).fetchone()
    return row["map_id"] if row else None


def insert_spots(conn: Conn, map_id: int, group_id: int, places: list[tuple[str, int, int]]) -> None:
    """Add spots, each given as (label, row, column)."""
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO spots (map_id, group_id, label, row_num, col_num) VALUES (%s, %s, %s, %s, %s)",
            [(map_id, group_id, *place) for place in places],
        )


def update_spot(conn: Conn, spot_id: int, changes: dict) -> None:
    update_row(conn, "spots", changes, {"id": spot_id})


def delete_abandoned_bookings(conn: Conn, *, map_id: int | None = None, group_id: int | None = None) -> None:
    """Forget checkouts that were never paid for, on one map or in one group."""
    conn.execute(
        "DELETE FROM spot_bookings b USING spots s, spot_orders o "
        "WHERE s.id = b.spot_id AND o.id = b.order_id AND (s.map_id = %s OR s.group_id = %s) "
        "AND o.payment_status = 'unpaid' AND o.status IN ('expired', 'cancelled')",
        (map_id, group_id),
    )


def has_bookings(conn: Conn, *, map_id: int | None = None, group_id: int | None = None) -> bool:
    return conn.execute(
        "SELECT 1 FROM spot_bookings b JOIN spots s ON s.id = b.spot_id "
        "WHERE s.map_id = %s OR s.group_id = %s LIMIT 1",
        (map_id, group_id),
    ).fetchone() is not None


# ------------------------------------------------------------------ permit types (owned by permits)


def permit_type_exists(conn: Conn, permit_type_id: int) -> bool:
    return conn.execute("SELECT 1 FROM permit_types WHERE id = %s", (permit_type_id,)).fetchone() is not None


def permit_type_choices(conn: Conn) -> list[Row]:
    """The active permit types. None if the city has never had permits."""
    if not returned_row(conn.execute("SELECT to_regclass('permit_types') AS found"))["found"]:
        return []
    return conn.execute("SELECT id, name FROM permit_types WHERE is_active ORDER BY name").fetchall()


# ------------------------------------------------------------------ periods


def period_row(conn: Conn, period_id: int) -> Row | None:
    return conn.execute(f"SELECT {_PERIOD_COLS} FROM spot_periods WHERE id = %s", (period_id,)).fetchone()


def all_periods(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {_PERIOD_COLS} FROM spot_periods ORDER BY starts_at DESC, id DESC").fetchall()


def public_periods(conn: Conn, limit: int, offset: int) -> list[Row]:
    """Periods that are on sale or coming up."""
    return conn.execute(
        f"SELECT {_PERIOD_COLS} FROM spot_periods WHERE is_active AND ends_at > now() "
        "ORDER BY starts_at, name, id LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def maps_of_period(conn: Conn, period_id: int) -> list[int]:
    rows = conn.execute(
        "SELECT pm.map_id FROM spot_period_maps pm JOIN spot_maps m ON m.id = pm.map_id "
        "WHERE pm.period_id = %s ORDER BY m.sort_order, m.name",
        (period_id,),
    ).fetchall()
    return [r["map_id"] for r in rows]


def period_covers_map(conn: Conn, period_id: int, map_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM spot_period_maps WHERE period_id = %s AND map_id = %s", (period_id, map_id)
    ).fetchone() is not None


def insert_period(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spot_periods", values)["id"]


def update_period(conn: Conn, period_id: int, values: dict) -> None:
    update_row(conn, "spot_periods", values, {"id": period_id})


def set_period_maps(conn: Conn, period_id: int, ids: list[int]) -> None:
    conn.execute("DELETE FROM spot_period_maps WHERE period_id = %s", (period_id,))
    for map_id in ids:
        conn.execute("INSERT INTO spot_period_maps (period_id, map_id) VALUES (%s, %s)", (period_id, map_id))


def period_has_live_orders(conn: Conn, period_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM spot_orders WHERE period_id = %s "
        "AND status IN ('held', 'awaiting_payment', 'confirmed') LIMIT 1",
        (period_id,),
    ).fetchone() is not None


def period_has_orders(conn: Conn, period_id: int) -> bool:
    return conn.execute("SELECT 1 FROM spot_orders WHERE period_id = %s LIMIT 1", (period_id,)).fetchone() is not None


def delete_abandoned_orders(conn: Conn, period_id: int) -> None:
    conn.execute(
        "DELETE FROM spot_orders WHERE period_id = %s AND payment_status = 'unpaid' "
        "AND status IN ('expired', 'cancelled')",
        (period_id,),
    )


def delete_period(conn: Conn, period_id: int) -> None:
    conn.execute("DELETE FROM spot_periods WHERE id = %s", (period_id,))


# ------------------------------------------------------------------ orders and bookings


def spots_for_sale(conn: Conn, period_id: int, default_price_cents: int, spot_ids: list[int]) -> list[Row]:
    """Those of the spots that the period covers, with their price."""
    return conn.execute(
        "SELECT s.id, s.label, s.is_blocked, COALESCE(g.price_cents, %s) AS price_cents, m.is_active "
        "FROM spots s JOIN spot_groups g ON g.id = s.group_id JOIN spot_maps m ON m.id = s.map_id "
        "JOIN spot_period_maps pm ON pm.map_id = s.map_id AND pm.period_id = %s "
        "WHERE s.id = ANY(%s) ORDER BY s.id",
        (default_price_cents, period_id, spot_ids),
    ).fetchall()


def taken_spots(conn: Conn, map_id: int, starts_at: datetime, ends_at: datetime) -> set[int]:
    rows = conn.execute(
        "SELECT b.spot_id FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id "
        "JOIN spots s ON s.id = b.spot_id "
        "WHERE s.map_id = %s AND tstzrange(b.starts_at, b.ends_at) && tstzrange(%s, %s) "
        "AND (b.status = 'confirmed' OR (b.status = 'held' AND o.hold_expires_at >= now()))",
        (map_id, starts_at, ends_at),
    ).fetchall()
    return {r["spot_id"] for r in rows}


def count_unpaid_orders(conn: Conn, email: str) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM spot_orders WHERE status IN ('held', 'awaiting_payment') AND buyer_email = %s",
        (email,),
    ))["n"]


def insert_order(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spot_orders", values)["id"]


def insert_booking(conn: Conn, values: dict) -> None:
    insert_row(conn, "spot_bookings", values)


def order_by_number(conn: Conn, number: str, *, lock: bool = False) -> Row | None:
    return conn.execute(
        f"SELECT {_ORDER_COLS} FROM spot_orders WHERE order_number = %s" + (" FOR UPDATE" if lock else ""), (number,)
    ).fetchone()


def order_row(conn: Conn, order_id: int, *, lock: bool = False) -> Row | None:
    return conn.execute(
        f"SELECT {_ORDER_COLS} FROM spot_orders WHERE id = %s" + (" FOR UPDATE" if lock else ""), (order_id,)
    ).fetchone()


def search_orders(conn: Conn, period_id: int, term: str, limit: int, offset: int) -> list[Row]:
    """Paid and held orders of a period, newest first. ``term`` is lower case; '' finds all."""
    return conn.execute(
        f"SELECT {_ORDER_COLS} FROM spot_orders o WHERE period_id = %s "
        "AND (status IN ('held', 'awaiting_payment', 'confirmed') OR payment_status <> 'unpaid') "
        "AND (%s = '' OR position(%s in lower(buyer_name || ' ' || buyer_email || ' ' || order_number)) > 0 "
        "     OR EXISTS (SELECT 1 FROM spot_bookings b JOIN spots s ON s.id = b.spot_id "
        "                WHERE b.order_id = o.id AND (lower(s.label) = %s OR lower(b.tag_number) = %s))) "
        "ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (period_id, term, term, term, term, limit, offset),
    ).fetchall()


def bookings_of_order(conn: Conn, order_id: int) -> list[Row]:
    return conn.execute(
        "SELECT b.id, s.id AS spot_id, s.label, m.id AS map_id, m.name, b.price_cents, b.status, b.answers, b.tag_number, "
        "       b.permit_id, b.refunded_cents "
        "FROM spot_bookings b JOIN spots s ON s.id = b.spot_id JOIN spot_maps m ON m.id = s.map_id "
        "WHERE b.order_id = %s ORDER BY m.sort_order, m.name, s.id",
        (order_id,),
    ).fetchall()


def save_details(
    conn: Conn, order_id: int, *, address: str, waiver_text: str, accepted: bool,
    attachment_key: str = "", attachment_name: str = "",
) -> None:
    update_row(conn, "spot_orders", {
        "buyer_address": address, "waiver_text": waiver_text, "waiver_accepted_at": NOW if accepted else None,
        "attachment_key": attachment_key, "attachment_name": attachment_name, "details_completed_at": NOW,
    }, {"id": order_id})


def save_answers(conn: Conn, booking_id: int, answers: dict) -> None:
    conn.execute("UPDATE spot_bookings SET answers = %s WHERE id = %s", (Jsonb(answers), booking_id))


def await_payment(conn: Conn, order_id: int, due: datetime) -> None:
    conn.execute("UPDATE spot_orders SET status = 'awaiting_payment', hold_expires_at = %s WHERE id = %s", (due, order_id))


def cancel_order(conn: Conn, order_id: int) -> None:
    """Cancel an order and every booking in it."""
    conn.execute("UPDATE spot_orders SET status = 'cancelled' WHERE id = %s", (order_id,))
    conn.execute("UPDATE spot_bookings SET status = 'cancelled' WHERE order_id = %s", (order_id,))


def set_order_state(conn: Conn, order_id: int, *, status: str, payment_status: str) -> None:
    conn.execute(
        "UPDATE spot_orders SET status = %s, payment_status = %s WHERE id = %s", (status, payment_status, order_id)
    )


def tag_booking(conn: Conn, booking_id: int, tag_number: str) -> bool:
    return update_row(conn, "spot_bookings", {"tag_number": tag_number}, {"id": booking_id}) is not None


def booking_with_payment(conn: Conn, booking_id: int) -> Row | None:
    """A booking and how its order was paid, both locked."""
    return conn.execute(
        "SELECT b.status, b.price_cents, b.permit_id, o.id AS order_id, o.payment_status, o.payment_method, o.payment_ref "
        "FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id WHERE b.id = %s FOR UPDATE OF b, o",
        (booking_id,),
    ).fetchone()


def cancel_booking(conn: Conn, booking_id: int, refunded_cents: int) -> None:
    conn.execute(
        "UPDATE spot_bookings SET status = 'cancelled', refunded_cents = %s WHERE id = %s", (refunded_cents, booking_id)
    )


def order_totals(conn: Conn, order_id: int) -> Row:
    return returned_row(conn.execute(
        "SELECT COUNT(*) FILTER (WHERE b.status = 'confirmed') AS still_booked, SUM(b.refunded_cents) AS refunded, "
        "MAX(o.total_cents) AS total_cents "
        "FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id WHERE o.id = %s",
        (order_id,),
    ))
