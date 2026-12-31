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

"""The routes for triage of a stored PDF, its exemption, and a person's review of it."""
from __future__ import annotations

from typing import get_args
from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..db.rows import returned_row
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..db import pool
from ..values.field_errors import field_error
from ..pdf.access import require_document_staff
from . import exemptions
from .status import require_source_permission
from .stored_audit import check_stored_document
from .stored_source import current_source, stored_source_key, validate_source_type
from .answers import WebVersionSummaryOut, HumanReviewSavedOut, PdfTriageOut
from .values import TriageStatus

router = APIRouter(prefix="/api/pdf", tags=["pdf"])

_VALID_TRIAGE_STATUSES = get_args(TriageStatus)


class TriageUpdateIn(BaseModel):
    triage_status: str = Field(..., max_length=32)
    exempt_reason: str = Field("", max_length=500)
    source_sha256: str = Field("", max_length=128)  # ignored: the server hashes the stored file
    exemption_type: str = Field("", max_length=32)
    document_date: str = Field("", max_length=10)
    conditions: dict[str, bool] = Field(default_factory=dict, max_length=10)


@router.put("/triage/{source_type}/{source_id}", response_model=PdfTriageOut, response_model_exclude_unset=True)
def upsert_pdf_triage(
    source_type: str,
    source_id: int,
    body: TriageUpdateIn,
    user: dict = Depends(require_document_staff),
):
    require_not_demo_mode("Updating PDF triage status")
    st = validate_source_type(source_type)
    require_source_permission(user, st)
    triage_status = (body.triage_status or "").strip().lower()
    if triage_status not in _VALID_TRIAGE_STATUSES:
        raise HTTPException(status_code=400, detail="Unsupported triage status")
    reason = (body.exempt_reason or "").strip()
    if triage_status == "archived_exempt" and len(reason) < 8:
        raise field_error("Give a reason of at least 8 characters.", "exempt_reason")
    confirmed: dict[str, bool] = {}
    exemption_type, document_date, source_hash = "", None, ""
    if triage_status != "archived_exempt":
        reason = ""
    else:
        exemption_type = body.exemption_type.strip().lower()
        with pool.connection() as conn:
            document_date, confirmed = exemptions.checked(
                conn, st, source_id, exemption_type, body.document_date, body.conditions)
        _, source_hash = current_source(st, source_id)
    with pool.connection() as conn:
        if not stored_source_key(conn, st, source_id, lock=True):
            raise HTTPException(status_code=404, detail="There is no stored PDF for this document")
        row = returned_row(conn.execute(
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
            (st, source_id, triage_status, reason, source_hash, user["username"],
             exemption_type, document_date, Jsonb(confirmed)),
        ))
        record_audit(
            user["username"],
            "pdf.triage_update",
            st,
            str(source_id),
            f"Set PDF triage status for {st} #{source_id} to {triage_status}" + (f" ({reason[:120]})" if reason else ""),
            conn=conn,
        )
    return {
        "source_type": row["source_type"],
        "source_id": row["source_id"],
        "triage_status": row["triage_status"],
        "exempt_reason": row["exempt_reason"],
        "source_sha256": row["source_sha256"],
        "updated_by": row["updated_by"],
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "exemption_type": exemption_type,
        "document_date": document_date.isoformat() if document_date else "",
        "conditions": confirmed,
    }


class HumanReviewIn(BaseModel):
    note: str = Field("", max_length=500)


@router.post(
    "/reviews/{source_type}/{source_id}", response_model=HumanReviewSavedOut, response_model_exclude_unset=True,
)
def record_human_review(
    source_type: str,
    source_id: int,
    body: HumanReviewIn,
    user: dict = Depends(require_document_staff),
):
    """A named person's review of the file stored now. Kept apart from the automatic result."""
    require_not_demo_mode("Recording a document review")
    st = validate_source_type(source_type)
    require_source_permission(user, st)
    note = body.note.strip()
    if not note:
        raise field_error("Say what you checked and how.", "note")
    report, digest = check_stored_document(st, source_id)
    failed = [c["label"] for c in report["checks"] if c["status"] == "fail"]
    if failed or not digest:
        raise HTTPException(
            status_code=409,
            detail=f"This file still fails automatic checks, so it cannot be marked reviewed. Fix these first: {', '.join(failed)}.",
        )
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO pdf_human_reviews (source_type, source_id, source_sha256, reviewed_by, note) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (source_type, source_id) DO UPDATE SET "
            "source_sha256 = EXCLUDED.source_sha256, reviewed_by = EXCLUDED.reviewed_by, "
            "note = EXCLUDED.note, reviewed_at = now()",
            (st, source_id, digest, user["username"], note),
        )
        record_audit(user["username"], "pdf.human_review", st, str(source_id), f"Reviewed {st} #{source_id} for accessibility: {note[:200]}", conn=conn)
    return {"source_type": st, "source_id": source_id, "reviewed_by": user["username"]}


@router.delete(
    "/reviews/{source_type}/{source_id}", response_model=WebVersionSummaryOut, response_model_exclude_unset=True,
)
def remove_human_review(source_type: str, source_id: int, user: dict = Depends(require_document_staff)):
    """Undo a recorded review."""
    require_not_demo_mode("Removing a document review")
    st = validate_source_type(source_type)
    require_source_permission(user, st)
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM pdf_human_reviews WHERE source_type = %s AND source_id = %s RETURNING reviewed_by, note", (st, source_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="No review is recorded for this document")
        record_audit(
            user["username"], "pdf.human_review_removed", st, str(source_id),
            f"Removed the review of {st} #{source_id} by {row['reviewed_by']} ({row['note'][:120]})",
            conn=conn,
        )
    return {"deleted": True, "source_type": st, "source_id": source_id}
