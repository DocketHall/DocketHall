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

"""City page queries, shared by the pages screen and the assistant."""
from __future__ import annotations

from .writes import NOW, insert_row, update_row
from .rows import Conn, Row


def insert_page(conn: Conn, values: dict, returning: str = "id, slug") -> Row:
    return insert_row(conn, "city_pages", values, returning)


def update_page(conn: Conn, page_id: int, changes: dict, username: str, returning: str) -> Row | None:
    changes = {**changes, "updated_by": username, "updated_at": NOW}
    return update_row(conn, "city_pages", changes, {"id": page_id}, returning)
