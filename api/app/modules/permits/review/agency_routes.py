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

"""Staff record which other agencies must approve a permit, and what each of them sent."""
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from ....db.rows import Row, require_row
from ....refusals import NotFound
from ....saving.ask_first import ask_to_delete
from ....saving.writes import insert_row, update_row
from ....values.bounded_types import RequiredText
from ....values.civic_time import city_today
from ....values.dates import parse_optional_date
from ....values.field_errors import field_error
from ..access import basic_permit
from ..activity import log_activity
from ..loading import get_permit_or_404
from ..queries import lock_permit
from ..staff_answers import PermitDetailOut
from . import queries
from .agencies import AGENCY_LENGTH, check_days

router = APIRouter()

AgencyName = Annotated[RequiredText, Field(max_length=AGENCY_LENGTH)]


class AgencyApprovalIn(BaseModel):
    agency: AgencyName
    is_required: bool = True
    received_on: str = Field(default="", max_length=64)
    approval_number: str = Field(default="", max_length=200)
    expires_on: str = Field(default="", max_length=64)


class AgencyApprovalPatch(BaseModel):
    agency: AgencyName | None = None
    is_required: bool | None = None
    received_on: str | None = Field(default=None, max_length=64)
    approval_number: str | None = Field(default=None, max_length=200)
    expires_on: str | None = Field(default=None, max_length=64)


def _values(body: AgencyApprovalIn | AgencyApprovalPatch) -> dict:
    """What was sent, as it is stored."""
    values = {name: value for name, value in body.model_dump().items() if value is not None}
    for day in ("received_on", "expires_on"):
        if day in values:
            values[day] = parse_optional_date(values[day], field=day)
    if "approval_number" in values:
        values["approval_number"] = values["approval_number"].strip()
    return values


@contextmanager
def _one_of_each() -> Iterator[None]:
    try:
        yield
    except UniqueViolation as exc:
        raise field_error("This agency is already on the permit", "agency", status_code=409) from exc


@router.post("/{permit_id}/agency-approvals", status_code=201, response_model=PermitDetailOut, response_model_exclude_unset=True)
def add_agency_approval(permit_id: int, body: AgencyApprovalIn, user: dict = Depends(require_permission("permits.manage"))):
    values = _values(body)
    with _one_of_each(), pool.connection() as conn, conn.transaction():
        lock_permit(conn, permit_id)
        basic_permit(conn, permit_id)
        check_days(values, values, city_today(conn))
        insert_row(conn, "permit_agency_approvals", {"permit_id": permit_id, **values})
        log_activity(conn, permit_id, "Agency Approval Added", user["username"], body.agency)
        record_audit(user["username"], "permits.agency_added", "permits", str(permit_id), f"Added the approval of {body.agency}", conn=conn)
        return get_permit_or_404(conn, permit_id)


@router.patch("/{permit_id}/agency-approvals/{approval_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def update_agency_approval(
    permit_id: int, approval_id: int, body: AgencyApprovalPatch, user: dict = Depends(require_permission("permits.manage")),
):
    values = _values(body)
    with _one_of_each(), pool.connection() as conn, conn.transaction():
        lock_permit(conn, permit_id)
        before = queries.agency_approval(conn, permit_id, approval_id)
        if not before:
            raise NotFound("Agency approval not found")
        check_days(values, before, city_today(conn))
        row = update_row(
            conn, "permit_agency_approvals", values, {"id": approval_id},
            "agency, is_required, received_on, approval_number, expires_on",
        )
        note = _in_words(require_row(row))
        log_activity(conn, permit_id, "Agency Approval Updated", user["username"], note)
        record_audit(user["username"], "permits.agency_updated", "permit_agency_approvals", str(approval_id), note, conn=conn)
        return get_permit_or_404(conn, permit_id)


def _in_words(row: Row) -> str:
    parts = [
        row["agency"],
        "required" if row["is_required"] else "not required",
        f"received {row['received_on']}" if row["received_on"] else "not received",
        row["approval_number"] and f"number {row['approval_number']}",
        f"expires {row['expires_on']}" if row["expires_on"] else "",
    ]
    return ", ".join(part for part in parts if part)


@router.delete("/{permit_id}/agency-approvals/{approval_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def delete_agency_approval(permit_id: int, approval_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting agency approvals")
    with pool.connection() as conn, conn.transaction():
        lock_permit(conn, permit_id)
        row = queries.agency_approval(conn, permit_id, approval_id)
        if not row:
            raise NotFound("Agency approval not found")
        ask_to_delete(f"the approval of {row['agency']}", because=["The permit no longer waits for it."] if row["is_required"] else ())
        queries.delete_agency_approval(conn, approval_id)
        note = f"Removed the approval of {_in_words(row)}"
        log_activity(conn, permit_id, "Agency Approval Removed", user["username"], note)
        record_audit(user["username"], "permits.agency_deleted", "permit_agency_approvals", str(approval_id), f"{note} from permit #{permit_id}", conn=conn)
        return get_permit_or_404(conn, permit_id)
