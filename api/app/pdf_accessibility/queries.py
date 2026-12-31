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

"""The SQL on the triage of stored PDFs, on people's reviews of them, and on the files kept from before a repair."""
from __future__ import annotations

from datetime import date

from psycopg.types.json import Jsonb

from ..db.rows import Conn, Row, returned_row

# ------------------------------------------------------------------ triage and exemptions


def exempt_files(conn: Conn) -> list[Row]:
    """Every exempt file, under its kind of exemption and with the newest first."""
    return conn.execute(
        "SELECT source_type, source_id, exemption_type, document_date FROM pdf_triage_status "
        "WHERE triage_status = 'archived_exempt' AND exemption_type <> '' "
        "ORDER BY exemption_type, document_date DESC NULLS LAST, source_type, source_id"
    ).fetchall()


def archived_files(conn: Conn, source_types: list[str]) -> list[Row]:
    """The files that are archived web content, of these types or, with none given, of every type."""
    return conn.execute(
        "SELECT source_type, source_id FROM pdf_triage_status "
        "WHERE triage_status = 'archived_exempt' AND exemption_type = 'archived_web' "
        "AND (%(all)s OR source_type = ANY(%(types)s)) ORDER BY source_type, source_id",
        {"all": not source_types, "types": source_types},
    ).fetchall()


def triage_of(conn: Conn, source_type: str, source_id: int) -> Row | None:
    return conn.execute(
        "SELECT triage_status, exemption_type FROM pdf_triage_status WHERE source_type = %s AND source_id = %s",
        (source_type, source_id),
    ).fetchone()


def save_triage(
    conn: Conn, source_type: str, source_id: int, *, triage_status: str, exempt_reason: str, source_sha256: str,
    updated_by: str, exemption_type: str, document_date: date | None, conditions: dict[str, bool],
) -> Row:
    """An empty hash keeps the one that is there."""
    return returned_row(conn.execute(
        "INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exempt_reason, source_sha256, updated_by, "
        "exemption_type, document_date, conditions) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (source_type, source_id) DO UPDATE SET "
        "  triage_status = EXCLUDED.triage_status, "
        "  exempt_reason = EXCLUDED.exempt_reason, "
        "  source_sha256 = CASE WHEN EXCLUDED.source_sha256 <> '' THEN EXCLUDED.source_sha256 ELSE pdf_triage_status.source_sha256 END, "
        "  exemption_type = EXCLUDED.exemption_type, "
        "  document_date = EXCLUDED.document_date, "
        "  conditions = EXCLUDED.conditions, "
        "  updated_by = EXCLUDED.updated_by, "
        "  updated_at = now() "
        "RETURNING source_type, source_id, triage_status, exempt_reason, source_sha256, updated_by, updated_at",
        (source_type, source_id, triage_status, exempt_reason, source_sha256, updated_by,
         exemption_type, document_date, Jsonb(conditions)),
    ))


# ------------------------------------------------------------------ reviews by a person


def save_review(conn: Conn, source_type: str, source_id: int, *, source_sha256: str, reviewed_by: str, note: str) -> None:
    conn.execute(
        "INSERT INTO pdf_human_reviews (source_type, source_id, source_sha256, reviewed_by, note) "
        "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (source_type, source_id) DO UPDATE SET "
        "source_sha256 = EXCLUDED.source_sha256, reviewed_by = EXCLUDED.reviewed_by, "
        "note = EXCLUDED.note, reviewed_at = now()",
        (source_type, source_id, source_sha256, reviewed_by, note),
    )


def delete_review(conn: Conn, source_type: str, source_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM pdf_human_reviews WHERE source_type = %s AND source_id = %s RETURNING reviewed_by, note",
        (source_type, source_id),
    ).fetchone()


# ------------------------------------------------------------------ files from before a repair


def keep_replaced_file(
    conn: Conn, source_type: str, source_id: int, *, object_key: str, sha256: str, size_bytes: int, created_by: str,
    repaired_sha256: str,
) -> None:
    """Remember the file that a repair replaced. `repaired_sha256` is the hash of the new one."""
    conn.execute(
        "INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes, created_by, repaired_sha256) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (source_type, source_id, object_key, sha256, size_bytes, created_by, repaired_sha256),
    )


def first_kept_file(conn: Conn, source_type: str, source_id: int) -> Row | None:
    return conn.execute(
        "SELECT object_key FROM pdf_original_versions WHERE source_type = %s AND source_id = %s ORDER BY id LIMIT 1",
        (source_type, source_id),
    ).fetchone()
