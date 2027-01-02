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
"""One motion that decides several items, as a council does with its consent agenda.

The result is kept on each item, so that the minutes, the search and the register of decisions find it there. An item
that a member asked to discuss is left out and gets a vote of its own.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from pydantic import Field

from ...audit import record_audit
from ...db import pool
from ...refusals import Conflict, NotFound
from ...text.words import counted
from ...values.bounded_types import RequiredText
from ...values.field_errors import field_error
from . import item_queries, queries
from .finality import require_minutes_unlocked
from .helpers import load_agenda, log_agenda_event, touch_agenda
from .listings import seat_count
from .models import VotePatch
from .own_boards import get_agenda_manager
from .staff_answers import AgendaDetailOut
from .vote_rules import require_sound_vote

router = APIRouter()


class SharedVoteIn(VotePatch):
    item_ids: list[int] = Field(..., min_length=1, max_length=500)
    # Without a result nothing was decided.
    minutes_action: RequiredText = Field(..., max_length=1000)


@router.post("/{agenda_id}/shared-vote", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def record_shared_vote(agenda_id: int, body: SharedVoteIn, user: dict = Depends(get_agenda_manager)):
    """All of the items or none. An item that has a result already is refused, so that no recorded vote is lost."""
    item_ids = sorted(set(body.item_ids))
    sent = body.model_dump(exclude={"item_ids"}, exclude_none=True)
    vote = {name: json.dumps(value) if name == "minutes_roll_call" else value.strip() for name, value in sent.items()}
    with pool.connection() as conn, conn.transaction():
        agenda = item_queries.lock_agenda_state(conn, agenda_id)
        if not agenda:
            raise NotFound("Agenda not found")
        require_minutes_unlocked(agenda, user)
        require_sound_vote(body, {}, lambda: seat_count(conn, agenda["body"]))
        said = f"Decided in one motion with {counted(len(item_ids) - 1, 'other item')}."
        for item_id in item_ids:
            item = item_queries.lock_item_to_change(conn, agenda_id, item_id)
            if not item:
                raise NotFound("Agenda item not found")
            if item["minutes_action"] or item["minutes_vote"] or item["minutes_roll_call"]:
                raise Conflict(f"Item {item['position']} already has a recorded vote. Leave it out, or clear its vote first.")
            notes = "\n".join(part for part in (item["minutes_notes"], said) if part)
            queries.update_item(conn, item_id, {**vote, "minutes_notes": notes})
        # After the items are found, and not in the model, so that the same item named twice is no second one.
        if len(item_ids) < 2:
            raise field_error("Choose two or more items for a shared vote", "item_ids", status_code=422)
        touch_agenda(conn, agenda_id, mark_amended=False)
        note = f"Recorded one vote for {counted(len(item_ids), 'item')}"
        log_agenda_event(conn, agenda_id, "minutes_updated", user["username"], note)
        record_audit(user["username"], "agenda.minutes_updated", "agendas", str(agenda_id), f"{note} on agenda #{agenda_id}", conn=conn)
        return load_agenda(conn, agenda_id)
