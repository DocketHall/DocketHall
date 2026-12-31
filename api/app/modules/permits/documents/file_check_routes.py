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

"""What a screen reader would have trouble with in a stored permit, survey or contractor file.

Staff are warned. No upload is refused for it.
"""
from fastapi import APIRouter, Depends, HTTPException

from ....auth.sessions import require_permission
from ....db import pool
from ....pdf_accessibility.file_problems import stored_file_problems
from .. import queries
from ..licensing_staff import require_licensing_staff
from ....pdf.answers import FileProblemsOut

router = APIRouter()


@router.get(
    "/{permit_id}/documents/{doc_id}/accessibility",
    response_model=FileProblemsOut, response_model_exclude_unset=True,
)
def check_permit_document(permit_id: int, doc_id: int, _: dict = Depends(require_permission("permits.manage"))):
    """What a screen reader would have trouble with. Staff are warned; no upload is refused for it."""
    with pool.connection() as conn:
        row = queries.permit_document(conn, permit_id, doc_id)
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    return stored_file_problems(row["object_key"], row["filename"])


@router.get(
    "/surveys/{survey_id}/accessibility",
    response_model=FileProblemsOut, response_model_exclude_unset=True,
)
def check_property_survey(survey_id: int, _: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        row = conn.execute("SELECT filename, object_key FROM property_surveys WHERE id = %s", (survey_id,)).fetchone()
    if not row or not row["object_key"]:
        raise HTTPException(status_code=404, detail="Survey file not found")
    return stored_file_problems(row["object_key"], row["filename"])


@router.get(
    "/contractors/{contractor_id}/documents/{doc_id}/accessibility",
    response_model=FileProblemsOut, response_model_exclude_unset=True,
)
def check_contractor_document(contractor_id: int, doc_id: int, _: dict = Depends(require_licensing_staff)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT filename, object_key FROM contractor_documents WHERE id = %s AND contractor_id = %s",
            (doc_id, contractor_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    return stored_file_problems(row["object_key"], row["filename"])
