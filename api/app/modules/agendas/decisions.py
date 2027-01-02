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
"""The register of decisions: every motion with a recorded result, across all meetings, with who voted how.

It is read from the minutes and keeps nothing of its own. Meetings that were imported as PDFs have no motions here.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from ...answers.csv_utils import Downloaded, csv_download
from ...answers.paging import PAGE_SIZE, Limit, Offset, Search, cut_page
from ...auth.roles import has_permission
from ...db import pool
from ...db.rows import Conn
from ...values.dates import day_text
from . import decision_queries, member_names
from .helpers import get_agenda_viewer_user
from .staff_answers import DecisionOut
from .vote_rules import roll_call_words

router = APIRouter()

Board = Annotated[str, Query(max_length=500)]
# More than a small city decides in decades.
_MOST_IN_FILE = 10_000


def find_decisions(conn: Conn, user: dict, q: str, body: str, unnamed: bool, unfinished: bool, limit: int, offset: int) -> list[dict]:
    """The latest first. Who does not manage agendas gets only those of published meetings."""
    rows = decision_queries.decisions(
        conn, words=q, body=body, unnamed=unnamed, unfinished=unfinished,
        published_only=not has_permission(user, "agendas.manage"), limit=limit, offset=offset,
    )
    follow_ups = decision_queries.follow_ups(conn, [row["item_id"] for row in rows])
    return [
        {
            **{name: row[name] for name in (
                "agenda_id", "item_id", "motion_id", "agenda_title", "body", "number", "title", "motion",
                "minutes_action", "minutes_motion_by", "minutes_second_by", "minutes_vote",
            )},
            "meeting_date": day_text(row["meeting_date"]), "votes": roll_call_words(row["minutes_roll_call"]),
            "minutes_approved": row["minutes_status"] == "approved",
            "follow_ups": [
                {"title": f["title"], "assigned_to": f["assigned_to"], "target_date": day_text(f["target_date"]), "todo_status": f["todo_status"]}
                for f in follow_ups.get(row["item_id"], [])
            ],
        }
        for row in member_names.with_public_names(conn, rows)
    ]


@router.get("/decisions", response_model=list[DecisionOut])
def list_decisions(
    response: Response, user: dict = Depends(get_agenda_viewer_user),
    q: Search = "", body: Board = "", unnamed: bool = False, unfinished: bool = False, limit: Limit = PAGE_SIZE, offset: Offset = 0,
):
    """``unnamed`` leaves only those that do not say how each member voted, ``unfinished`` those with an open follow-up."""
    with pool.connection() as conn:
        return cut_page(response, find_decisions(conn, user, q, body, unnamed, unfinished, limit + 1, offset), limit, offset)


@router.get("/decisions.csv", response_class=Response)
def download_decisions(user: dict = Depends(get_agenda_viewer_user), q: Search = "", body: Board = "", unnamed: bool = False, unfinished: bool = False):
    with pool.connection() as conn:
        found = find_decisions(conn, user, q, body, unnamed, unfinished, _MOST_IN_FILE + 1, 0)
    lines = [["Date", "Board", "Meeting", "Number", "Item", "Motion", "Result", "Moved by", "Seconded by", "Vote", "Votes of members", "Minutes approved", "Open follow-ups"]]
    lines += [
        [
            d["meeting_date"], d["body"], d["agenda_title"], d["number"], d["title"], d["motion"], d["minutes_action"], d["minutes_motion_by"],
            d["minutes_second_by"], d["minutes_vote"], d["votes"], "Yes" if d["minutes_approved"] else "No",
            "; ".join(f["title"] for f in d["follow_ups"] if f["todo_status"] != "done"),
        ]
        for d in found[:_MOST_IN_FILE]
    ]
    return csv_download("decisions.csv", lines, cut_short=len(found) > _MOST_IN_FILE, log=Downloaded(
        user["username"], "agenda.decisions_exported", "agendas", "", f"Downloaded {len(lines) - 1} decisions",
    ))
