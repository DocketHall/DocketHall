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

"""Directory entry and FAQ queries, shared by the screens and the assistant.

Callers check permission and input, and write their own audit entry.
"""
from __future__ import annotations

from .writes import NOW, insert_row, update_row
from .rows import Conn, Row


def insert_contact(conn: Conn, values: dict) -> Row:
    return insert_row(
        conn, "city_directory_entries", values,
        "id, name, title_role, department, email, phone, office_hours, notes, is_elected, sort_order, is_public, created_at",
    )


def insert_faq(conn: Conn, values: dict) -> Row:
    return insert_row(
        conn, "city_faqs", values, "id, question, answer, category, sort_order, is_public, created_at, updated_at"
    )


def update_contact(conn: Conn, contact_id: int, changes: dict, returning: str) -> Row | None:
    return update_row(conn, "city_directory_entries", changes, {"id": contact_id}, returning)


def update_faq(conn: Conn, faq_id: int, changes: dict, returning: str) -> Row | None:
    return update_row(conn, "city_faqs", {**changes, "updated_at": NOW}, {"id": faq_id}, returning)
