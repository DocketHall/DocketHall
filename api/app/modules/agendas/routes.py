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

"""Agenda endpoints: the lists, and starting, changing, copying and deleting an agenda.

Each checks the request and the permission, and records the change. The rules are in ``listings``, ``starting``,
``editing``, ``publishing`` and ``deleting``, and the SQL in ``queries``.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from ...registry.file_use import remove_unused_files
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...answers.paging import PAGE_SIZE, Limit, Offset, cut_page
from ...registry import require_public_card_enabled
from . import deleting, editing, listings, starting
from .answers import PublicAgendaListOut
from .helpers import get_agenda_viewer_user, get_staff_user
from .models import AgendaIn, AgendaPatch, SaveTemplateIn
from .own_boards import boards_of, get_agenda_manager, get_agenda_worker, get_board_worker, require_board
from .services import loaded_agenda
from .staff_answers import (
    AgendaAsTemplateOut, AgendaDeletedOut, AgendaOut, AgendaDetailOut, CouncilRosterOut, OrdinanceHistoryOut,
)

router = APIRouter()


@router.get("", response_model=list[AgendaOut], response_model_exclude_unset=True)
def list_agendas(response: Response, status: Annotated[str | None, Query(max_length=64)] = None, user: dict = Depends(get_agenda_worker), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    return cut_page(response, listings.staff_list(status, limit + 1, offset, boards=boards_of(user)), limit, offset)


@router.post("", status_code=201, response_model=AgendaDetailOut, response_model_exclude_unset=True)
def create_agenda(body: AgendaIn, user: dict = Depends(get_board_worker)):
    require_board(user, body.body)
    # audit-exempt: start_agenda calls record_audit()
    return starting.start_agenda(body, user)


@router.get(
    "/public", dependencies=[Depends(require_public_card_enabled("agendas"))],
    response_model=PublicAgendaListOut,
    response_model_exclude_unset=True,
)
def list_public_finalized_agendas(response: Response, limit: Limit = PAGE_SIZE, offset: Offset = 0):
    """Publicly list finalized meeting agendas and minutes."""
    return {"items": cut_page(response, listings.finalized_list(limit + 1, offset), limit, offset)}


@router.get("/council", response_model=list[AgendaOut], response_model_exclude_unset=True)
def list_council_finalized_agendas(
    response: Response,
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
    _: dict = Depends(get_agenda_viewer_user),
):
    """List finalized council agendas (agenda-only access for council members)."""
    return cut_page(response, listings.finalized_list(limit + 1, offset), limit, offset)


@router.get("/council-members", response_model=CouncilRosterOut, response_model_exclude_unset=True)
def list_council_roster(body: Annotated[str, Query(max_length=200)] = "", user: dict = Depends(get_board_worker)):
    """The members of the meeting's body as the city lists them, or else council accounts and past roll-call names."""
    require_board(user, body)
    seated = listings.body_seats(body)
    if seated:
        return {"members": seated, "seated": True}
    return {"members": listings.council_roster()}


@router.get("/ordinance-history", response_model=OrdinanceHistoryOut, response_model_exclude_unset=True)
def list_ordinance_passage_history(
    response: Response, limit: Limit = 100, offset: Offset = 0, _: dict = Depends(get_staff_user),
):
    """Return passage history for ordinances and resolutions tracked across meeting agendas."""
    return {"items": cut_page(response, listings.ordinance_history(limit + 1, offset), limit, offset)}


@router.get("/{agenda_id}", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def get_agenda(agenda_id: int, _: dict = Depends(get_agenda_manager)):
    with pool.connection() as conn:
        return loaded_agenda(conn, agenda_id)


@router.patch("/{agenda_id}", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def update_agenda(agenda_id: int, body: AgendaPatch, user: dict = Depends(get_agenda_manager)):
    if body.body is not None:
        require_board(user, body.body)
    # audit-exempt: edit_agenda calls record_audit()
    return editing.edit_agenda(agenda_id, body, user)


@router.post("/{agenda_id}/clone", status_code=201, response_model=AgendaDetailOut, response_model_exclude_unset=True)
def clone_agenda(agenda_id: int, user: dict = Depends(get_agenda_manager)):
    # audit-exempt: clone_agenda calls record_audit()
    return starting.clone_agenda(agenda_id, user)


@router.post(
    "/{agenda_id}/save-template", status_code=201,
    response_model=AgendaAsTemplateOut, response_model_exclude_unset=True,
)
def save_agenda_as_template(
    agenda_id: int, body: SaveTemplateIn, user: dict = Depends(get_staff_user)
):
    # audit-exempt: save_as_template calls record_audit()
    return starting.save_as_template(agenda_id, body.name, user["username"])


@router.delete("/{agenda_id}", response_model=AgendaDeletedOut, response_model_exclude_unset=True)
def delete_agenda(agenda_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting agendas")
    with pool.connection() as conn, conn.transaction():
        deleted = deleting.delete_agenda(conn, agenda_id, user)
        record_audit(user["username"], "agenda.deleted", "agendas", str(agenda_id), f"Deleted agenda '{deleted.title}'", conn=conn)
    remove_unused_files(deleted.object_keys)
    return {
        "deleted": True,
        "id": agenda_id,
        "moved_to_backlog": deleted.moved_to_backlog,
        "folder": deleted.folder,
    }
