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

"""The SQL behind the documents on a permit and the printed permit."""
from __future__ import annotations

from ....db.rows import Conn, Row

# ------------------------------------------------------------------ the permit


def lock_permit_for_upload(conn: Conn, permit_id: int) -> None:
    conn.execute("SELECT id, status, as_built_status FROM permits WHERE id = %s FOR UPDATE", (permit_id,))


def lock_permit_status(conn: Conn, permit_id: int) -> Row | None:
    return conn.execute(
        "SELECT status, as_built_status FROM permits WHERE id = %s FOR UPDATE", (permit_id,)
    ).fetchone()


def mark_permit_changed(conn: Conn, permit_id: int) -> None:
    conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (permit_id,))


def put_as_built_under_review(conn: Conn, permit_id: int) -> None:
    conn.execute(
        "UPDATE permits SET as_built_status = 'under_review', updated_at = now() WHERE id = %s", (permit_id,)
    )


def has_inspection(conn: Conn, permit_id: int, inspection_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM permit_inspections WHERE id = %s AND permit_id = %s", (inspection_id, permit_id)
    ).fetchone() is not None


def checklist_item(conn: Conn, use_id: int | None, name: str) -> Row | None:
    """The entry of the use's checklist with this name, which is given in lower case."""
    return conn.execute(
        "SELECT e->>'name' AS name FROM permit_uses u, jsonb_array_elements(u.extra_documents) e "
        "WHERE u.id = %s AND lower(e->>'name') = %s",
        (use_id, name),
    ).fetchone()


def custom_fields_of_type(conn: Conn, type_id: int | None) -> Row | None:
    return conn.execute("SELECT custom_fields FROM permit_types WHERE id = %s", (type_id,)).fetchone()


def custom_fields_of_use(conn: Conn, use_id: int | None) -> Row | None:
    return conn.execute("SELECT custom_fields FROM permit_uses WHERE id = %s", (use_id,)).fetchone()


# ------------------------------------------------------------------ its documents


def count_documents(conn: Conn, permit_id: int) -> int:
    row = conn.execute("SELECT COUNT(*) FROM permit_documents WHERE permit_id = %s", (permit_id,)).fetchone()
    return row[0] if row else 0


def insert_document(conn: Conn, values: dict) -> None:
    conn.execute(
        "INSERT INTO permit_documents "
        "(permit_id, doc_category, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, "
        " inspection_id, revision_round, checklist_item) "
        "VALUES (%(permit_id)s, %(doc_category)s, %(title)s, %(filename)s, %(content_type)s, %(size_bytes)s, %(sha256)s, "
        " %(object_key)s, %(uploaded_by)s, %(inspection_id)s, %(revision_round)s, %(checklist_item)s)",
        values,
    )


def uploader_of_document(conn: Conn, permit_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "SELECT uploaded_by FROM permit_documents WHERE id = %s AND permit_id = %s", (document_id, permit_id)
    ).fetchone()


def toggle_superseded(conn: Conn, permit_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "UPDATE permit_documents SET is_superseded = NOT is_superseded "
        "WHERE id = %s AND permit_id = %s RETURNING id, title, filename, is_superseded",
        (document_id, permit_id),
    ).fetchone()


def delete_document(conn: Conn, permit_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM permit_documents WHERE id = %s AND permit_id = %s "
        "RETURNING object_key, doc_category, title, filename",
        (document_id, permit_id),
    ).fetchone()
