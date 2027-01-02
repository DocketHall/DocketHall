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

"""The diagrams: maps, their groups of spots, and what may be changed or deleted."""
from __future__ import annotations

from psycopg.errors import UniqueViolation

from ... import registry
from ...refusals import Conflict, NotAllowed, NotFound, Refusal
from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...db import pool
from ...values.field_errors import field_error
from ...people import residency
from ...registry.offers import PermitSales
from ...db.rows import Conn
from . import queries, waitlist_queries
from .models import GroupIn, GroupPatch, MapIn, MapPatch, SpotPatch
from .orders import expire_holds
from ...text.words import counted

MAX_SPOTS_IN_GROUP = 2000


def load_map(conn: Conn, map_id: int) -> dict:
    m = queries.map_row(conn, map_id)
    if not m:
        raise NotFound("Map not found")
    spots: dict[int, list[dict]] = {}
    for s in queries.spots_on_map(conn, map_id):
        spots.setdefault(s["group_id"], []).append(
            {"id": s["id"], "label": s["label"], "row": s["row_num"], "col": s["col_num"], "is_blocked": s["is_blocked"]}
        )
    groups = [
        {
            "id": g["id"], "label": g["label"], "pos_row": g["pos_row"], "pos_col": g["pos_col"],
            "price_cents": g["price_cents"], "spots": spots.get(g["id"], []),
        }
        for g in queries.groups_on_map(conn, map_id)
    ]
    return {
        "id": m["id"], "name": m["name"], "description": m["description"], "permit_type_id": m["permit_type_id"],
        "is_active": m["is_active"], "sort_order": m["sort_order"], "groups": groups,
        "scene_above": m["scene_above"], "scene_below": m["scene_below"], "group_style": m["group_style"], "waitlist": m["waitlist"],
    }


def list_maps() -> list[dict]:
    with pool.connection() as conn:
        return [load_map(conn, map_id) for map_id in queries.map_ids(conn)]


def _check_permit_type(conn: Conn, permit_type_id: int | None) -> None:
    if permit_type_id is None:
        return
    permits = registry.find_offer(PermitSales, even_if_off=True)
    if not permits or not permits.type_exists(conn, permit_type_id):
        raise Refusal("Permit type not found")


def _require_right_to_choose(may_choose: bool) -> None:
    """Every sale on the map issues this permit without a review, so choosing it is a decision about permits."""
    if not may_choose:
        raise NotAllowed("Only staff who manage permits can choose or change the permit that comes with a spot")


def _check_waitlist(conn: Conn, waitlist: str | None) -> None:
    if waitlist == "residents" and not residency.load_settings(conn)["enabled"]:
        raise field_error("Turn on address verification first, under Resident Addresses. Otherwise nobody could join.", "waitlist")


def create_map(body: MapIn, actor: str, *, may_choose_permit: bool) -> dict:
    try:
        with pool.connection() as conn, conn.transaction():
            if body.permit_type_id is not None:
                _require_right_to_choose(may_choose_permit)
            _check_permit_type(conn, body.permit_type_id)
            _check_waitlist(conn, body.waitlist)
            map_id = queries.insert_map(conn, {**body.model_dump(), "name": body.name})
            result = load_map(conn, map_id)
            record_audit(actor, "spot_map.created", "spot_maps", map_id, body.name, conn=conn)
            return result
    except UniqueViolation:
        raise field_error("A map with that name already exists", "name", status_code=409) from None


def update_map(map_id: int, body: MapPatch, actor: str, *, may_choose_permit: bool) -> dict:
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k == "permit_type_id"}
    try:
        with pool.connection() as conn, conn.transaction():
            queries.lock_map(conn, map_id)
            before = load_map(conn, map_id)
            if changes.get("permit_type_id", before["permit_type_id"]) != before["permit_type_id"]:
                _require_right_to_choose(may_choose_permit)
            _check_permit_type(conn, changes.get("permit_type_id"))
            _check_waitlist(conn, changes.get("waitlist"))
            queries.update_map(conn, map_id, changes)
            result = load_map(conn, map_id)
            record_audit(actor, "spot_map.updated", "spot_maps", map_id, result["name"], conn=conn)
            return result
    except UniqueViolation:
        raise field_error("A map with that name already exists", "name", status_code=409) from None


def delete_map(map_id: int, actor: str) -> str:
    """Delete a map nobody has reserved a spot on. Returns its name."""
    with pool.connection() as conn, conn.transaction():
        name = load_map(conn, map_id)["name"]
        expire_holds(conn)
        # Abandoned checkouts are not reservations, so they do not stop a deletion.
        queries.delete_abandoned_bookings(conn, map_id=map_id)
        if queries.has_bookings(conn, map_id=map_id):
            raise Conflict("This map has reservations. Block or hide it instead.")
        if waitlist_queries.count_waiting(conn, map_id):
            raise Conflict("People are waiting for a spot on this map. Take them off the waiting list first.")
        ask_to_delete(f'the map "{name}" and all its spots')
        queries.delete_map(conn, map_id)
        record_audit(actor, "spot_map.deleted", "spot_maps", map_id, name, conn=conn)
    return name


def _free_place(groups: list, row: int, col: int) -> tuple[int, int]:
    """The place asked for, or else the next one on the diagram with no group in it, so none is drawn over another."""
    taken = {(g["pos_row"], g["pos_col"]) for g in groups}
    # The diagram has 12 columns. There are far fewer groups than places.
    while (row, col) in taken:
        row, col = (row, col + 1) if col < 12 else (row + 1, 1)
    return row, col


def add_group(map_id: int, body: GroupIn, actor: str) -> dict:
    """Add a block of rows x cols spots, numbered left to right, then top to bottom."""
    if body.rows * body.cols > MAX_SPOTS_IN_GROUP:
        raise field_error(f"A group can hold at most {MAX_SPOTS_IN_GROUP} spots", "rows", "cols")
    places = [
        (f"{body.prefix}{body.first_number + r * body.cols + c}", r + 1, c + 1)
        for r in range(body.rows)
        for c in range(body.cols)
    ]
    try:
        with pool.connection() as conn, conn.transaction():
            queries.lock_map(conn, map_id)
            row, col = _free_place(load_map(conn, map_id)["groups"], body.pos_row, body.pos_col)
            group_id = queries.insert_group(conn, {
                "map_id": map_id, "label": body.label.strip(), "pos_row": row, "pos_col": col,
                "price_cents": body.price_cents,
            })
            queries.insert_spots(conn, map_id, group_id, places)
            result = load_map(conn, map_id)
            record_audit(actor, "spot_group.created", "spot_maps", map_id, body.label, conn=conn)
            return result
    except UniqueViolation:
        raise field_error("Those spot numbers are already used on this map", "first_number", "prefix", status_code=409) from None


def _map_of_group(conn: Conn, group_id: int) -> int:
    map_id = queries.map_of_group(conn, group_id)
    if map_id is None:
        raise NotFound("Group not found")
    return map_id


def update_group(group_id: int, body: GroupPatch, actor: str) -> dict:
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k == "price_cents"}
    with pool.connection() as conn, conn.transaction():
        map_id = _map_of_group(conn, group_id)
        queries.update_group(conn, group_id, changes)
        result = load_map(conn, map_id)
        record_audit(actor, "spot_group.updated", "spot_groups", group_id, "", conn=conn)
        return result


def delete_group(group_id: int, actor: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        map_id = _map_of_group(conn, group_id)
        expire_holds(conn)
        queries.delete_abandoned_bookings(conn, group_id=group_id)
        if queries.has_bookings(conn, group_id=group_id):
            raise Conflict("This group has reservations. Block or hide it instead.")
        group = next(g for g in load_map(conn, map_id)["groups"] if g["id"] == group_id)
        named = f'the group "{group["label"]}"' if group["label"] else "this group"
        ask_to_delete(f"{named} and its {counted(len(group['spots']), 'spot')}")
        queries.delete_group(conn, group_id)
        result = load_map(conn, map_id)
        record_audit(actor, "spot_group.deleted", "spot_groups", group_id, group["label"], conn=conn)
        return result


def update_spot(spot_id: int, body: SpotPatch, actor: str) -> dict:
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    if "label" in changes:
        changes["label"] = changes["label"].strip()
    try:
        with pool.connection() as conn, conn.transaction():
            map_id = queries.map_of_spot(conn, spot_id)
            if map_id is None:
                raise NotFound("Spot not found")
            queries.update_spot(conn, spot_id, changes)
            result = load_map(conn, map_id)
            record_audit(actor, "spot.updated", "spots", spot_id, "", conn=conn)
            return result
    except UniqueViolation:
        raise Conflict("That spot number is already used on this map") from None
