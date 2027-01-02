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

from collections.abc import Callable
from datetime import datetime, timedelta

from psycopg.types.json import Jsonb

from ...db.rows import Conn, Row, returned_row
from ...text.search_words import each_word
from ...saving.writes import NOW, insert_row, update_row

_PERIOD_COLS = (
    "id, name, sales_open_at, starts_at, ends_at, price_cents, hold_minutes, fields, waiver_text, "
    "address_required, attachment_required, attachment_label, is_active, pay_later_days, pay_later_instructions, "
    "link_name, sales_close_at, residents_only, household_limit, renewals_from_id, renewals_until, renewals_most_seasons"
)
_ORDER_COLS = (
    "id, order_number, period_id, buyer_name, buyer_email, buyer_phone, buyer_address, total_cents, status, "
    "payment_status, payment_method, payment_ref, attachment_key, attachment_name, created_at, hold_expires_at, "
    "details_completed_at, client_key, confirm_token_hash, price_reason"
)
# Orders not paid for that still keep their spots.
_UNPAID = "status IN ('held', 'awaiting_payment')"
# A card payment may be reported this long after the hold ran out, and is accepted while the spot is free.
LATE_PAYMENT_DAYS = 3
# However often a buyer asks for more time, spots nobody has paid for or promised to pay for go back on sale this long
# after they were chosen.
MAX_HOLD = timedelta(hours=2)


# ------------------------------------------------------------------ maps, groups and spots


def map_ids(conn: Conn) -> list[int]:
    return [r["id"] for r in conn.execute("SELECT id FROM spot_maps ORDER BY sort_order, name").fetchall()]


def map_row(conn: Conn, map_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, name, description, permit_type_id, is_active, sort_order, scene_above, scene_below, group_style, waitlist "
        "FROM spot_maps WHERE id = %s",
        (map_id,),
    ).fetchone()


def active_maps(conn: Conn) -> list[Row]:
    return conn.execute("SELECT id, name, description FROM spot_maps WHERE is_active").fetchall()


def count_maps(conn: Conn, ids: list[int]) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) AS n FROM spot_maps WHERE id = ANY(%s)", (ids,)))["n"]


def lock_map(conn: Conn, map_id: int) -> None:
    conn.execute("SELECT 1 FROM spot_maps WHERE id = %s FOR UPDATE", (map_id,))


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


def shows_a_map(conn: Conn, period_id: int) -> bool:
    """Whether residents see any map of the period."""
    return conn.execute(
        "SELECT 1 FROM spot_period_maps pm JOIN spot_maps m ON m.id = pm.map_id WHERE pm.period_id = %s AND m.is_active LIMIT 1", (period_id,)
    ).fetchone() is not None


def period_covers_map(conn: Conn, period_id: int, map_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM spot_period_maps WHERE period_id = %s AND map_id = %s", (period_id, map_id)
    ).fetchone() is not None


def insert_period(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spot_periods", values)["id"]


def update_period(conn: Conn, period_id: int, values: dict, *, shown: Callable[[Row], dict]) -> None:
    update_row(conn, "spot_periods", values, {"id": period_id}, shown=shown)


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


def delete_abandoned_orders(conn: Conn, period_id: int) -> list[str]:
    """Returns the keys of the files sent with them."""
    rows = conn.execute(
        "DELETE FROM spot_orders WHERE period_id = %s AND payment_status = 'unpaid' "
        "AND status IN ('expired', 'cancelled') RETURNING attachment_key",
        (period_id,),
    ).fetchall()
    return [r["attachment_key"] for r in rows if r["attachment_key"]]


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


def renewable_spots(conn: Conn, period: Row) -> list[Row]:
    """The spots of a period that their holders of last season may have again, with those holders, and whether each is reserved.

    Seasons count back from the last one for as long as the same email address had the same spot.
    """
    return conn.execute(
        "WITH RECURSIVE past AS ("
        "  SELECT o.period_id, b.spot_id, o.buyer_name, o.buyer_email, o.buyer_phone, 1 AS seasons "
        "  FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id "
        "  WHERE o.period_id = %(last)s AND b.status = 'confirmed' "
        "  UNION ALL "
        "  SELECT o.period_id, past.spot_id, past.buyer_name, past.buyer_email, past.buyer_phone, past.seasons + 1 "
        "  FROM past JOIN spot_periods p ON p.id = past.period_id JOIN spot_orders o ON o.period_id = p.renewals_from_id "
        "  JOIN spot_bookings b ON b.order_id = o.id AND b.spot_id = past.spot_id AND b.status = 'confirmed' "
        "  WHERE past.buyer_email <> '' AND lower(o.buyer_email) = lower(past.buyer_email) AND past.seasons < 50"
        "), held AS ("
        "  SELECT spot_id, buyer_name, buyer_email, buyer_phone, MAX(seasons) AS seasons FROM past GROUP BY 1, 2, 3, 4"
        ") "
        "SELECT h.spot_id, s.label, m.name AS map_name, h.buyer_name, h.buyer_email, h.buyer_phone, h.seasons, "
        "       EXISTS (SELECT 1 FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id WHERE b.spot_id = h.spot_id "
        "               AND o.period_id = %(period)s AND (b.status = 'confirmed' OR (b.status = 'held' AND o.hold_expires_at >= now()))) AS reserved "
        "FROM held h JOIN spots s ON s.id = h.spot_id JOIN spot_maps m ON m.id = s.map_id "
        "JOIN spot_period_maps pm ON pm.map_id = m.id AND pm.period_id = %(period)s "
        "WHERE NOT s.is_blocked AND (%(most)s = 0 OR h.seasons < %(most)s) ORDER BY m.sort_order, m.name, s.id",
        {"last": period["renewals_from_id"], "period": period["id"], "most": period["renewals_most_seasons"]},
    ).fetchall()


def count_unpaid_orders(conn: Conn, email: str, phone: str) -> int:
    """Those of one mailbox: pat+1@example.com and pat@example.com are the same. Without an email, those of one phone number."""
    if not email:
        return returned_row(conn.execute(
            "SELECT COUNT(*) AS n FROM spot_orders WHERE " + _UNPAID + " "
            "AND regexp_replace(buyer_phone, '[^0-9]', '', 'g') = regexp_replace(%s, '[^0-9]', '', 'g')",
            (phone,),
        ))["n"]
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM spot_orders WHERE " + _UNPAID + " "
        "AND regexp_replace(LOWER(buyer_email), '[+][^@]*@', '@') = regexp_replace(LOWER(%s), '[+][^@]*@', '@')",
        (email,),
    ))["n"]


def lock_client(conn: Conn, client_key: str) -> None:
    """Make other orders from the same place wait, so that they are counted one at a time. Take it before any row lock."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"spot_orders:{client_key}",))


def count_client_spots(conn: Conn, client_key: str, *, promised_only: bool = False) -> int:
    """Unpaid spots that count toward a client's limit: all of them, or those kept for a later payment."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM spot_orders o JOIN spot_bookings b ON b.order_id = o.id AND b.status = 'held' "
        "WHERE o.client_key = %s AND (o.status = 'awaiting_payment' OR (o.status = 'held' AND NOT %s))",
        (client_key, promised_only),
    ))["n"]


def lock_household(conn: Conn, period_id: int, household_key: str) -> None:
    """Make other orders of the same household wait, as ``lock_client`` does."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"spot_household:{period_id}:{household_key}",))


def count_household_spots(conn: Conn, period_id: int, household_key: str) -> int:
    """Spots that a household has now, paid for or not. Not those that staff sold at the counter."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM spot_orders o JOIN spot_bookings b ON b.order_id = o.id AND b.status IN ('held', 'confirmed') "
        "WHERE o.period_id = %s AND o.household_key = %s",
        (period_id, household_key),
    ))["n"]


def lock_household_of(conn: Conn, order_id: int) -> None:
    """``lock_household`` for an order that counts toward one. Take it before the order's row lock."""
    row = conn.execute("SELECT period_id, household_key FROM spot_orders WHERE id = %s", (order_id,)).fetchone()
    if row and row["household_key"]:
        lock_household(conn, row["period_id"], row["household_key"])


def is_over_household_limit(conn: Conn, order_id: int) -> bool:
    """Whether an expired order, whose spots no longer count, would take its household past the limit."""
    row = conn.execute(
        "SELECT o.period_id, o.household_key, p.household_limit, "
        "       (SELECT COUNT(*) FROM spot_bookings b WHERE b.order_id = o.id AND b.status = 'expired') AS spots "
        "FROM spot_orders o JOIN spot_periods p ON p.id = o.period_id WHERE o.id = %s",
        (order_id,),
    ).fetchone()
    if not row or not row["household_key"] or not row["household_limit"]:
        return False
    return count_household_spots(conn, row["period_id"], row["household_key"]) + row["spots"] > row["household_limit"]


def insert_order(conn: Conn, values: dict) -> int:
    return insert_row(conn, "spot_orders", values)["id"]


def insert_booking(conn: Conn, values: dict) -> None:
    insert_row(conn, "spot_bookings", values)


def order_by_number(conn: Conn, number: str, *, lock: bool = False) -> Row | None:
    return conn.execute(
        f"SELECT {_ORDER_COLS} FROM spot_orders WHERE order_number = %s" + (" FOR UPDATE" if lock else ""), (number,)
    ).fetchone()


def order_by_token(conn: Conn, token_hash: str) -> Row | None:
    """The held order an emailed link was sent for, while the link still works."""
    return conn.execute(
        f"SELECT {_ORDER_COLS} FROM spot_orders "
        "WHERE confirm_token_hash = %s AND confirm_token_hash <> '' AND status = 'held' AND hold_expires_at >= now()",
        (token_hash,),
    ).fetchone()


def order_row(conn: Conn, order_id: int, *, lock: bool = False) -> Row | None:
    return conn.execute(
        f"SELECT {_ORDER_COLS} FROM spot_orders WHERE id = %s" + (" FOR UPDATE" if lock else ""), (order_id,)
    ).fetchone()


def search_orders(conn: Conn, period_id: int, term: str, limit: int, offset: int) -> list[Row]:
    """Paid and held orders of a period, newest first. ``term`` is lower case, and may be a whole spot label or tag number; '' finds all."""
    return conn.execute(
        f"SELECT {_ORDER_COLS} FROM spot_orders o WHERE period_id = %s "
        "AND (status IN ('held', 'awaiting_payment', 'confirmed') OR payment_status <> 'unpaid') "
        "AND (concat_ws(' ', buyer_name, buyer_email, order_number) ILIKE ALL(%s) "
        "     OR EXISTS (SELECT 1 FROM spot_bookings b JOIN spots s ON s.id = b.spot_id "
        "                WHERE b.order_id = o.id AND (lower(s.label) = %s OR lower(b.tag_number) = %s))) "
        "ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (period_id, each_word(term), term, term, limit, offset),
    ).fetchall()


def orders_of_buyer(conn: Conn, email: str, limit: int, offset: int = 0) -> list[Row]:
    """Orders made with this address that are paid for, awaiting payment, or waiting for the emailed link to be opened."""
    return conn.execute(
        "SELECT o.id, o.order_number, o.status, o.total_cents, o.hold_expires_at, p.name, p.link_name, p.starts_at, p.ends_at, "
        "       p.is_active AND p.ends_at > now() AS has_page, "
        "       string_agg(m.name || ' #' || s.label, ', ' ORDER BY m.sort_order, m.name, s.id) AS spots "
        "FROM spot_orders o JOIN spot_periods p ON p.id = o.period_id "
        "JOIN spot_bookings b ON b.order_id = o.id AND b.status <> 'cancelled' "
        "JOIN spots s ON s.id = b.spot_id JOIN spot_maps m ON m.id = s.map_id "
        "WHERE lower(o.buyer_email) = lower(%s) AND (o.status = 'confirmed' OR (o.hold_expires_at >= now() "
        "AND (o.status = 'awaiting_payment' OR (o.status = 'held' AND o.confirm_token_hash <> '')))) "
        "GROUP BY o.id, p.id ORDER BY p.starts_at DESC, o.id DESC LIMIT %s OFFSET %s",
        (email, limit, offset),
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


def extend_hold(conn: Conn, order_id: int, minutes: int) -> None:
    """Leave at least this long from now, but never past MAX_HOLD from the start. A hold is never made shorter."""
    conn.execute(
        "UPDATE spot_orders SET hold_expires_at = GREATEST(hold_expires_at, "
        "LEAST(now() + make_interval(mins => %s), created_at + %s)) WHERE id = %s",
        (minutes, MAX_HOLD, order_id),
    )


def wait_for_link(conn: Conn, order_id: int, token_hash: str, minutes: int) -> None:
    """Remember the emailed link and leave time to open it."""
    conn.execute("UPDATE spot_orders SET confirm_token_hash = %s WHERE id = %s", (token_hash, order_id))
    extend_hold(conn, order_id, minutes)


def await_payment(conn: Conn, order_id: int, due: datetime, *, client_key: str) -> None:
    update_row(conn, "spot_orders", {
        "status": "awaiting_payment", "hold_expires_at": due, "client_key": client_key, "confirm_token_hash": "",
    }, {"id": order_id})


def lock_orders_awaiting_payment(conn: Conn, period_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, order_number, buyer_email FROM spot_orders WHERE period_id = %s AND status = 'awaiting_payment' ORDER BY id FOR UPDATE",
        (period_id,),
    ).fetchall()


def cancel_orders(conn: Conn, order_ids: list[int]) -> None:
    """Cancel orders and every booking in them."""
    conn.execute(
        "UPDATE spot_orders SET status = 'cancelled', client_key = '', confirm_token_hash = '' WHERE id = ANY(%s)", (order_ids,)
    )
    conn.execute("UPDATE spot_bookings SET status = 'cancelled' WHERE order_id = ANY(%s)", (order_ids,))


def forget_attachments(conn: Conn, *, order_ids: list[int] | None = None, limit: int | None = None) -> list[str]:
    """Clear the files of orders that will never be paid, among these or among all, and return their keys to delete.

    An order that somebody is paying for is locked, so it is passed over.
    """
    rows = conn.execute(
        "WITH gone AS ("
        "  SELECT id, attachment_key FROM spot_orders WHERE attachment_key <> '' AND payment_status = 'unpaid' "
        "  AND (status = 'cancelled' OR (status = 'expired' AND hold_expires_at < now() - make_interval(days => %s))) "
        "  AND (%s::bigint[] IS NULL OR id = ANY(%s::bigint[])) ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED"
        ") "
        "UPDATE spot_orders o SET attachment_key = '', attachment_name = '' FROM gone WHERE o.id = gone.id "
        "RETURNING gone.attachment_key",
        (LATE_PAYMENT_DAYS, order_ids, order_ids, limit),
    ).fetchall()
    return [r["attachment_key"] for r in rows]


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
