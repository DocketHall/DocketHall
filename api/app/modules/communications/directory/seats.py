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

"""Who sits on a council or board: its filled seats, or else the elected people the directory lists under its name."""
from __future__ import annotations

from ....registry.offers import BodySeats
from ....db.rows import Conn


def _members(conn: Conn, body: str) -> list[str]:
    seated = conn.execute(
        "SELECT member_name AS name FROM city_board_members "
        "WHERE lower(board_name) = lower(%s) AND NOT is_vacant AND member_name <> '' ORDER BY sort_order, id",
        (body,),
    ).fetchall()
    if not seated:
        seated = conn.execute(
            "SELECT name FROM city_directory_entries WHERE lower(department) = lower(%s) AND is_elected ORDER BY sort_order, id",
            (body,),
        ).fetchall()
    return [r["name"].strip() for r in seated if r["name"].strip()]


BODY_SEATS = BodySeats(members=_members)
