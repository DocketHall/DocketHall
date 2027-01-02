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
"""Staff choose whose agendas the people with ``agendas.own_boards`` manage."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...db.rows import Conn
from ...refusals import NotFound, Refusal
from ...values.bounded_types import RequiredText
from . import board_editor_queries
from .helpers import get_staff_user, load_preferences
from .own_boards import OWN_BOARDS
from .staff_answers import BoardEditorOut

router = APIRouter()


def _people(conn: Conn) -> list[dict]:
    return [
        {"id": r["id"], "username": r["username"], "name": f"{r['first_name'] or ''} {r['last_name'] or ''}".strip() or r["username"], "boards": r["boards"]}
        for r in board_editor_queries.people(conn, OWN_BOARDS)
    ]


@router.get("/board-editors", response_model=list[BoardEditorOut], response_model_exclude_unset=True)
def list_board_editors(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        return _people(conn)


class BoardsIn(BaseModel):
    boards: list[Annotated[RequiredText, Field(max_length=500)]] = Field(..., max_length=200)


@router.put("/board-editors/{user_id}", response_model=BoardEditorOut, response_model_exclude_unset=True)
def set_boards(user_id: int, body: BoardsIn, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Choosing who manages a board's agendas")
    boards = sorted(set(body.boards))
    with pool.connection() as conn, conn.transaction():
        person = next((p for p in _people(conn) if p["id"] == user_id), None)
        if not person:
            raise NotFound("This person no longer has the permission to manage the agendas of their own boards.")
        # A board that was removed from the preferences stays until somebody takes it away.
        if set(boards) - set(load_preferences(conn)["bodies"]) - set(person["boards"]):
            raise Refusal("Body must be one of the configured agenda bodies")
        board_editor_queries.save_boards(conn, user_id, boards)
        record_audit(
            user["username"], "agenda.board_editor_changed", "agenda_board_editors", user_id,
            f"{person['username']} manages the agendas of: {', '.join(boards) or 'no board'}", conn=conn,
        )
    return {**person, "boards": boards}
