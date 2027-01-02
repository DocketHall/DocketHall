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
"""People who manage the agendas of some boards only, such as the secretary of a committee.

They have the permission ``agendas.own_boards``, and staff choose their boards in Agenda Preferences. Whoever has
``agendas.manage`` manages every board. A route that takes ``get_staff_user`` instead of one of these stays closed to them.
"""
from __future__ import annotations

from fastapi import Depends, Request

from ...auth.roles import has_permission
from ...auth.sessions import current_user
from ...db import pool
from ...refusals import NotAllowed, NotSignedIn
from . import board_editor_queries

OWN_BOARDS = "agendas.own_boards"
_NOT_YOURS = "You can manage only the agendas of your own boards"


def _manages_all(user: dict) -> bool:
    return has_permission(user, "agendas.manage")


def boards_of(user: dict) -> list[str] | None:
    """The boards whose agendas this person manages. None for every board."""
    if _manages_all(user):
        return None
    if not has_permission(user, OWN_BOARDS):
        return []
    with pool.connection() as conn:
        return board_editor_queries.boards_of(conn, user["id"])


def manages_agenda(user: dict, agenda_id: int) -> bool:
    if _manages_all(user):
        return True
    if not has_permission(user, OWN_BOARDS):
        return False
    with pool.connection() as conn:
        return board_editor_queries.edits_agenda(conn, user["id"], agenda_id)


def require_board(user: dict, body: str) -> None:
    """Refuse to start an agenda for another board, or to give one to it."""
    boards = boards_of(user)
    if boards is not None and body.strip() not in boards:
        raise NotAllowed(_NOT_YOURS)


def require_agenda(user: dict, agenda_id: int) -> None:
    """For a second agenda that a request names, such as the one an item moves to."""
    if not manages_agenda(user, agenda_id):
        raise NotAllowed(_NOT_YOURS)


def get_agenda_worker(request: Request) -> dict:
    """Agenda staff, and whoever manages boards of their own. The route itself leaves out what belongs to other boards."""
    user = current_user(request)
    if not user:
        raise NotSignedIn("Not authenticated")
    if not has_permission(user, OWN_BOARDS) and not _manages_all(user):
        raise NotAllowed("Staff access required")
    return user


def get_board_worker(user: dict = Depends(get_agenda_worker)) -> dict:
    """The same, with at least one board. The route checks which."""
    if boards_of(user) == []:
        raise NotAllowed(_NOT_YOURS)
    return user


def get_agenda_manager(agenda_id: int, user: dict = Depends(get_agenda_worker)) -> dict:
    """Somebody who manages the agenda in the address."""
    require_agenda(user, agenda_id)
    return user
