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

"""The SQL behind the meeting templates, the document templates and the agenda categories. The rules are in preferences."""
from __future__ import annotations

from ...db.rows import Conn, Row, returned_row

_DOCUMENT_TEMPLATE_COLS = "id, name, doc_kind, description, body_template, is_system, created_at, updated_at"


def categories_in_use(conn: Conn) -> list[Row]:
    """Each category that agendas are in, with how many."""
    return conn.execute(
        "SELECT status, COUNT(*) AS agendas FROM agendas WHERE status <> '' GROUP BY status"
    ).fetchall()


def meeting_templates(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT id, name, body, meeting_time, items, created_at, updated_at "
        "FROM agenda_templates ORDER BY name, id"
    ).fetchall()


def delete_meeting_template(conn: Conn, template_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM agenda_templates WHERE id = %s RETURNING id, name", (template_id,)
    ).fetchone()


def document_templates_with_text(conn: Conn) -> list[Row]:
    return conn.execute(
        f"SELECT {_DOCUMENT_TEMPLATE_COLS} FROM document_templates ORDER BY is_system DESC, doc_kind, name, id"
    ).fetchall()


def insert_document_template(conn: Conn, *, name: str, doc_kind: str, description: str, body_template: str) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO document_templates (name, doc_kind, description, body_template, is_system) "
        f"VALUES (%s, %s, %s, %s, FALSE) RETURNING {_DOCUMENT_TEMPLATE_COLS}",
        (name, doc_kind, description, body_template),
    ))


def document_template_to_edit(conn: Conn, template_id: int) -> Row | None:
    return conn.execute(
        "SELECT name, doc_kind, description, body_template FROM document_templates WHERE id = %s",
        (template_id,),
    ).fetchone()


def update_document_template(
    conn: Conn, template_id: int, *, name: str, doc_kind: str, description: str, body_template: str
) -> Row | None:
    return conn.execute(
        "UPDATE document_templates SET name = %s, doc_kind = %s, description = %s, body_template = %s, updated_at = now() "
        f"WHERE id = %s RETURNING {_DOCUMENT_TEMPLATE_COLS}",
        (name, doc_kind, description, body_template, template_id),
    ).fetchone()


def delete_custom_document_template(conn: Conn, template_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM document_templates WHERE id = %s AND is_system = FALSE RETURNING id, name",
        (template_id,),
    ).fetchone()
