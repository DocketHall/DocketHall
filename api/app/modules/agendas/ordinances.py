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

"""The ordinances the city is working on: what each still needs, and its newspaper notices."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from ...answers import DeletedOut
from ...answers.paging import PAGE_SIZE, Limit, Offset, cut_page
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...db.rows import Conn, Row
from ...refusals import NotFound
from ...saving.ask_first import ask_to_delete
from ...values.bounded_types import RequiredText
from ...values.civic_time import city_today
from ...values.dates import day_text, parse_optional_date, require_order
from ...values.field_errors import field_error
from . import ordinance_notices, ordinance_queries
from .helpers import get_staff_user, load_preferences
from .item_filing import why_not_adopted
from .ordinance_steps import problems, steps
from .staff_answers import OrdinanceNoticeOut, OrdinanceOut
from .values import OrdinanceNoticeKind, OrdinanceOutcome, PublishAs

router = APIRouter()

Day = Annotated[str, Field(max_length=64)]


class _OrdinanceFields(BaseModel):
    code_section: str = Field(default="", max_length=500)
    summary: str = Field(default="", max_length=20000)
    first_reading_on: Day = ""
    hearing_on: Day = ""
    hearing_notice_on: Day = ""
    hearing_proof_on: Day = ""
    adopted_on: Day = ""
    publish_as: PublishAs = "full"
    summary_approved_on: Day = ""
    published_on: Day = ""
    publication_proof_on: Day = ""
    code_updated_on: Day = ""
    effective_on: Day = ""
    outcome: OrdinanceOutcome = ""
    notes: str = Field(default="", max_length=20000)


class OrdinanceIn(_OrdinanceFields):
    number: RequiredText = Field(..., max_length=500)
    title: RequiredText = Field(..., max_length=900)


class OrdinancePatch(_OrdinanceFields):
    """Only what is sent is changed."""

    number: RequiredText = Field(default="-", max_length=500)
    title: RequiredText = Field(default="-", max_length=900)


def _values(body: OrdinanceIn | OrdinancePatch) -> dict:
    sent = body.model_dump(exclude_unset=True)
    return {
        name: parse_optional_date(value, field=name) if name in ordinance_queries.DAYS else value.strip() for name, value in sent.items()
    }


def _require_possible(values: dict) -> None:
    """Refuse dates that cannot both be true."""
    for first, last, message in (
        ("adopted_on", "published_on", "An ordinance is published after it is adopted"),
        ("published_on", "publication_proof_on", "The proof comes after the publication"),
        ("adopted_on", "effective_on", "An ordinance takes effect after it is adopted"),
        ("hearing_notice_on", "hearing_proof_on", "The proof comes after the notice"),
    ):
        require_order(values.get(first), values.get(last), message, last)
    if values.get("outcome") and values.get("adopted_on"):
        raise field_error("An ordinance that was adopted is not withdrawn or voted down. Clear one of the two", "outcome")


def _shown(conn: Conn, rows: list[dict]) -> list[dict]:
    """The ordinances with their meetings, steps and problems."""
    today, settings = city_today(conn), load_preferences(conn)
    about: dict[str, list[Row]] = {}
    for meeting in ordinance_queries.meetings_about(conn, [row["number"] for row in rows]):
        about.setdefault(meeting["number"], []).append(meeting)
    return [_answer(row, about.get(row["number"].lower(), []), settings, today) for row in rows]


def _answer(row: dict, meetings: list[Row], settings: dict, today: date) -> dict:
    notice_days = settings["hearing_notice_days"]
    passed = [
        m["meeting_date"] for m in meetings
        if m["meeting_date"] and not why_not_adopted(m["minutes_action"], m["minutes_roll_call"], m["minutes_vote"])
    ]
    return {
        **row, **{name: day_text(row[name]) for name in ordinance_queries.DAYS},
        "steps": steps(row, notice_days, today, settings["code_update_days"]), "problems": problems(row, passed, notice_days, today),
        "meetings": [
            {
                "agenda_id": m["agenda_id"], "item_id": m["item_id"], "agenda_title": m["agenda_title"], "body": m["body"],
                "meeting_date": day_text(m["meeting_date"]), "minutes_action": m["minutes_action"], "minutes_vote": m["minutes_vote"],
            }
            for m in meetings
        ],
    }


def _one(conn: Conn, ordinance_id: int) -> dict:
    return _shown(conn, [o for o in [ordinance_queries.ordinance(conn, ordinance_id)] if o])[0]


def _taken(number: str) -> Exception:
    return field_error(f"Another ordinance has the number {number}", "number")


@router.get("/ordinances", response_model=list[OrdinanceOut], response_model_exclude_unset=True)
def list_ordinances(
    response: Response, _: dict = Depends(get_staff_user),
    show: Annotated[Literal["under_way", "all"], Query()] = "under_way", limit: Limit = PAGE_SIZE, offset: Offset = 0,
):
    with pool.connection() as conn:
        rows = ordinance_queries.ordinances(conn, under_way=show == "under_way", limit=limit + 1, offset=offset)
        return _shown(conn, cut_page(response, rows, limit, offset))


@router.post("/ordinances", status_code=201, response_model=OrdinanceOut, response_model_exclude_unset=True)
def add_ordinance(body: OrdinanceIn, user: dict = Depends(get_staff_user)):
    values = _values(body)
    _require_possible(values)
    try:
        with pool.connection() as conn, conn.transaction():
            ordinance_id = ordinance_queries.add_ordinance(conn, values)
            record_audit(
                user["username"], "agenda.ordinance_created", "agenda_ordinances", str(ordinance_id),
                f"Added ordinance {values['number']}", conn=conn,
            )
            return _one(conn, ordinance_id)
    except UniqueViolation:
        raise _taken(values["number"]) from None


@router.patch("/ordinances/{ordinance_id}", response_model=OrdinanceOut, response_model_exclude_unset=True)
def update_ordinance(ordinance_id: int, body: OrdinancePatch, user: dict = Depends(get_staff_user)):
    changes = _values(body)
    try:
        with pool.connection() as conn, conn.transaction():
            saved = ordinance_queries.lock_ordinance(conn, ordinance_id)
            if not saved:
                raise NotFound("Ordinance not found")
            _require_possible(saved | changes)
            if changes:
                ordinance_queries.update_ordinance(conn, ordinance_id, changes)
                record_audit(
                    user["username"], "agenda.ordinance_updated", "agenda_ordinances", str(ordinance_id),
                    f"Changed ordinance {saved['number']}: {', '.join(changes)}", conn=conn,
                )
            return _one(conn, ordinance_id)
    except UniqueViolation:
        raise _taken(changes["number"]) from None


@router.delete("/ordinances/{ordinance_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_ordinance(ordinance_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting ordinances")
    with pool.connection() as conn, conn.transaction():
        saved = ordinance_queries.lock_ordinance(conn, ordinance_id)
        if not saved:
            raise NotFound("Ordinance not found")
        ask_to_delete(
            f"the record of ordinance {saved['number']}", because=["Its dates and notes go. Meetings, minutes and the city code stay as they are."],
        )
        ordinance_queries.delete_ordinance(conn, ordinance_id)
        record_audit(
            user["username"], "agenda.ordinance_deleted", "agenda_ordinances", str(ordinance_id),
            f"Deleted ordinance {saved['number']}", conn=conn,
        )
    return {"deleted": True, "id": ordinance_id}


@router.get("/ordinances/{ordinance_id}/notice", response_model=OrdinanceNoticeOut, response_model_exclude_unset=True)
def get_notice(ordinance_id: int, kind: OrdinanceNoticeKind, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        saved = ordinance_queries.ordinance(conn, ordinance_id)
        if not saved:
            raise NotFound("Ordinance not found")
        settings = load_preferences(conn)
    make = ordinance_notices.hearing_notice if kind == "hearing" else ordinance_notices.adoption_notice
    return {"text": make(saved, settings)}
