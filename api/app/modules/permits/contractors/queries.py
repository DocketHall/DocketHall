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

"""The SQL behind the contractor registry and its documents. The staff lists are in the queries of permits."""
from __future__ import annotations

from psycopg import sql

from ....db.rows import Conn, Row, returned_row
from ....saving.writes import insert_row
from ....text.search_words import each_word
from ..schema import FINISHED_PERMIT_STATUSES
from .licenses import _CONTRACTOR_COLS

# ------------------------------------------------------------------ registrations


def contractor(conn: Conn, contractor_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
        (contractor_id,),
    ).fetchone()


def license_of_contractor(conn: Conn, contractor_id: int) -> Row | None:
    return conn.execute("SELECT id, license_number FROM contractor_licenses WHERE id = %s", (contractor_id,)).fetchone()


def active_contractors(conn: Conn, text: str, *, limit: int, offset: int) -> list[Row]:
    """Those an applicant may choose, by licence number or business name."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM contractor_licenses "
            "WHERE status = 'active' "
            "AND concat_ws(' ', license_number, business_name) ILIKE ALL(%s) "
            "ORDER BY business_name ASC, id ASC LIMIT %s OFFSET %s"
        ).format(sql.SQL(_CONTRACTOR_COLS)),
        (each_word(text), limit, offset),
    ).fetchall()


def permits_of_contractor(conn: Conn, contractor_id: int, license_number: str, *, limit: int, offset: int) -> list[Row]:
    """Permits linked to the registration, and those linked to none that give its licence number."""
    return conn.execute(
        "SELECT id, permit_number, permit_type_name, property_address, status, created_at "
        "FROM permits "
        "WHERE contractor_id = %s OR (contractor_id IS NULL AND %s <> '' AND LOWER(contractor_license) = LOWER(%s)) "
        "ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (contractor_id, license_number, license_number, limit, offset),
    ).fetchall()


def names_of_contractors(conn: Conn) -> list[Row]:
    """Every registration that somebody could mean, by name. A revoked one is left out."""
    return conn.execute(
        "SELECT id, business_name, license_number, status FROM contractor_licenses WHERE status <> 'revoked' ORDER BY business_name, id"
    ).fetchall()


def name_contractor(conn: Conn, permit_id: int, contractor_id: int) -> None:
    """Put this registration on the permit, with its name and number."""
    conn.execute(
        "UPDATE permits SET contractor_id = c.id, contractor_name = c.business_name, contractor_license = c.license_number, "
        "performed_by = 'contractor', updated_at = now() FROM contractor_licenses c WHERE permits.id = %s AND c.id = %s",
        (permit_id, contractor_id),
    )


def permits_waiting_for(conn: Conn, license_number: str) -> list[int]:
    """Open permits that only give this license number.

    One that somebody is saving now is passed over, so that two saves never wait for each other. It counts as registered all
    the same, by its number.
    """
    return [row["id"] for row in conn.execute(
        "SELECT id FROM permits WHERE contractor_id IS NULL AND TRIM(contractor_license) <> '' "
        "AND LOWER(TRIM(contractor_license)) = LOWER(TRIM(%s)) AND status <> ALL(%s) ORDER BY id FOR UPDATE SKIP LOCKED",
        (license_number, list(FINISHED_PERMIT_STATUSES)),
    ).fetchall()]


def contractor_of_user(conn: Conn, user_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses WHERE user_id = %s LIMIT 1").format(sql.SQL(_CONTRACTOR_COLS)),
        (user_id,),
    ).fetchone()


def lock_contractor_of_user(conn: Conn, user_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses WHERE user_id = %s LIMIT 1 FOR UPDATE").format(sql.SQL(_CONTRACTOR_COLS)),
        (user_id,),
    ).fetchone()


def unclaimed_contractor(conn: Conn, email: str) -> Row | None:
    """The first registration with this address that belongs to no account."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM contractor_licenses "
            "WHERE user_id IS NULL AND LOWER(email) = LOWER(%s) "
            "ORDER BY id ASC LIMIT 1"
        ).format(sql.SQL(_CONTRACTOR_COLS)),
        (email,),
    ).fetchone()


def lock_unclaimed_contractor(conn: Conn, email: str) -> Row | None:
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM contractor_licenses "
            "WHERE user_id IS NULL AND LOWER(email) = LOWER(%s) "
            "ORDER BY id ASC LIMIT 1 FOR UPDATE"
        ).format(sql.SQL(_CONTRACTOR_COLS)),
        (email,),
    ).fetchone()


def insert_contractor(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "contractor_licenses", values, _CONTRACTOR_COLS)


def lock_contractor(conn: Conn, contractor_id: int) -> bool:
    """Whether there is such a contractor."""
    return conn.execute(
        "SELECT id FROM contractor_licenses WHERE id = %s FOR UPDATE", (contractor_id,)
    ).fetchone() is not None


def lock_contractor_insurance(conn: Conn, contractor_id: int) -> Row | None:
    return conn.execute(
        "SELECT coi_object_key, business_name FROM contractor_licenses WHERE id = %s FOR UPDATE", (contractor_id,)
    ).fetchone()


def lock_contractor_to_delete(conn: Conn, contractor_id: int) -> Row | None:
    return conn.execute(
        "SELECT coi_object_key, license_number, business_name FROM contractor_licenses WHERE id = %s FOR UPDATE",
        (contractor_id,),
    ).fetchone()


def delete_contractor(conn: Conn, contractor_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM contractor_licenses WHERE id = %s RETURNING id, license_number, business_name", (contractor_id,)
    ).fetchone()


# ------------------------------------------------------------------ documents


def count_documents(conn: Conn, contractor_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM contractor_documents WHERE contractor_id = %s", (contractor_id,)
    ))[0]


def document_to_download(conn: Conn, contractor_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "SELECT filename, content_type, object_key FROM contractor_documents WHERE id = %s AND contractor_id = %s",
        (document_id, contractor_id),
    ).fetchone()


def document_to_check(conn: Conn, contractor_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "SELECT filename, object_key FROM contractor_documents WHERE id = %s AND contractor_id = %s",
        (document_id, contractor_id),
    ).fetchone()


def insurance_to_download(conn: Conn, contractor_id: int, *, without_permit: bool) -> Row | None:
    """The current insurance certificate. Unless `without_permit`, only that of a contractor named on a permit."""
    return conn.execute(
        "SELECT coi_filename, coi_content_type, coi_object_key FROM contractor_licenses c WHERE id = %s "
        "AND (%s OR EXISTS (SELECT 1 FROM permits p WHERE p.contractor_id = c.id))",
        (contractor_id, without_permit),
    ).fetchone()


def lock_document_keys(conn: Conn, contractor_id: int) -> list[str]:
    """Where the files of all the contractor's documents are stored."""
    return [
        r["object_key"]
        for r in conn.execute(
            "SELECT object_key FROM contractor_documents WHERE contractor_id = %s AND object_key <> '' FOR UPDATE",
            (contractor_id,),
        ).fetchall()
    ]


def toggle_superseded(conn: Conn, contractor_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "UPDATE contractor_documents SET is_superseded = NOT is_superseded "
        "WHERE id = %s AND contractor_id = %s RETURNING id, filename, is_superseded",
        (document_id, contractor_id),
    ).fetchone()


def supersede_insurance(conn: Conn, contractor_id: int) -> None:
    conn.execute(
        "UPDATE contractor_documents SET is_superseded = TRUE "
        "WHERE contractor_id = %s AND doc_category IN ('COI', 'Certificate of Insurance')",
        (contractor_id,),
    )


def delete_document(conn: Conn, contractor_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM contractor_documents WHERE id = %s AND contractor_id = %s RETURNING object_key, filename",
        (document_id, contractor_id),
    ).fetchone()


def delete_documents_of_file(conn: Conn, contractor_id: int, object_key: str) -> None:
    conn.execute(
        "DELETE FROM contractor_documents WHERE contractor_id = %s AND object_key = %s",
        (contractor_id, object_key),
    )
