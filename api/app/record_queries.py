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

"""Repository record queries, shared by the records screen and the assistant."""
from __future__ import annotations

from .writes import insert_row, update_row
from .rows import Conn


def insert_record(conn: Conn, values: dict) -> int:
    return insert_row(conn, "repository_documents", values)["id"]


def number_record(conn: Conn, doc_id: int, year: int) -> str:
    """Give a record without a number of its own the next one."""
    number = f"REC-{year}-{doc_id:04d}"
    update_row(conn, "repository_documents", {"doc_number": number}, {"id": doc_id})
    return number
