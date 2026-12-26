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

"""The SQL behind public records and requests for them. The rules are in documents.py and requests.py."""
from __future__ import annotations

from datetime import date

from psycopg import sql

from ...rows import Conn, Row, require_row, returned_row
from ...writes import NOW, insert_row, update_row

_RECORD_COLS = (
    "id, doc_number, category, title, counterparty, effective_date, expiration_date, "
    "renewal_notice_days, status, tags, notes, is_public, created_by, created_at, updated_at, "
    "auto_unpublish_on_expire"
)
_REQUEST_COLS = (
    "id, request_number, requester_name, requester_email, requester_phone, "
    "subject, description, department, status, due_date, assigned_to, "
    "fee_estimate, response_notes, fulfillment_filename, fulfilled_at, created_at, updated_at"
)
_HAS_WORDS = "(doc_number ILIKE %s OR title ILIKE %s OR counterparty ILIKE %s OR tags ILIKE %s)"
_NOT_EXPIRED = "(NOT auto_unpublish_on_expire OR expiration_date = '' OR expiration_date >= %s)"
_EXPIRING = (
    "status IN ('active', 'pending') "
    "AND expiration_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' "
    "AND expiration_date::date <= (%s::date + renewal_notice_days)"
)


def _records_where(conn: Conn, clauses: list[tuple[str, list]], order: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        sql.SQL("SELECT {} FROM repository_documents WHERE {} ORDER BY {} LIMIT %s OFFSET %s").format(
            sql.SQL(_RECORD_COLS), sql.SQL(" AND ").join(sql.SQL(text) for text, _ in clauses), sql.SQL(order)
        ),
        [*(value for _, values in clauses for value in values), limit, offset],
    ).fetchall()


def public_records(
    conn: Conn, *, category: str, year: str, words: str, today: date, limit: int, offset: int
) -> list[Row]:
    """Records residents may see. A year holds those dated in it; ``undated`` holds those without a date."""
    clauses: list[tuple[str, list]] = [
        ("is_public = TRUE", []),
        (_NOT_EXPIRED, [today.isoformat()]),
    ]
    if category:
        clauses.append(("category = %s", [category]))
    if year.lower() == "undated":
        clauses.append(("effective_date = ''", []))
    elif year:
        clauses.append(("effective_date LIKE %s", [f"{year}%"]))
    if words:
        clauses.append((_HAS_WORDS, [f"%{words}%"] * 4))
    return _records_where(conn, clauses, "effective_date DESC, id DESC", limit, offset)


def public_record_facets(conn: Conn, *, today: date) -> list[Row]:
    """Each category and year among the records residents may see. A record with no date is ``Undated``."""
    return conn.execute(
        sql.SQL(
            "SELECT DISTINCT category, CASE WHEN effective_date = '' THEN 'Undated' ELSE LEFT(effective_date, 4) END AS year "
            "FROM repository_documents WHERE is_public = TRUE AND {}"
        ).format(sql.SQL(_NOT_EXPIRED)),
        (today.isoformat(),),
    ).fetchall()


def record_categories(conn: Conn) -> list[str]:
    """Every category a record has, also those only an import or an integration gave."""
    rows = conn.execute("SELECT DISTINCT category FROM repository_documents WHERE category <> ''").fetchall()
    return sorted((r["category"] for r in rows), key=str.lower)


def staff_records(
    conn: Conn, *, category: str, status: str, words: str, expiring_on: date | None, limit: int, offset: int
) -> list[Row]:
    clauses: list[tuple[str, list]] = [("TRUE", [])]
    if category:
        clauses.append(("category = %s", [category]))
    if status:
        clauses.append(("status = %s", [status]))
    if expiring_on:
        clauses.append((_EXPIRING, [expiring_on]))
    if words:
        clauses.append((_HAS_WORDS, [f"%{words}%"] * 4))
    return _records_where(conn, clauses, "updated_at DESC, id DESC", limit, offset)


def newest_records_with(conn: Conn, terms: list[str], *, public_on: date | None, search_notes: bool, limit: int) -> list[Row]:
    """The newest records with any of these words in them or in a file's name. With ``public_on``, those public that day."""
    clauses: list[tuple[str, list]] = [("TRUE", [])]
    if public_on:
        clauses = [("is_public = TRUE", []), (_NOT_EXPIRED, [public_on.isoformat()])]
    if terms:
        columns = ["title", "tags", "doc_number", *(["notes"] if search_notes else [])]
        has_term = " OR ".join([
            *(f"{column} ILIKE %s" for column in columns),
            "EXISTS (SELECT 1 FROM repository_files f WHERE f.document_id = repository_documents.id AND f.filename ILIKE %s)",
        ])
        likes = [f"%{term}%" for term in terms for _ in range(len(columns) + 1)]
        clauses.append(("(" + " OR ".join([has_term] * len(terms)) + ")", likes))
    return _records_where(conn, clauses, "id DESC", limit, 0)


def count_expiring(conn: Conn, today: date) -> int:
    """Records in use that have expired, or will within their own notice period."""
    return int(returned_row(conn.execute(f"SELECT COUNT(*) FROM repository_documents WHERE {_EXPIRING}", (today,)))[0])


def find_record(conn: Conn, doc_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM repository_documents WHERE id = %s").format(sql.SQL(_RECORD_COLS)), (doc_id,)
    ).fetchone()


def lock_record(conn: Conn, doc_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, doc_number, title, is_public FROM repository_documents WHERE id = %s FOR UPDATE", (doc_id,)
    ).fetchone()


def share_lock_record(conn: Conn, doc_id: int) -> Row | None:
    """Keep a record from being deleted while a file is added to it."""
    return conn.execute("SELECT id FROM repository_documents WHERE id = %s FOR SHARE", (doc_id,)).fetchone()


def number_in_use(conn: Conn, number: str, *, but_record: int = 0) -> bool:
    """Whether another record has this number, whatever its capitals."""
    return conn.execute(
        "SELECT 1 FROM repository_documents WHERE LOWER(doc_number) = LOWER(%s) AND id <> %s", (number, but_record)
    ).fetchone() is not None


def insert_record(conn: Conn, values: dict) -> int:
    return insert_row(conn, "repository_documents", values)["id"]


def number_record(conn: Conn, doc_id: int, year: int) -> str:
    """Give a record without a number of its own the next one."""
    number = f"REC-{year}-{doc_id:04d}"
    update_row(conn, "repository_documents", {"doc_number": number}, {"id": doc_id})
    return number


def insert_record_file(conn: Conn, values: dict) -> int:
    return insert_row(conn, "repository_files", values)["id"]


def change_record(conn: Conn, doc_id: int, changes: dict) -> None:
    update_row(conn, "repository_documents", {**changes, "updated_at": NOW}, {"id": doc_id})


def record_changed(conn: Conn, doc_id: int) -> None:
    """Note that a record's files changed, so that it moves up the list."""
    change_record(conn, doc_id, {})


def delete_record_row(conn: Conn, doc_id: int) -> None:
    conn.execute("DELETE FROM repository_documents WHERE id = %s", (doc_id,))


def files_of_records(conn: Conn, doc_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT id, document_id, title, filename, content_type, size_bytes, uploaded_by, created_at "
        "FROM repository_files WHERE document_id = ANY(%s) ORDER BY id ASC",
        (doc_ids,),
    ).fetchall()


def stored_files_of(conn: Conn, doc_id: int) -> list[Row]:
    return conn.execute("SELECT id, object_key FROM repository_files WHERE document_id = %s", (doc_id,)).fetchall()


def find_file(conn: Conn, file_id: int) -> Row | None:
    return conn.execute(
        "SELECT filename, content_type, object_key FROM repository_files WHERE id = %s", (file_id,)
    ).fetchone()


def find_public_file(conn: Conn, file_id: int) -> Row | None:
    return conn.execute(
        "SELECT f.filename, f.content_type, f.object_key, d.is_public, d.auto_unpublish_on_expire, d.expiration_date "
        "FROM repository_files f JOIN repository_documents d ON d.id = f.document_id "
        "WHERE f.id = %s AND d.is_public = TRUE",
        (file_id,),
    ).fetchone()


def file_visibility(conn: Conn, file_id: int) -> Row | None:
    """What decides whether residents may open a file."""
    return conn.execute(
        "SELECT d.is_public, d.auto_unpublish_on_expire, d.expiration_date "
        "FROM repository_files f JOIN repository_documents d ON d.id = f.document_id "
        "WHERE f.id = %s",
        (file_id,),
    ).fetchone()


def delete_file_row(conn: Conn, doc_id: int, file_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM repository_files WHERE id = %s AND document_id = %s RETURNING object_key, filename",
        (file_id, doc_id),
    ).fetchone()


def insert_request(conn: Conn, values: dict) -> int:
    return insert_row(conn, "public_records_requests", values)["id"]


def number_request(conn: Conn, req_id: int, number: str) -> Row:
    return require_row(update_row(conn, "public_records_requests", {"request_number": number}, {"id": req_id}, _REQUEST_COLS))


def find_request(conn: Conn, req_id: int) -> Row | None:
    return conn.execute(
        "SELECT fulfillment_object_key, fulfillment_filename FROM public_records_requests WHERE id = %s", (req_id,)
    ).fetchone()


def find_request_by_number(conn: Conn, number: str) -> Row | None:
    """The request with this number, given in capitals."""
    return conn.execute(
        "SELECT id, request_number, subject, department, status, due_date, fee_estimate, response_notes, "
        "fulfillment_object_key, fulfillment_filename, fulfilled_at, created_at "
        "FROM public_records_requests WHERE UPPER(request_number) = %s",
        (number,),
    ).fetchone()


def matching_requests(conn: Conn, *, status: str, words: str, limit: int, offset: int) -> list[Row]:
    like = f"%{words}%"
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM public_records_requests "
            "WHERE (%s = '' OR status = %s) "
            "AND (%s = '%%' OR request_number ILIKE %s OR subject ILIKE %s OR requester_name ILIKE %s) "
            "ORDER BY id DESC LIMIT %s OFFSET %s"
        ).format(sql.SQL(_REQUEST_COLS)),
        (status, status, like, like, like, like, limit, offset),
    ).fetchall()


def lock_request(conn: Conn, req_id: int) -> Row | None:
    return conn.execute(
        "SELECT fulfillment_object_key, status, due_date, created_at FROM public_records_requests WHERE id = %s FOR UPDATE", (req_id,)
    ).fetchone()


def change_request(conn: Conn, req_id: int, changes: dict) -> Row:
    """Change a locked request. The day it was first fulfilled is kept."""
    set_now: dict = {"updated_at": NOW}
    if changes.get("status") == "fulfilled":
        set_now["fulfilled_at"] = sql.SQL("COALESCE(fulfilled_at, now())")
    return require_row(update_row(conn, "public_records_requests", {**changes, **set_now}, {"id": req_id}, _REQUEST_COLS))


def save_request_file(conn: Conn, req_id: int, object_key: str, filename: str) -> Row:
    """Keep the answer to a request. One that staff had not answered yet is now ready."""
    return returned_row(conn.execute(
        sql.SQL(
            "UPDATE public_records_requests SET fulfillment_object_key = %s, fulfillment_filename = %s, "
            "status = CASE WHEN status IN ('submitted','in_review') THEN 'ready' ELSE status END, updated_at = now() "
            "WHERE id = %s RETURNING {}"
        ).format(sql.SQL(_REQUEST_COLS)),
        (object_key, filename, req_id),
    ))


def delete_request_row(conn: Conn, req_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM public_records_requests WHERE id = %s RETURNING request_number, fulfillment_object_key", (req_id,)
    ).fetchone()


def delete_old_requests(conn: Conn, years: int) -> tuple[int, list[str]]:
    """Delete finished records requests older than this. Returns how many, and the stored files to remove afterwards."""
    rows = conn.execute(
        "DELETE FROM public_records_requests "
        "WHERE status IN ('fulfilled', 'closed', 'denied') "
        "AND updated_at < now() - make_interval(years => %s) "
        "RETURNING fulfillment_object_key",
        (years,),
    ).fetchall()
    return len(rows), [r[0] for r in rows if r[0]]
