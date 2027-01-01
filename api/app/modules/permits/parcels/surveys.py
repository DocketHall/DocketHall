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

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile

from ....refusals import NotAllowed, NotFound
from ....values.dates import parse_optional_date
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....values.civic_time import city_timezone, city_today
from ....db import pool
from ....saving.ask_first import ask_to_delete
from ....values.field_errors import field_error
from ....registry.file_use import remove_unused_files
from ....db.rows import Conn
from ....storage import (
    PERMIT_DOCUMENT,
    document_bucket,
    document_storage,
    read_upload,
    staged_object,
    validate_document_upload,
)
from ....tenancy import tenant_object_key
from ..documents.file_downloads import send_private_file
from . import queries
from .property_links import find_or_create_parcel_for_permit
from ....answers import DeletedOut
from ..staff_answers import PermitSurveyOut, SurveyLookupOut

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()

def surveys_of_property(conn: Conn, permit_id: int) -> int:
    """How many surveys confirming the property of this permit opens to its applicant."""
    return queries.count_surveys_at_permit(conn, permit_id)


def file_permit_surveys(conn: Conn, permit: dict, username: str) -> int:
    """Add survey and as-built documents already on a permit to its parcel's record."""
    docs = queries.unfiled_survey_documents(conn, permit["id"])
    prop_id = find_or_create_parcel_for_permit(conn, permit, allow_create=True) if docs else None
    if prop_id is None:
        return 0
    for row in docs:
        queries.insert_survey(conn, {
            "property_id": prop_id,
            "permit_id": permit["id"],
            "survey_type": "boundary" if "survey" in row["doc_category"].lower() else "as_built",
            "surveyor_name": "",
            "filename": row["filename"],
            "content_type": row["content_type"],
            "size_bytes": row["size_bytes"],
            "object_key": row["object_key"],
            "notes": row["title"],
            "uploaded_by": username,
        })
    return len(docs)


_VALID_SURVEY_TYPES = ("boundary", "topographic", "as_built", "wetland_shoreland", "other")


@router.get("/surveys/lookup", response_model=SurveyLookupOut, response_model_exclude_unset=True)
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
        rows = queries.visible_surveys(conn, pid, addr, user["id"], sees_all=is_mgr)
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


@router.post(
    "/parcels/{parcel_db_id}/surveys", status_code=201,
    response_model=PermitSurveyOut, response_model_exclude_unset=True,
)
def upload_historical_survey(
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
    raw = read_upload(file, PERMIT_DOCUMENT)

    def _store_survey() -> dict:
        with pool.connection() as conn:
            if not queries.parcel_exists(conn, parcel_db_id):
                raise NotFound("Parcel not found")
        orig_name = _SAFE_FILENAME_RE.sub("_", os.path.basename(file.filename or "survey.pdf")) or "survey.pdf"
        ctype = validate_document_upload(orig_name, raw, kind=PERMIT_DOCUMENT)
        obj_key = tenant_object_key(f"surveys/{parcel_db_id}/{uuid.uuid4().hex}_{orig_name}")
        with (
            staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype),
            pool.connection() as conn,
        ):
            # The parcel may have been deleted while the file was being stored.
            if not queries.lock_parcel_against_deletion(conn, parcel_db_id):
                raise NotFound("Parcel not found")
            row = queries.insert_survey(conn, {
                "property_id": parcel_db_id,
                "permit_id": None,
                "survey_type": stype,
                "survey_date": parsed_date,
                "surveyor_name": surveyor_name.strip(),
                "filename": orig_name,
                "content_type": ctype,
                "size_bytes": len(raw),
                "object_key": obj_key,
                "notes": notes.strip(),
                "uploaded_by": user["username"],
            })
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

    return _store_survey()


@router.delete("/surveys/{survey_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_property_survey(survey_id: int, user: dict = Depends(require_permission("permits.manage"))):
    """Take a survey off a property. A permit that has the same file as a document keeps it."""
    require_not_demo_mode("Deleting parcel surveys")
    with pool.connection() as conn, conn.transaction():
        row = queries.delete_survey(conn, survey_id)
        if not row:
            raise NotFound("Survey not found")
        ask_to_delete(f"the survey {row['filename']}")  # a no, or no answer yet, takes the delete back
        record_audit(user["username"], "permits.survey_deleted", "property_surveys", str(survey_id), f"Deleted survey {row['filename']}", conn=conn)
    remove_unused_files([row["object_key"]])
    return {"deleted": True, "id": survey_id}


@router.get("/surveys/{survey_id}/download", response_class=Response)
def download_property_survey(
    survey_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        row = queries.survey_to_download(conn, survey_id, user["id"])
        if not row or not row["object_key"]:
            raise NotFound("Survey file not found")
        if not row["is_theirs"] and not has_permission(user, "permits.manage"):
            raise NotAllowed("Access denied")
    return send_private_file(
        row["object_key"], row["filename"], row["content_type"], unnamed="survey.pdf", missing="Survey file not found in storage",
    )
