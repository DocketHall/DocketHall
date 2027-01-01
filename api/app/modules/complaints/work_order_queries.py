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

"""The SQL behind work orders and municipal assets. The rules are in ``work_orders`` and ``asset_inventory``."""
from __future__ import annotations

from psycopg import sql

from ...text.search_words import each_word
from ...values.civic_time import CITY_TODAY_SQL
from ...db.rows import Conn, Row, returned_row
from ...saving.writes import insert_row, update_row

_ORDER_COLS = (
    "id, work_order_number, source_complaint_id, category, asset_id, location, "
    "description, priority, status, assigned_crew, estimated_cost_cents, reporter_name, "
    "reporter_email, completion_notes, completed_at, created_at, updated_at, latitude, longitude, asset_record_id, "
    "photo_object_key, photo_filename"
)
_ASSET_WITH_COUNTS = (
    "SELECT a.id, a.asset_tag, a.name, a.category, a.location, a.status, a.condition, "
    "a.manufacturer, a.model_serial, a.installed_date, a.warranty_expires, "
    "a.maintenance_interval_days, a.last_maintained_at, a.next_maintenance_due, "
    "a.notes, a.created_at, a.updated_at, "
    "COALESCE(SUM(CASE WHEN w.status IN ('open', 'assigned', 'in_progress') THEN 1 ELSE 0 END), 0) AS open_work_orders, "
    "COUNT(w.id) AS total_work_orders "
    "FROM municipal_assets a "
    "LEFT JOIN public_works_orders w ON w.asset_record_id = a.id "
)


# ------------------------------------------------------------------ work orders


def complaint_exists(conn: Conn, complaint_id: int) -> bool:
    return conn.execute("SELECT 1 FROM complaints WHERE id = %s", (complaint_id,)).fetchone() is not None


def orders_from_cases(conn: Conn, complaint_ids: list[int]) -> dict[int, list[dict]]:
    """The work orders made from each of these complaints, oldest first."""
    found: dict[int, list[dict]] = {}
    # harmless: those of other complaints would be under their own number, where nobody looks
    for row in conn.execute(
        "SELECT id, work_order_number, status, source_complaint_id FROM public_works_orders WHERE source_complaint_id = ANY(%s) ORDER BY id",
        (complaint_ids,),
    ).fetchall():
        order = {"id": row["id"], "work_order_number": row["work_order_number"], "status": row["status"]}
        found.setdefault(row["source_complaint_id"], []).append(order)
    return found


def insert_order(conn: Conn, values: dict) -> int:
    return insert_row(conn, "public_works_orders", values)["id"]


def set_order_number(conn: Conn, order_id: int, number: str) -> Row:
    return returned_row(conn.execute(
        f"UPDATE public_works_orders SET work_order_number = %s WHERE id = %s RETURNING {_ORDER_COLS}", (number, order_id)
    ))


def find_orders(conn: Conn, status: str, text: str, limit: int, offset: int) -> list[Row]:
    """Work orders with this status and text, newest first. Either may be empty."""
    return conn.execute(
        f"SELECT {_ORDER_COLS} FROM public_works_orders WHERE (%s = '' OR status = %s) "
        "AND concat_ws(' ', work_order_number, location, description, category) ILIKE ALL(%s) "
        "ORDER BY id DESC LIMIT %s OFFSET %s",
        (status, status, each_word(text), limit, offset),
    ).fetchall()


def order_by_number(conn: Conn, number: str) -> Row | None:
    """What the public may see of the order with this number, which must be given in capitals."""
    return conn.execute(
        "SELECT id, work_order_number, category, location, priority, status, assigned_crew, completion_notes, completed_at, created_at "
        "FROM public_works_orders WHERE UPPER(work_order_number) = %s",
        (number,),
    ).fetchone()


def reported_by(conn: Conn, email: str, limit: int) -> list[Row]:
    """What someone may see of the requests sent with this email address, newest first."""
    return conn.execute(
        "SELECT work_order_number, category, location, status FROM public_works_orders "
        "WHERE LOWER(TRIM(reporter_email)) = LOWER(%s) ORDER BY id DESC LIMIT %s",
        (email, limit),
    ).fetchall()


def lock_order(conn: Conn, order_id: int) -> Row | None:
    return conn.execute(f"SELECT {_ORDER_COLS} FROM public_works_orders WHERE id = %s FOR UPDATE", (order_id,)).fetchone()


def update_order(conn: Conn, order_id: int, changes: dict) -> Row | None:
    return update_row(conn, "public_works_orders", changes, {"id": order_id}, _ORDER_COLS)


def delete_order(conn: Conn, order_id: int) -> Row | None:
    """Delete the order and return its number and where its photo is kept."""
    return conn.execute(
        "DELETE FROM public_works_orders WHERE id = %s RETURNING work_order_number, photo_object_key", (order_id,)
    ).fetchone()


# Whether a request may still be given its photo: it has none, and was just sent.
_TAKES_PHOTO = "photo_object_key = '' AND created_at > now() - interval '1 hour'"


def takes_photo(conn: Conn, order_id: int) -> bool:
    return conn.execute(f"SELECT 1 FROM public_works_orders WHERE id = %s AND {_TAKES_PHOTO}", (order_id,)).fetchone() is not None


def add_photo(conn: Conn, order_id: int, key: str, filename: str) -> bool:
    """Give a request just sent its photo. False when it has one already, or was sent too long ago."""
    return conn.execute(
        "UPDATE public_works_orders SET photo_object_key = %s, photo_filename = %s "
        f"WHERE id = %s AND {_TAKES_PHOTO} RETURNING id",
        (key, filename, order_id),
    ).fetchone() is not None


def order_photo(conn: Conn, order_id: int) -> Row | None:
    return conn.execute(
        "SELECT photo_object_key, photo_filename FROM public_works_orders WHERE id = %s AND photo_object_key <> ''",
        (order_id,),
    ).fetchone()


# ------------------------------------------------------------------ assets


def assets(conn: Conn) -> list[Row]:
    return conn.execute(_ASSET_WITH_COUNTS + "GROUP BY a.id ORDER BY a.id DESC").fetchall()


def asset(conn: Conn, asset_id: int) -> Row:
    return returned_row(conn.execute(_ASSET_WITH_COUNTS + "WHERE a.id = %s GROUP BY a.id", (asset_id,)))


def asset_tag(conn: Conn, asset_id: int) -> str | None:
    row = conn.execute("SELECT asset_tag FROM municipal_assets WHERE id = %s", (asset_id,)).fetchone()
    return row["asset_tag"] if row else None


def asset_by_tag(conn: Conn, tag: str) -> Row | None:
    return conn.execute(
        "SELECT id, asset_tag FROM municipal_assets WHERE LOWER(asset_tag) = LOWER(%s)",
        (tag,),
    ).fetchone()


def insert_asset(conn: Conn, values: dict) -> int:
    return insert_row(conn, "municipal_assets", values)["id"]


def set_asset_tag(conn: Conn, asset_id: int, tag: str) -> None:
    conn.execute("UPDATE municipal_assets SET asset_tag = %s WHERE id = %s", (tag, asset_id))


def lock_maintenance(conn: Conn, asset_id: int) -> Row | None:
    """What the next maintenance date is worked out from, locked until the transaction ends."""
    return conn.execute(
        "SELECT maintenance_interval_days, last_maintained_at, installed_date FROM municipal_assets WHERE id = %s FOR UPDATE",
        (asset_id,),
    ).fetchone()


def update_asset(conn: Conn, asset_id: int, changes: dict) -> None:
    update_row(conn, "municipal_assets", changes, {"id": asset_id})


def mark_maintained(conn: Conn, asset_id: int) -> None:
    """Record maintenance today, and move the next date on if the asset has an interval."""
    today = sql.SQL(CITY_TODAY_SQL)
    conn.execute(
        sql.SQL(
            "UPDATE municipal_assets SET "
            "last_maintained_at = {today}, "
            "next_maintenance_due = CASE WHEN maintenance_interval_days > 0 "
            "  THEN {today} + (maintenance_interval_days * INTERVAL '1 day')::interval "
            "  ELSE next_maintenance_due END, "
            "updated_at = now() "
            "WHERE id = %s"
        ).format(today=today),
        (asset_id,),
    )


def delete_asset(conn: Conn, asset_id: int) -> str | None:
    """Delete the asset and return its tag."""
    row = conn.execute("DELETE FROM municipal_assets WHERE id = %s RETURNING asset_tag", (asset_id,)).fetchone()
    return row["asset_tag"] if row else None


def lock_due_assets(conn: Conn) -> list[Row]:
    """Assets due for maintenance with no open order. Those another request has locked are left for the next run."""
    return conn.execute(
        "SELECT a.id, a.asset_tag, a.name, a.category, a.location, a.next_maintenance_due "
        "FROM municipal_assets a "
        "WHERE a.maintenance_interval_days > 0 "
        "AND a.status != 'retired' "
        "AND a.next_maintenance_due IS NOT NULL "  # harmless: the next condition is not true of a missing date either
        f"AND a.next_maintenance_due <= {CITY_TODAY_SQL} "
        "AND NOT EXISTS ("
        "  SELECT 1 FROM public_works_orders w "
        "  WHERE w.asset_record_id = a.id AND w.status IN ('open', 'assigned', 'in_progress')"
        ") "
        "ORDER BY a.next_maintenance_due ASC, a.id ASC "
        "FOR UPDATE OF a SKIP LOCKED"
    ).fetchall()
