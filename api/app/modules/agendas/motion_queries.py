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

"""The SQL behind the further motions on an item. The item itself keeps its first motion."""
from __future__ import annotations

from ...db.rows import Conn, Row
from ...saving.two_editors import NOT_NAMED
from ...saving.writes import insert_row, update_row

_COLUMNS = (
    "id, agenda_item_id, position, motion, minutes_action, minutes_motion_by, minutes_second_by, minutes_vote, "
    "minutes_roll_call, minutes_vote_needed"
)


def motions_of(conn: Conn, item_ids: list[int]) -> dict[int, list[dict]]:
    """The further motions on these items, in order, by the id of the item."""
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM agenda_item_motions WHERE agenda_item_id = ANY(%s) ORDER BY position, id", (item_ids,)
    ).fetchall()
    found: dict[int, list[dict]] = {}
    for row in rows:
        motion = dict(zip(row.keys(), row, strict=True))
        found.setdefault(motion.pop("agenda_item_id"), []).append(motion)
    return found


def lock_motion(conn: Conn, item_id: int, motion_id: int) -> Row | None:
    return conn.execute(
        f"SELECT {_COLUMNS} FROM agenda_item_motions WHERE id = %s AND agenda_item_id = %s FOR UPDATE", (motion_id, item_id)
    ).fetchone()


def add_motion(conn: Conn, item_id: int, values: dict) -> int:
    """At the end. The caller has locked the item, so no two get the same place."""
    last = conn.execute(
        "SELECT COALESCE(MAX(position), 0) AS last FROM agenda_item_motions WHERE agenda_item_id = %s", (item_id,)
    ).fetchone()
    return insert_row(conn, "agenda_item_motions", {
        **values, "agenda_item_id": item_id, "position": (last["last"] if last else 0) + 1,
    })["id"]


def update_motion(conn: Conn, motion_id: int, changes: dict) -> None:
    update_row(conn, "agenda_item_motions", changes, {"id": motion_id}, logged=NOT_NAMED)


def delete_motion(conn: Conn, motion_id: int) -> None:
    conn.execute("DELETE FROM agenda_item_motions WHERE id = %s", (motion_id,))


def delete_motions_of(conn: Conn, item_id: int) -> None:
    conn.execute("DELETE FROM agenda_item_motions WHERE agenda_item_id = %s", (item_id,))
