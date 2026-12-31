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

"""The SQL behind parcels, their surveys and what the city holds about a property. The lists are in the queries of permits."""
from __future__ import annotations

from psycopg import sql

from ....db.rows import Conn, Row, returned_row
from ....saving.writes import insert_row
from ....values.civic_time import CITY_TIMEZONE_SQL
from ..access import SUBMITTED_AT
from ..queries import _COMP_COLS
from ..schema import FINISHED_PERMIT_STATUSES

# Whether a parcel (pp) is the property of a permit (up). An address can have several parcels: without a parcel number, the
# permit is linked to none of them, and all of them count.
_SAME_PROPERTY = (
    "(up.property_id = pp.id OR (up.property_id IS NULL AND BTRIM(up.parcel_id) = '' "
    "AND BTRIM(pp.address) <> '' AND LOWER(BTRIM(up.property_address)) = LOWER(BTRIM(pp.address))))"
)

# Whether an applicant (the parameter) may see a survey (ps) of a parcel (pp): it came with their own permit, or the
# city confirmed that a permit of theirs is for this parcel.
_THEIR_SURVEY = (
    "EXISTS (SELECT 1 FROM permits up WHERE up.applicant_user_id = %s "
    "AND (up.id = ps.permit_id "
    f"OR (up.parcel_verified_by <> '' AND up.status IN ('approved', 'issued', 'closed') AND {_SAME_PROPERTY})))"
)

_NEWEST_SURVEY_FIRST = (
    f"ORDER BY COALESCE(ps.survey_date, (ps.created_at AT TIME ZONE {CITY_TIMEZONE_SQL})::date) DESC, ps.id DESC"
)

# ------------------------------------------------------------------ parcels


def parcel_with_id(conn: Conn, parcel_id: str) -> Row | None:
    """The parcel with this parcel ID, in upper or lower case."""
    return conn.execute(
        "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, "
        "zoning_district, latitude, longitude "
        "FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s)",
        (parcel_id,),
    ).fetchone()


def parcel_at_address(conn: Conn, address_re: str, address: str) -> Row | None:
    """The first parcel whose address matches, or better one with exactly this address."""
    return conn.execute(
        "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, "
        "zoning_district, latitude, longitude "
        "FROM permit_parcels WHERE address ~* %s ORDER BY (LOWER(TRIM(address)) = LOWER(%s)) DESC, id ASC LIMIT 1",
        (address_re, address),
    ).fetchone()


def parcels_for_map(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT id, parcel_id, address, owner_name, zoning_district, latitude, longitude "
        "FROM permit_parcels ORDER BY id ASC"
    ).fetchall()


def parcel_exists(conn: Conn, parcel_pk: int) -> bool:
    return conn.execute("SELECT id FROM permit_parcels WHERE id = %s", (parcel_pk,)).fetchone() is not None


def lock_parcel_against_deletion(conn: Conn, parcel_pk: int) -> bool:
    """Whether the parcel is still there. If it is, it stays until the transaction ends."""
    return conn.execute(
        "SELECT 1 FROM permit_parcels WHERE id = %s FOR KEY SHARE", (parcel_pk,)
    ).fetchone() is not None


def lock_parcel(conn: Conn, parcel_pk: int) -> Row | None:
    return conn.execute(
        "SELECT parcel_id, address FROM permit_parcels WHERE id = %s FOR UPDATE", (parcel_pk,)
    ).fetchone()


def delete_parcel(conn: Conn, parcel_pk: int) -> Row | None:
    return conn.execute(
        "DELETE FROM permit_parcels WHERE id = %s RETURNING id, parcel_id, address", (parcel_pk,)
    ).fetchone()


# ------------------------------------------------------------------ what is at a property


def permits_at(conn: Conn, parcel_pk: int | None, parcel_id: str, address_re: str) -> list[Row]:
    """Permits linked to the parcel, or that give its parcel ID or address. What is not given is not looked for."""
    clauses = []
    params: list = []
    if parcel_pk is not None:
        clauses.append("property_id = %s")
        params.append(parcel_pk)
    if parcel_id:
        clauses.append("LOWER(parcel_id) = LOWER(%s)")
        params.append(parcel_id)
    if address_re:
        clauses.append("property_address ~* %s")
        params.append(address_re)

    return conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, status, "
        "       applicant_name, contractor_name, contractor_license, property_address, "
        f"       parcel_id, estimated_value_cents, fee_amount_cents, payment_status, {SUBMITTED_AT}, issued_at "
        f"FROM permits WHERE ({' OR '.join(clauses)}) ORDER BY id DESC",
        params,
    ).fetchall() if clauses else []


def inspections_of(conn: Conn, permit_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT i.id, i.permit_id, p.permit_number, i.inspection_type, i.scheduled_date, "
        "       i.inspector, i.result, i.notes, i.completed_at "
        "FROM permit_inspections i JOIN permits p ON p.id = i.permit_id "
        "WHERE i.permit_id = ANY(%s) ORDER BY i.id DESC",
        (permit_ids,),
    ).fetchall() if permit_ids else []


def programs_at(conn: Conn, parcel_id: str, address_re: str) -> list[Row]:
    """Compliance programs that give this parcel ID or address."""
    clauses = []
    params: list = []
    if parcel_id:
        clauses.append(sql.SQL("LOWER(parcel_id) = LOWER(%s)"))
        params.append(parcel_id)
    if address_re:
        clauses.append(sql.SQL("property_address ~* %s"))
        params.append(address_re)
    return conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE ({}) ORDER BY id DESC").format(
            sql.SQL(_COMP_COLS), sql.SQL(" OR ").join(clauses)
        ),
        params,
    ).fetchall() if clauses else []


def count_open_permits(conn: Conn) -> dict[int, int]:
    """How many permits that are not finished each parcel has, for the parcels that have any."""
    return {row["property_id"]: row["n"] for row in conn.execute(
        "SELECT property_id, COUNT(*) AS n FROM permits WHERE property_id IS NOT NULL AND status <> ALL(%s) GROUP BY property_id",
        (list(FINISHED_PERMIT_STATUSES),),
    ).fetchall()}


# ------------------------------------------------------------------ surveys


def surveys_of_parcel(conn: Conn, parcel_pk: int) -> list[Row]:
    return conn.execute(
        "SELECT ps.id, ps.property_id, ps.permit_id, p.permit_number, ps.survey_type, "
        "       ps.survey_date, ps.surveyor_name, ps.filename, ps.notes, ps.uploaded_by, ps.created_at "
        "FROM property_surveys ps "
        "LEFT JOIN permits p ON p.id = ps.permit_id "
        f"WHERE ps.property_id = %s {_NEWEST_SURVEY_FIRST}",
        (parcel_pk,),
    ).fetchall()


def visible_surveys(conn: Conn, parcel_id: str, address: str, user_id: int, *, sees_all: bool) -> list[Row]:
    """Surveys by parcel ID or address, at least one of which is given. Unless `sees_all`, only those this applicant may see."""
    clauses = []
    params: list = []
    if parcel_id:
        clauses.append("LOWER(pp.parcel_id) = LOWER(%s)")
        params.append(parcel_id)
    if address:
        clauses.append("LOWER(pp.address) = LOWER(%s)")
        params.append(address)
    params += [sees_all, user_id]
    return conn.execute(
        "SELECT ps.id, ps.survey_type, ps.survey_date, ps.surveyor_name, ps.filename, "
        "       ps.created_at, p.permit_number "
        "FROM property_surveys ps "
        "JOIN permit_parcels pp ON pp.id = ps.property_id "
        "LEFT JOIN permits p ON p.id = ps.permit_id "
        f"WHERE ({' OR '.join(clauses)}) AND (%s OR {_THEIR_SURVEY}) {_NEWEST_SURVEY_FIRST}",
        params,
    ).fetchall() if clauses else []


def survey_to_download(conn: Conn, survey_id: int, user_id: int) -> Row | None:
    """A survey's file, and whether this applicant may see it (`is_theirs`)."""
    return conn.execute(
        f"SELECT ps.filename, ps.content_type, ps.object_key, {_THEIR_SURVEY} AS is_theirs "
        "FROM property_surveys ps JOIN permit_parcels pp ON pp.id = ps.property_id WHERE ps.id = %s",
        (user_id, survey_id),
    ).fetchone()


def survey_to_check(conn: Conn, survey_id: int) -> Row | None:
    return conn.execute("SELECT filename, object_key FROM property_surveys WHERE id = %s", (survey_id,)).fetchone()


def count_surveys_at_permit(conn: Conn, permit_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM property_surveys ps JOIN permit_parcels pp ON pp.id = ps.property_id "
        f"JOIN permits up ON up.id = %s WHERE {_SAME_PROPERTY}", (permit_id,),
    ))[0]


def unfiled_survey_documents(conn: Conn, permit_id: int) -> list[Row]:
    """Current survey and as-built documents of a permit that are not on a parcel's record yet."""
    return conn.execute(
        "SELECT doc_category, title, filename, content_type, size_bytes, object_key FROM permit_documents d "
        "WHERE permit_id = %s AND NOT is_superseded "
        "AND (doc_category ILIKE '%%survey%%' OR LOWER(TRIM(doc_category)) IN ('as-built', 'as_built', 'as-built drawing')) "
        "AND NOT EXISTS (SELECT 1 FROM property_surveys s WHERE s.object_key = d.object_key) ORDER BY id",
        (permit_id,),
    ).fetchall()


def survey_keys(conn: Conn, parcel_pk: int) -> list[str]:
    """Where the files of the parcel's surveys are stored."""
    return [
        r["object_key"]
        for r in conn.execute("SELECT object_key FROM property_surveys WHERE property_id = %s", (parcel_pk,)).fetchall()
    ]


def insert_survey(conn: Conn, values: dict) -> Row:
    return insert_row(
        conn, "property_surveys", values,
        "id, property_id, permit_id, survey_type, survey_date, surveyor_name, filename, notes, uploaded_by, created_at",
    )


def delete_survey(conn: Conn, survey_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM property_surveys WHERE id = %s RETURNING filename, object_key", (survey_id,)
    ).fetchone()


def delete_surveys_of_file(conn: Conn, permit_id: int, object_key: str) -> None:
    conn.execute(
        "DELETE FROM property_surveys WHERE permit_id = %s AND object_key = %s", (permit_id, object_key)
    )
