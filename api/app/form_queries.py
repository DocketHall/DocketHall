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

"""City form queries, shared by the forms screen and the assistant."""
from __future__ import annotations

from .writes import NOW, insert_row, update_row
from .rows import Conn, Row


def insert_form(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "city_forms", values, returning)


def update_form(conn: Conn, where: dict, changes: dict, returning: str) -> Row | None:
    return update_row(conn, "city_forms", {**changes, "updated_at": NOW}, where, returning)
