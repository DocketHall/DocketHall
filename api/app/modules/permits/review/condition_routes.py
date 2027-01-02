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

"""Staff record the conditions of a permit, and when each was met or its document recorded."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from ....db.rows import Row, require_row
from ....refusals import NotFound
from ....saving.ask_first import ask_to_delete
from ....saving.writes import insert_row, update_row
from ....text.words import in_sentence, words_for
from ....values.bounded_types import RequiredText
from ....values.civic_time import city_today
from ....values.dates import parse_optional_date
from ..access import basic_permit
from ..activity import log_activity
from ..loading import get_permit_or_404
from ..queries import lock_permit
from ..staff_answers import PermitDetailOut
from ..values import ConditionKind, HoldStep
from . import queries
from .conditions import check_condition

router = APIRouter()

Description = Annotated[RequiredText, Field(max_length=2000)]
_COLUMNS = "kind, description, hold_step, met_on, document_number"


class ConditionIn(BaseModel):
    kind: ConditionKind = "condition"
    description: Description
    hold_step: HoldStep = "issued"
    met_on: str = Field(default="", max_length=64)
    document_number: str = Field(default="", max_length=200)


class ConditionPatch(BaseModel):
    description: Description | None = None
    hold_step: HoldStep | None = None
    met_on: str | None = Field(default=None, max_length=64)
    document_number: str | None = Field(default=None, max_length=200)


def _values(body: ConditionIn | ConditionPatch) -> dict:
    """What was sent, as it is stored."""
    values = {name: value.strip() for name, value in body.model_dump().items() if value is not None}
    if "met_on" in values:
        values["met_on"] = parse_optional_date(values["met_on"], field="met_on")
    return values


def _in_words(row: Row | dict) -> str:
    """For the logs: what it is, and what came of it."""
    done = "recorded" if row["kind"] == "recording" else "met"
    parts = [
        in_sentence("hold_step", row["hold_step"]),
        f"{done} {row['met_on']}" if row["met_on"] else f"not {done}",
        f"document {row['document_number']}" if row["document_number"] else "",
    ]
    return f"{words_for('condition_kind', row['kind'])}: {row['description']} ({', '.join(part for part in parts if part)})"


@router.post("/{permit_id}/conditions", status_code=201, response_model=PermitDetailOut, response_model_exclude_unset=True)
def add_condition(permit_id: int, body: ConditionIn, user: dict = Depends(require_permission("permits.manage"))):
    values = _values(body)
    with pool.connection() as conn, conn.transaction():
        lock_permit(conn, permit_id)
        basic_permit(conn, permit_id)
        check_condition(values, values, city_today(conn))
        insert_row(conn, "permit_conditions", {"permit_id": permit_id, **values})
        note = _in_words(values)
        log_activity(conn, permit_id, "Condition Added", user["username"], note)
        record_audit(user["username"], "permits.condition_added", "permits", str(permit_id), note, conn=conn)
        return get_permit_or_404(conn, permit_id)


@router.patch("/{permit_id}/conditions/{condition_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def update_condition(
    permit_id: int, condition_id: int, body: ConditionPatch, user: dict = Depends(require_permission("permits.manage")),
):
    values = _values(body)
    with pool.connection() as conn, conn.transaction():
        lock_permit(conn, permit_id)
        before = queries.condition(conn, permit_id, condition_id)
        if not before:
            raise NotFound("Condition not found")
        check_condition(values, before, city_today(conn))
        note = _in_words(require_row(update_row(conn, "permit_conditions", values, {"id": condition_id}, _COLUMNS)))
        log_activity(conn, permit_id, "Condition Updated", user["username"], note)
        record_audit(user["username"], "permits.condition_updated", "permit_conditions", str(condition_id), note, conn=conn)
        return get_permit_or_404(conn, permit_id)


@router.delete("/{permit_id}/conditions/{condition_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def delete_condition(permit_id: int, condition_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting permit conditions")
    with pool.connection() as conn, conn.transaction():
        lock_permit(conn, permit_id)
        row = queries.condition(conn, permit_id, condition_id)
        if not row:
            raise NotFound("Condition not found")
        note = _in_words(row)
        ask_to_delete("this condition", because=[note])
        queries.delete_condition(conn, condition_id)
        log_activity(conn, permit_id, "Condition Removed", user["username"], note)
        record_audit(user["username"], "permits.condition_deleted", "permit_conditions", str(condition_id), f"{note}, removed from permit #{permit_id}", conn=conn)
        return get_permit_or_404(conn, permit_id)
