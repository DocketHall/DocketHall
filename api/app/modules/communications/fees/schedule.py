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
"""The fee schedule.

A fee that a module charges is read from that module, in the words its own screens use, so that the schedule cannot say
one amount while the city charges another. Staff list only the fees that nothing here charges.
"""
from dataclasses import asdict
from functools import partial
from itertools import groupby

from . import queries
from .models import FeeIn, FeePatch
from ....audit import record_audit
from ....db import pool
from ....db.rows import Conn, Row
from ....refusals import NotFound
from ....registry import get_enabled_modules, is_public_card_enabled
from ....registry.module_answers import answer_of
from ....saving.ask_first import ask_to_delete

_NO_CATEGORY = "Other fees"


def _charged(conn: Conn) -> list[dict]:
    """The fees of each module whose section of the site is showing."""
    groups: list[dict] = []
    for module in get_enabled_modules():
        if module.public.fees and is_public_card_enabled(module.id):
            groups += [asdict(group) for group in answer_of(conn, module.id, "fees", partial(module.public.fees, conn), [])]
    return groups


def public_schedule() -> dict:
    with pool.connection() as conn:
        listed = [
            {"title": category, "lines": [{"name": r["name"], "fee": r["fee"], "note": r["note"], "path": ""} for r in rows]}
            for category, rows in groupby(queries.public_fees(conn), key=lambda r: r["category"])
        ]
        return {"groups": [group for group in _charged(conn) + listed if group["lines"]]}


def _shown(r: Row) -> dict:
    return {**dict(r), "created_at": r["created_at"].isoformat(), "updated_at": r["updated_at"].isoformat()}


def all_fees() -> list[dict]:
    with pool.connection() as conn:
        return [_shown(r) for r in queries.all_fees(conn)]


def _typed(body: FeeIn | FeePatch) -> dict:
    """What was sent, without spaces around it."""
    sent = {field: value.strip() if isinstance(value, str) else value for field, value in body if value is not None}
    return sent | {"category": sent["category"] or _NO_CATEGORY} if "category" in sent else sent


def add_fee(body: FeeIn, actor: str) -> dict:
    with pool.connection() as conn:
        row = queries.insert_fee(conn, _typed(body))
        record_audit(actor, "fees.create", "city_fees", row["id"], f"Added the fee '{row['name']}': {row['fee']}", conn=conn)
        return _shown(row)


def change_fee(fee_id: int, body: FeePatch, actor: str) -> dict:
    with pool.connection() as conn:
        row = queries.update_fee(conn, fee_id, _typed(body))
        if not row:
            raise NotFound("Fee not found")
        record_audit(actor, "fees.update", "city_fees", fee_id, f"Changed the fee '{row['name']}': {row['fee']}", conn=conn)
        return _shown(row)


def remove_fee(fee_id: int, actor: str) -> None:
    with pool.connection() as conn:
        row = queries.delete_fee(conn, fee_id)
        if not row:
            raise NotFound("Fee not found")
        ask_to_delete(f"the fee “{row['name']}”")
        record_audit(actor, "fees.delete", "city_fees", fee_id, f"Deleted the fee '{row['name']}'", conn=conn)
