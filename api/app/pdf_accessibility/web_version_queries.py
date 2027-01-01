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

"""The SQL on the web versions of PDFs, and on the automatic conversions they were made from."""
from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from ..db.rows import Conn, Row, returned_row

_COMPANION_COLS = (
    "id, source_type, source_id, source_object_key, source_sha256, source_page_count, "
    "title, language, html_content, plain_text, generation_method, used_ocr, ai_model, "
    "review_notes, status, reviewed_by, reviewed_at, published_at, created_by, created_at, updated_at, "
    "publication, keep_pdf_reason, gaps"
)

# ------------------------------------------------------------------ what the public may open


def published_versions(conn: Conn, source_types: list[str]) -> list[Row]:
    """Approved versions and those being updated, of these types or, with none given, of every type."""
    if source_types:
        return conn.execute(
            "SELECT source_type, source_id, title, status, publication "
            "FROM accessible_html_companions "
            "WHERE (status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL)) AND source_type = ANY(%s) "
            "ORDER BY source_type, source_id",
            (source_types,),
        ).fetchall()
    return conn.execute(
        "SELECT source_type, source_id, title, status, publication "
        "FROM accessible_html_companions "
        "WHERE status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL) "
        "ORDER BY source_type, source_id"
    ).fetchall()


def published_version(conn: Conn, source_type: str, source_id: int) -> Row | None:
    return conn.execute(
        "SELECT title, language, html_content, source_page_count, used_ocr, reviewed_at, published_at, "
        "status, publication "
        "FROM accessible_html_companions "
        "WHERE source_type = %s AND source_id = %s "
        "AND (status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL))",
        (source_type, source_id),
    ).fetchone()


# ------------------------------------------------------------------ for staff


def web_version(conn: Conn, source_type: str, source_id: int) -> Row | None:
    return conn.execute(
        f"SELECT {_COMPANION_COLS} FROM accessible_html_companions WHERE source_type = %s AND source_id = %s",
        (source_type, source_id),
    ).fetchone()


def review_notes(conn: Conn, source_type: str, source_id: int) -> list[str]:
    row = conn.execute(
        "SELECT review_notes FROM accessible_html_companions WHERE source_type = %s AND source_id = %s",
        (source_type, source_id),
    ).fetchone()
    return row["review_notes"] if row else []


def lock_web_version(conn: Conn, source_type: str, source_id: int) -> Row | None:
    return conn.execute(
        "SELECT title, language, review_notes, source_sha256, gaps, html_content FROM accessible_html_companions "
        "WHERE source_type = %s AND source_id = %s FOR UPDATE",
        (source_type, source_id),
    ).fetchone()


def save_draft(
    conn: Conn, source_type: str, source_id: int, *, source_object_key: str, source_sha256: str, source_page_count: int,
    title: str, language: str, html_content: str, plain_text: str, generation_method: str, used_ocr: bool, ai_model: str,
    notes: list[str] | None, created_by: str, gaps: list[dict[str, str]],
) -> Row:
    """Save the version as a draft. With `notes` as None, those already kept with it stay."""
    return returned_row(conn.execute(
        "INSERT INTO accessible_html_companions "
        "(source_type, source_id, source_object_key, source_sha256, source_page_count, "
        " title, language, html_content, plain_text, generation_method, used_ocr, ai_model, "
        " review_notes, status, created_by, gaps) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'draft', %s, %s) "
        "ON CONFLICT (source_type, source_id) DO UPDATE SET "
        "  source_object_key = EXCLUDED.source_object_key, "
        "  source_sha256 = EXCLUDED.source_sha256, "
        "  source_page_count = EXCLUDED.source_page_count, "
        "  title = EXCLUDED.title, "
        "  language = EXCLUDED.language, "
        "  html_content = EXCLUDED.html_content, "
        "  plain_text = EXCLUDED.plain_text, "
        "  generation_method = EXCLUDED.generation_method, "
        "  used_ocr = EXCLUDED.used_ocr, "
        "  ai_model = EXCLUDED.ai_model, "
        "  review_notes = COALESCE(%s, accessible_html_companions.review_notes), "
        "  status = 'draft', "
        "  gaps = EXCLUDED.gaps, "
        "  updated_at = now() "
        f"RETURNING {_COMPANION_COLS}",
        (
            source_type, source_id, source_object_key, source_sha256,
            source_page_count, title, language,
            html_content, plain_text, generation_method, used_ocr, ai_model,
            Jsonb(notes or []), created_by, Jsonb(gaps),
            None if notes is None else Jsonb(notes),
        ),
    ))


def mark_stale(conn: Conn, source_type: str, source_id: int) -> None:
    conn.execute(
        "UPDATE accessible_html_companions SET status = 'stale', updated_at = now() "
        "WHERE source_type = %s AND source_id = %s AND status IN ('approved', 'draft')",
        (source_type, source_id),
    )


def approve(
    conn: Conn, source_type: str, source_id: int, *, notes: list[Any], reviewed_by: str, publication: str, keep_pdf_reason: str,
) -> Row:
    return returned_row(conn.execute(
        "UPDATE accessible_html_companions "
        "SET status = 'approved', review_notes = %s, reviewed_by = %s, reviewed_at = now(), "
        "    published_at = COALESCE(published_at, now()), updated_at = now(), publication = %s, keep_pdf_reason = %s "
        "WHERE source_type = %s AND source_id = %s "
        f"RETURNING {_COMPANION_COLS}",
        (Jsonb(notes), reviewed_by, publication, keep_pdf_reason, source_type, source_id),
    ))


def unpublish(conn: Conn, source_type: str, source_id: int) -> Row | None:
    """None when the document has no published version."""
    return conn.execute(
        "UPDATE accessible_html_companions "
        "SET status = CASE WHEN status = 'approved' THEN 'draft' ELSE status END, published_at = NULL, updated_at = now() "
        "WHERE source_type = %s AND source_id = %s AND (status = 'approved' OR published_at IS NOT NULL) "
        f"RETURNING {_COMPANION_COLS}",
        (source_type, source_id),
    ).fetchone()


def delete_web_version(conn: Conn, source_type: str, source_id: int) -> bool:
    return conn.execute(
        "DELETE FROM accessible_html_companions WHERE source_type = %s AND source_id = %s RETURNING id",
        (source_type, source_id),
    ).fetchone() is not None


# ------------------------------------------------------------------ automatic conversions


def latest_warnings(conn: Conn, source_type: str, source_id: int, hashes: list[str]) -> list[str]:
    """What the newest conversion of a file with one of these hashes warned about."""
    row = conn.execute(
        "SELECT warnings FROM pdf_conversions WHERE source_type = %s AND source_id = %s AND source_sha256 = ANY(%s) "
        "ORDER BY created_at DESC LIMIT 1",
        (source_type, source_id, hashes),
    ).fetchone()
    return list(row["warnings"]) if row else []


def was_converted_with_ocr(conn: Conn, source_type: str, source_id: int, hashes: list[str]) -> bool:
    return conn.execute(
        "SELECT 1 FROM pdf_conversions WHERE source_type = %s AND source_id = %s AND source_sha256 = ANY(%s) AND used_ocr",
        (source_type, source_id, hashes),
    ).fetchone() is not None
