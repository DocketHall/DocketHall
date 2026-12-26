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

"""Storing a contractor's uploaded document, for staff and for the contractor."""
import io
import os
import re
import uuid

from fastapi import HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from psycopg import sql

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...civic_time import city_today
from ...db import pool
from ...env import settings as env_settings
from ...rows import Conn, Row, returned_row
from ...storage import document_bucket, document_storage, staged_object, validate_document_upload
from ...tenancy import tenant_object_key
from .contractors import _CONTRACTOR_COLS, attach_contractor_documents, row_to_contractor, sync_contractor_active_coi

MAX_PERMIT_DOC_BYTES = env_settings.max_permit_doc_bytes
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

def _lock_contractor_for_upload(conn: Conn, contractor_id: int, *, max_docs: int | None, reject_suspended: bool) -> None:
    """Lock the registration and check again that it may take another document."""
    locked = conn.execute(
        "SELECT status FROM contractor_licenses WHERE id = %s FOR UPDATE",
        (contractor_id,),
    ).fetchone()
    if not locked:
        raise HTTPException(status_code=404, detail="Contractor license not found")
    locked_status = (locked["status"] or "").strip().lower()
    if reject_suspended and locked_status in ("revoked", "suspended"):
        raise HTTPException(
            status_code=403,
            detail=f"Your contractor registration is {locked_status} and cannot be updated online; please contact City Hall for reinstatement.",
        )
    if max_docs is not None:
        doc_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM contractor_documents WHERE contractor_id = %s",
            (contractor_id,),
        ))[0]
        if doc_cnt >= max_docs:
            raise HTTPException(
                status_code=400,
                detail=f"Maximum of {max_docs} uploaded documents per contractor reached",
            )


def _next_round(conn: Conn, contractor_id: int, doc_category: str) -> int:
    max_round = returned_row(conn.execute(
        "SELECT COALESCE(MAX(revision_round), 0) FROM contractor_documents WHERE contractor_id = %s AND doc_category = %s",
        (contractor_id, doc_category),
    ))[0]
    return int(max_round or 0) + 1


def _contractor_after_upload(conn: Conn, contractor_id: int, *, set_pending_status: bool) -> Row | None:
    if set_pending_status:
        return conn.execute(
            sql.SQL(
                "UPDATE contractor_licenses SET status = 'pending', updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
    return conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
        (contractor_id,),
    ).fetchone()


async def store_contractor_document(
    contractor_id: int,
    file: UploadFile,
    doc_category: str,
    supersede_existing: bool,
    user: dict,
    *,
    max_docs: int | None = None,
    set_pending_status: bool = False,
    reject_suspended: bool = False,
) -> dict:
    require_not_demo_mode("Uploading contractor documents")
    data = await file.read(MAX_PERMIT_DOC_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_PERMIT_DOC_BYTES:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_PERMIT_DOC_BYTES // (1024 * 1024)} MB limit")
    orig_name = os.path.basename(file.filename or "coi.pdf")
    safe_name = _SAFE_FILENAME_RE.sub("_", orig_name) or "coi.pdf"
    ctype = await run_in_threadpool(validate_document_upload, orig_name, data)
    obj_key = tenant_object_key(f"contractors/{contractor_id}/{uuid.uuid4().hex[:12]}_{safe_name}")

    def _persist() -> dict:
        with pool.connection() as conn:
            # harmless: the locked check below refuses an unknown registration with the same answer
            exists = conn.execute("SELECT id FROM contractor_licenses WHERE id = %s", (contractor_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Contractor license not found")

        client = document_storage()
        with (
            staged_object(client, document_bucket(), obj_key, io.BytesIO(data), length=len(data), content_type=ctype),
            pool.connection() as conn,
            conn.transaction(),
        ):
            _lock_contractor_for_upload(conn, contractor_id, max_docs=max_docs, reject_suspended=reject_suspended)
            next_round = _next_round(conn, contractor_id, doc_category)
            if supersede_existing:
                conn.execute(
                    "UPDATE contractor_documents SET is_superseded = TRUE "
                    "WHERE contractor_id = %s AND doc_category = %s AND COALESCE(is_superseded, FALSE) = FALSE",
                    (contractor_id, doc_category),
                )
            conn.execute(
                "INSERT INTO contractor_documents "
                "(contractor_id, doc_category, title, filename, content_type, size_bytes, object_key, uploaded_by, revision_round, is_superseded) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE)",
                (contractor_id, doc_category, orig_name, orig_name, ctype, len(data), obj_key, user["username"], next_round),
            )
            sync_contractor_active_coi(conn, contractor_id)
            row = _contractor_after_upload(conn, contractor_id, set_pending_status=set_pending_status)
            c = row_to_contractor(row, city_today(conn))
            attach_contractor_documents(conn, [c])
            record_audit(user["username"], "permits.contractor_coi_upload", "contractor_licenses", str(contractor_id), f"Contractor #{contractor_id}: {orig_name} (v{next_round})", conn=conn)
        return c

    return await run_in_threadpool(_persist)
