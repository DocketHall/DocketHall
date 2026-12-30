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

"""Land surveys of a parcel, and filing a permit's survey documents with it."""
import io
import os
import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool

from ...dates import parse_optional_date
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...civic_time import CITY_TIMEZONE_SQL, city_timezone, city_today
from ...db import pool
from ...ask_first import ask_to_delete
from ...field_errors import field_error
from ...file_use import remove_unused_files
from ...rows import Conn, returned_row
from ...storage import (
    PERMIT_DOCUMENT,
    document_bucket,
    document_storage,
    read_upload,
    staged_object,
    validate_document_upload,
)
from ...tenancy import tenant_object_key
from .file_downloads import send_private_file

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()

# Whether a parcel (pp) is the property of a permit (up).
_SAME_PROPERTY = (
    "CASE WHEN BTRIM(up.parcel_id) <> '' THEN LOWER(BTRIM(up.parcel_id)) = LOWER(BTRIM(pp.parcel_id)) "
    "ELSE BTRIM(pp.address) <> '' AND LOWER(BTRIM(up.property_address)) = LOWER(BTRIM(pp.address)) END"
)

# Whether an applicant (the parameter) may see a survey (ps) of a parcel (pp): it came with their own permit, or the
# city confirmed that a permit of theirs is for this parcel. The address counts only for a permit without a parcel
# number: one address can have several parcels, and staff confirm the one they are asked about.
_THEIR_SURVEY = (
    "EXISTS (SELECT 1 FROM permits up WHERE up.applicant_user_id = %s "
    "AND (up.id = ps.permit_id "
    f"OR (up.parcel_verified_by <> '' AND up.status IN ('approved', 'issued', 'closed') AND {_SAME_PROPERTY})))"
)


def surveys_of_property(conn: Conn, permit_id: int) -> int:
    """How many surveys confirming the property of this permit opens to its applicant."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM property_surveys ps JOIN permit_parcels pp ON pp.id = ps.property_id "
        f"JOIN permits up ON up.id = %s WHERE {_SAME_PROPERTY}", (permit_id,),
    ))[0]


def find_or_create_parcel_for_permit(conn: Conn, permit: dict, *, allow_create: bool = False) -> int | None:
    pid_str = (permit.get("parcel_id") or "").strip()
    addr_str = (permit.get("property_address") or "").strip()
    if not pid_str and not addr_str:
        return None
    if pid_str:
        row = conn.execute(
            "SELECT id FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s)",
            (pid_str,),
        ).fetchone()
        if row:
            return row["id"]
    if addr_str:
        row = conn.execute(
            "SELECT id FROM permit_parcels WHERE LOWER(address) = LOWER(%s) ORDER BY id ASC LIMIT 1",
            (addr_str,),
        ).fetchone()
        if row:
            return row["id"]
    if not allow_create:
        return None
    gen_pid = pid_str or f"ADDR-{permit['id']}"
    row = conn.execute(
        # The owner stays empty: the applicant typed that name, and a property record must not repeat it as a fact.
        "INSERT INTO permit_parcels (parcel_id, address) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING id",
        (gen_pid, addr_str),
    ).fetchone()
    if row:
        return row["id"]
    existing = conn.execute(
        "SELECT id FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s)",
        (gen_pid,),
    ).fetchone()
    return existing["id"] if existing else None


def file_permit_surveys(conn: Conn, permit: dict, username: str) -> int:
    """Add survey and as-built documents already on a permit to its parcel's record."""
    docs = conn.execute(
        "SELECT doc_category, title, filename, content_type, size_bytes, object_key FROM permit_documents d "
        "WHERE permit_id = %s AND NOT is_superseded "
        "AND (doc_category ILIKE '%%survey%%' OR LOWER(TRIM(doc_category)) IN ('as-built', 'as_built', 'as-built drawing')) "
        "AND NOT EXISTS (SELECT 1 FROM property_surveys s WHERE s.object_key = d.object_key) ORDER BY id",
        (permit["id"],),
    ).fetchall()
    prop_id = find_or_create_parcel_for_permit(conn, permit, allow_create=True) if docs else None
    if prop_id is None:
        return 0
    for row in docs:
        cat = row["doc_category"]
        title = row["title"]
        filename = row["filename"]
        ctype = row["content_type"]
        size = row["size_bytes"]
        key = row["object_key"]
        conn.execute(
            "INSERT INTO property_surveys "
            "(property_id, permit_id, survey_type, surveyor_name, filename, content_type, size_bytes, object_key, notes, uploaded_by) "
            "VALUES (%s, %s, %s, '', %s, %s, %s, %s, %s, %s)",
            (
                prop_id, permit["id"], "boundary" if "survey" in cat.lower() else "as_built",
                filename, ctype, size, key, title, username,
            ),
        )
    return len(docs)


_VALID_SURVEY_TYPES = ("boundary", "topographic", "as_built", "wetland_shoreland", "other")


@router.get("/surveys/lookup")
def lookup_property_surveys(
    parcel_id: Annotated[str, Query(max_length=500)] = "",
    address: Annotated[str, Query(max_length=500)] = "",
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    pid = parcel_id.strip()
    addr = address.strip()
    if not pid and not addr:
        return {"count": 0, "latest": None}
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn:
        clauses = []
        params: list = []
        if pid:
            clauses.append("LOWER(pp.parcel_id) = LOWER(%s)")
            params.append(pid)
        if addr:
            clauses.append("LOWER(pp.address) = LOWER(%s)")
            params.append(addr)
        params += [is_mgr, user["id"]]
        rows = conn.execute(
            "SELECT ps.id, ps.survey_type, ps.survey_date, ps.surveyor_name, ps.filename, "
            "       ps.created_at, p.permit_number "
            "FROM property_surveys ps "
            "JOIN permit_parcels pp ON pp.id = ps.property_id "
            "LEFT JOIN permits p ON p.id = ps.permit_id "
            f"WHERE ({' OR '.join(clauses)}) AND (%s OR {_THEIR_SURVEY}) "
            f"ORDER BY COALESCE(ps.survey_date, (ps.created_at AT TIME ZONE {CITY_TIMEZONE_SQL})::date) DESC, ps.id DESC",
            params,
        ).fetchall()
    if not rows:
        return {"count": 0, "latest": None}
    top = rows[0]
    tz = city_timezone()
    yr = top["survey_date"].year if top["survey_date"] else (top["created_at"].astimezone(tz).year if top["created_at"] else None)
    return {
        "count": len(rows),
        "latest": {
            "id": top["id"],
            "survey_type": top["survey_type"],
            "survey_date": top["survey_date"].isoformat() if top["survey_date"] else None,
            "year": yr,
            "surveyor_name": top["surveyor_name"] or "",
            "filename": top["filename"] or "",
            "permit_number": top["permit_number"] or "",
        },
    }


@router.post("/parcels/{parcel_db_id}/surveys", status_code=201)
async def upload_historical_survey(
    parcel_db_id: int,
    file: UploadFile = File(...),
    survey_type: str = Form("boundary", max_length=64),
    survey_date: str = Form("", max_length=32),
    surveyor_name: str = Form("", max_length=200),
    notes: str = Form("", max_length=2000),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Uploading parcel surveys")
    stype = survey_type.strip().lower()
    if stype not in _VALID_SURVEY_TYPES:
        stype = "other"
    parsed_date = parse_optional_date(survey_date, "Survey date must be YYYY-MM-DD", field="survey_date")
    if parsed_date and parsed_date > city_today():
        raise field_error("The survey date cannot be in the future.", "survey_date")
    raw = await read_upload(file, PERMIT_DOCUMENT)

    def _store_survey() -> dict:
        with pool.connection() as conn:
            exists = conn.execute("SELECT id FROM permit_parcels WHERE id = %s", (parcel_db_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Parcel not found")
        orig_name = _SAFE_FILENAME_RE.sub("_", os.path.basename(file.filename or "survey.pdf")) or "survey.pdf"
        ctype = validate_document_upload(orig_name, raw, kind=PERMIT_DOCUMENT)
        obj_key = tenant_object_key(f"surveys/{parcel_db_id}/{uuid.uuid4().hex}_{orig_name}")
        with (
            staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype),
            pool.connection() as conn,
        ):
            # The parcel may have been deleted while the file was being stored.
            if not conn.execute("SELECT 1 FROM permit_parcels WHERE id = %s FOR KEY SHARE", (parcel_db_id,)).fetchone():
                raise HTTPException(status_code=404, detail="Parcel not found")
            row = returned_row(conn.execute(
                "INSERT INTO property_surveys "
                "(property_id, permit_id, survey_type, survey_date, surveyor_name, filename, content_type, size_bytes, object_key, notes, uploaded_by) "
                "VALUES (%s, NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "RETURNING id, property_id, permit_id, survey_type, survey_date, surveyor_name, filename, notes, uploaded_by, created_at",
                (parcel_db_id, stype, parsed_date, surveyor_name.strip(), orig_name, ctype, len(raw), obj_key, notes.strip(), user["username"]),
            ))
            record_audit(
                user["username"],
                "permits.survey_uploaded",
                "property_surveys",
                str(row["id"]),
                f"Uploaded {stype} survey {orig_name} for parcel #{parcel_db_id}",
                conn=conn,
            )
        return {
            "id": row["id"],
            "property_id": row["property_id"],
            "permit_id": row["permit_id"],
            "permit_number": "",
            "survey_type": row["survey_type"],
            "survey_date": row["survey_date"].isoformat() if row["survey_date"] else None,
            "surveyor_name": row["surveyor_name"] or "",
            "filename": row["filename"] or "",
            "notes": row["notes"] or "",
            "uploaded_by": row["uploaded_by"] or "",
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        }

    return await run_in_threadpool(_store_survey)


@router.delete("/surveys/{survey_id}")
def delete_property_survey(survey_id: int, user: dict = Depends(require_permission("permits.manage"))):
    """Take a survey off a property. A permit that has the same file as a document keeps it."""
    require_not_demo_mode("Deleting parcel surveys")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("DELETE FROM property_surveys WHERE id = %s RETURNING filename, object_key", (survey_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Survey not found")
        ask_to_delete(f"the survey {row['filename']}")  # a no, or no answer yet, takes the delete back
        record_audit(user["username"], "permits.survey_deleted", "property_surveys", str(survey_id), f"Deleted survey {row['filename']}", conn=conn)
    remove_unused_files([row["object_key"]])
    return {"deleted": True, "id": survey_id}


@router.get("/surveys/{survey_id}/download")
def download_property_survey(
    survey_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            f"SELECT ps.filename, ps.content_type, ps.object_key, {_THEIR_SURVEY} AS is_theirs "
            "FROM property_surveys ps JOIN permit_parcels pp ON pp.id = ps.property_id WHERE ps.id = %s",
            (user["id"], survey_id),
        ).fetchone()
        if not row or not row["object_key"]:
            raise HTTPException(status_code=404, detail="Survey file not found")
        if not row["is_theirs"] and not has_permission(user, "permits.manage"):
            raise HTTPException(status_code=403, detail="Access denied")
    return send_private_file(
        row["object_key"], row["filename"], row["content_type"], unnamed="survey.pdf", missing="Survey file not found in storage",
    )
