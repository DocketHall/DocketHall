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

from fastapi import APIRouter, Depends, Query, Request, Response

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...paging import PAGE_SIZE, Limit, Offset, cut_page
from ...registry import require_public_card_enabled
from ...storage import remove_storage_objects
from . import deleting, editing, listings, starting
from .answers import PublicAgendaListOut
from .helpers import get_agenda_viewer_user, get_staff_user
from .models import AgendaIn, AgendaPatch, SaveTemplateIn
from .services import loaded_agenda

router = APIRouter()


@router.get("")
def list_agendas(response: Response, status: Annotated[str | None, Query(max_length=64)] = None, _: dict = Depends(get_staff_user), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    return cut_page(response, listings.staff_list(status, limit + 1, offset), limit, offset)


@router.post("", status_code=201)
def create_agenda(body: AgendaIn, user: dict = Depends(get_staff_user)):
    agenda = starting.start_agenda(body, user)
    record_audit(user["username"], "agenda.created", "agendas", str(agenda["id"]), f"Created agenda '{agenda['title']}'")
    return agenda


@router.get(
    "/public", dependencies=[Depends(require_public_card_enabled("agendas"))],
    response_model=PublicAgendaListOut,
    response_model_exclude_unset=True,
)
def list_public_finalized_agendas(response: Response, limit: Limit = PAGE_SIZE, offset: Offset = 0):
    """Publicly list finalized meeting agendas and minutes."""
    return {"items": cut_page(response, listings.finalized_list(limit + 1, offset), limit, offset)}


@router.get("/council")
def list_council_finalized_agendas(
    response: Response,
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
    _: dict = Depends(get_agenda_viewer_user),
):
    """List finalized council agendas (agenda-only access for council members)."""
    return cut_page(response, listings.finalized_list(limit + 1, offset), limit, offset)


@router.get("/council-members")
def list_council_roster(body: Annotated[str, Query(max_length=200)] = "", _: dict = Depends(get_staff_user)):
    """The members of the meeting's body as the city lists them, or else council accounts and past roll-call names."""
    seated = listings.body_seats(body)
    if seated:
        return {"members": seated, "seated": True}
    return {"members": listings.council_roster()}


@router.get("/ordinance-history")
def list_ordinance_passage_history(
    response: Response, limit: Limit = 100, offset: Offset = 0, _: dict = Depends(get_staff_user),
):
    """Return passage history for ordinances and resolutions tracked across meeting agendas."""
    return {"items": cut_page(response, listings.ordinance_history(limit + 1, offset), limit, offset)}


@router.get("/{agenda_id}")
def get_agenda(agenda_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        return loaded_agenda(conn, agenda_id)


@router.patch("/{agenda_id}")
def update_agenda(agenda_id: int, body: AgendaPatch, request: Request, user: dict = Depends(get_staff_user)):
    edited = editing.edit_agenda(agenda_id, body, user, request)
    # Publishing and amendments are recorded in the transaction that makes them.
    title = edited.agenda["title"]
    if edited.reopened:
        record_audit(user["username"], "agenda.unfinalized", "agendas", agenda_id, f"Un-finalized agenda '{title}'")
    if edited.minutes_approved:
        record_audit(user["username"], "agenda.minutes_approved", "agendas", agenda_id, f"Approved minutes for '{title}'")
    elif edited.minutes_reverted:
        record_audit(user["username"], "agenda.minutes_reverted", "agendas", agenda_id, f"Reverted approved minutes for '{title}' to '{body.minutes_status}'")
    return edited.agenda


@router.post("/{agenda_id}/clone", status_code=201)
def clone_agenda(agenda_id: int, user: dict = Depends(get_staff_user)):
    copy, title = starting.clone_agenda(agenda_id, user)
    record_audit(user["username"], "agenda.cloned", "agendas", str(copy["id"]), f"Cloned agenda #{agenda_id} as '{title}'")
    return copy


@router.post("/{agenda_id}/save-template", status_code=201)
def save_agenda_as_template(
    agenda_id: int, body: SaveTemplateIn, user: dict = Depends(get_staff_user)
):
    template = starting.save_as_template(agenda_id, body.name.strip())
    record_audit(user["username"], "agenda.template_saved", "agendas", str(agenda_id), f"Saved agenda #{agenda_id} as template '{template['name']}'")
    return template


@router.delete("/{agenda_id}")
def delete_agenda(agenda_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting agendas")
    with pool.connection() as conn, conn.transaction():
        deleted = deleting.delete_agenda(conn, agenda_id, user)
        record_audit(user["username"], "agenda.deleted", "agendas", str(agenda_id), f"Deleted agenda '{deleted.title}'", conn=conn)
    remove_storage_objects(deleted.object_keys)
    return {
        "deleted": True,
        "id": agenda_id,
        "moved_to_backlog": deleted.moved_to_backlog,
        "folder": deleted.folder,
    }
