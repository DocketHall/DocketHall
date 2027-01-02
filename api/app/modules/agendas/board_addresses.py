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

"""The address of each board's meetings, such as /agendas/planning-commission, for links from another website."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ...answers import PublicAnswer
from ...db import pool
from ...db.rows import Conn
from ...registry import require_public_card_enabled
from ...values.slugs import is_id, slugify
from . import queries
from .helpers import load_preferences

router = APIRouter()


class BoardAddressOut(PublicAnswer):
    name: str
    slug: str


def board_addresses(conn: Conn) -> list[dict]:
    """The boards of the city, and those of its published meetings: a board that was renamed keeps its old address too."""
    addresses: dict[str, str] = {}
    for name in [*load_preferences(conn)["bodies"], *queries.bodies_with_published_agendas(conn)]:
        slug = slugify(name)
        # A number is the address of one meeting.
        if slug and not is_id(slug):
            addresses.setdefault(slug, name)
    return [{"name": name, "slug": slug} for slug, name in addresses.items()]


@router.get("/boards/public", dependencies=[Depends(require_public_card_enabled("agendas"))], response_model=list[BoardAddressOut])
def list_board_addresses():
    with pool.connection() as conn:
        return board_addresses(conn)
