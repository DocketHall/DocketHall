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

"""Contracts, Resolutions & Document Repository module."""
from datetime import date, timedelta
import hashlib
import io
import logging
import re
import secrets
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response
from psycopg import sql
from pydantic import BaseModel, Field, field_validator

from .rows import Conn, Cursor, Row, returned_row
from .env import settings as env_settings
from .audit import record_audit
from .blog_utils import validate_email_field
from .pdf.check import _TENANT_CHECK_LIMITER, check_office_compliance, check_pdf_compliance
from .auth.roles import has_permission
from .auth.config import require_not_demo_mode
from .auth.sessions import require_permission
from .civic_time import CITY_TIMEZONE_SQL, city_today
from .db import pool
from .record_queries import insert_record, number_record
from .registry import require_public_card_enabled
from .storage import (
    ALLOWED_RECORDS_DOCUMENT_EXTS,
    document_bucket,
    document_storage,
    get_object_or_404,
    read_object_limited,
    remove_storage_objects,
    safe_inline_media_type,
    staged_object,
    validate_document_upload,
)
from .tenancy import tenant_object_key

logger = logging.getLogger(__name__)
from .subscriptions import notify_topic_subscribers
from .notification_items import snippet
from .locks import AdvisoryLock
from .pdf_accessibility.companions import enforce_document_upload_policy, public_file_states, web_only_url
from .sla import get_sla_target_days
from . import mail, tenancy
from .pdf import check as pdf_check
from .pdf_accessibility import companions as pdf_companions
from .paging import cut_page
from . import migrations
from .records_models import RecordOut, RecordsRequestReceiptOut, RecordsRequestStatusOut

MAX_REPO_FILE_BYTES = env_settings.max_repo_file_bytes
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
RECORD_STATUSES = ("active", "pending", "expired", "archived", "superseded")

SCHEMA = """
CREATE TABLE IF NOT EXISTS repository_documents (
    id                  BIGSERIAL PRIMARY KEY,
    doc_number          TEXT NOT NULL DEFAULT '',
    category            TEXT NOT NULL DEFAULT 'Resolution',
    title               TEXT NOT NULL,
    counterparty        TEXT NOT NULL DEFAULT '',
    effective_date      TEXT NOT NULL DEFAULT '',
    expiration_date     TEXT NOT NULL DEFAULT '',
    renewal_notice_days INTEGER NOT NULL DEFAULT 30,
    status              TEXT NOT NULL DEFAULT 'active',
    tags                TEXT NOT NULL DEFAULT '',
    notes               TEXT NOT NULL DEFAULT '',
    is_public           BOOLEAN NOT NULL DEFAULT FALSE,
    auto_unpublish_on_expire BOOLEAN NOT NULL DEFAULT FALSE,
    created_by          TEXT NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE repository_documents ADD COLUMN IF NOT EXISTS auto_unpublish_on_expire BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS repo_docs_cat_idx ON repository_documents(category, status, id DESC);
CREATE TABLE IF NOT EXISTS repository_files (
    id           BIGSERIAL PRIMARY KEY,
    document_id  BIGINT NOT NULL REFERENCES repository_documents(id) ON DELETE CASCADE,
    title        TEXT NOT NULL DEFAULT '',
    filename     TEXT NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes   BIGINT NOT NULL DEFAULT 0,
    sha256       TEXT NOT NULL DEFAULT '',
    object_key   TEXT NOT NULL,
    uploaded_by  TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS repo_files_doc_idx ON repository_files(document_id, id);
CREATE TABLE IF NOT EXISTS public_records_requests (
    id              BIGSERIAL PRIMARY KEY,
    request_number  TEXT NOT NULL UNIQUE,
    requester_name  TEXT NOT NULL,
    requester_email TEXT NOT NULL DEFAULT '',
    requester_phone TEXT NOT NULL DEFAULT '',
    subject         TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    department      TEXT NOT NULL DEFAULT 'City Clerk',
    status          TEXT NOT NULL DEFAULT 'submitted',
    due_date        TEXT NOT NULL DEFAULT '',
    assigned_to     TEXT NOT NULL DEFAULT '',
    fee_estimate    TEXT NOT NULL DEFAULT '',
    response_notes  TEXT NOT NULL DEFAULT '',
    fulfillment_object_key TEXT NOT NULL DEFAULT '',
    fulfillment_filename   TEXT NOT NULL DEFAULT '',
    fulfilled_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE public_records_requests ADD COLUMN IF NOT EXISTS fulfillment_object_key TEXT NOT NULL DEFAULT '';
ALTER TABLE public_records_requests ADD COLUMN IF NOT EXISTS fulfillment_filename TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS prr_status_idx ON public_records_requests(status, id DESC);
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.RECORDS_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)


router = APIRouter(prefix="/api/records", tags=["records"])


class RecordCreateIn(BaseModel):
    doc_number: str = Field(default="", max_length=120)
    category: str = Field(default="Resolution", max_length=120)
    title: str = Field(..., max_length=300)
    counterparty: str = Field(default="", max_length=300)
    effective_date: str = Field(default="", max_length=64)
    expiration_date: str = Field(default="", max_length=64)
    renewal_notice_days: int = Field(default=30, ge=0, le=3650)
    status: str = Field(default="active", max_length=32)
    tags: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=20000)
    is_public: bool = False
    auto_unpublish_on_expire: bool = False


class RecordPatchIn(BaseModel):
    doc_number: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=120)
    title: str | None = Field(default=None, max_length=300)
    counterparty: str | None = Field(default=None, max_length=300)
    effective_date: str | None = Field(default=None, max_length=64)
    expiration_date: str | None = Field(default=None, max_length=64)
    renewal_notice_days: int | None = Field(default=None, ge=0, le=3650)
    status: str | None = Field(default=None, max_length=32)
    tags: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=20000)
    is_public: bool | None = None
    auto_unpublish_on_expire: bool | None = None


_COLS = (
    "id, doc_number, category, title, counterparty, effective_date, expiration_date, "
    "renewal_notice_days, status, tags, notes, is_public, created_by, created_at, updated_at, "
    "auto_unpublish_on_expire"
)


def _hydrate_records(conn: Conn, rows: list[Row], *, include_internal: bool = True) -> list[dict]:
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    f_rows = conn.execute(
        "SELECT id, document_id, title, filename, content_type, size_bytes, uploaded_by, created_at "
        "FROM repository_files WHERE document_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    files_by_doc: dict[int, list[dict]] = {}
    for f in f_rows:
        files_by_doc.setdefault(f["document_id"], []).append({
            "id": f["id"],
            "document_id": f["document_id"],
            "title": f["title"],
            "filename": f["filename"],
            "content_type": f["content_type"],
            "size_bytes": f["size_bytes"],
            "uploaded_by": f["uploaded_by"] if include_internal else "",
            "created_at": f["created_at"].isoformat() if f["created_at"] else None,
        })

    today = city_today(conn)
    out = []
    for r in rows:
        exp_str = (r["expiration_date"] or "").strip()
        notice_days = int(r["renewal_notice_days"]) if r["renewal_notice_days"] is not None else 30
        expiry_flag = ""
        if exp_str and r["status"] in ("active", "pending"):
            try:
                exp_d = date.fromisoformat(exp_str)
                if exp_d < today:
                    expiry_flag = "expired"
                elif exp_d <= today + timedelta(days=notice_days):
                    expiry_flag = "expiring_soon"
            except (ValueError, OverflowError):
                logger.warning("Records notification or storage cleanup failed", exc_info=True)
        out.append({
            "id": r["id"],
            "doc_number": r["doc_number"],
            "category": r["category"],
            "title": r["title"],
            "counterparty": r["counterparty"],
            "effective_date": r["effective_date"],
            "expiration_date": exp_str,
            "renewal_notice_days": notice_days,
            "status": r["status"],
            "tags": r["tags"],
            "notes": r["notes"] if include_internal else "",
            "is_public": bool(r["is_public"]),
            "auto_unpublish_on_expire": bool(r["auto_unpublish_on_expire"]),
            "created_by": r["created_by"] if include_internal else "",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            "expiry_flag": expiry_flag,
            "files": files_by_doc.get(r["id"], []),
        })
    return out


def _get_record_or_404(conn: Conn, doc_id: int, *, include_internal: bool = True) -> dict:
    row = conn.execute(
        sql.SQL("SELECT {} FROM repository_documents WHERE id = %s").format(sql.SQL(_COLS)),
        (doc_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Repository record not found")
    return _hydrate_records(conn, [row], include_internal=include_internal)[0]


def _validate_optional_iso_date(val: str | None, field_name: str) -> str:
    clean = (val or "").strip()
    if not clean:
        return ""
    try:
        date.fromisoformat(clean)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} (expected YYYY-MM-DD)") from exc
    return clean


def _is_publicly_visible(rec: dict, today: date | None = None) -> bool:
    if not rec.get("is_public"):
        return False
    if rec.get("auto_unpublish_on_expire") and rec.get("expiration_date"):
        try:
            exp_d = date.fromisoformat(rec["expiration_date"])
            if exp_d < (today or city_today()):
                return False
        except ValueError:
            logger.warning("Malformed expiration_date on auto-unpublishing record; failing closed")
            return False
    return True


# ------------------------------------------------------------------ public endpoints
@router.get("/public", dependencies=[Depends(require_public_card_enabled("records"))], response_model=list[RecordOut], response_model_exclude_unset=True)
def list_public_records(
    response: Response,
    q: str = Query("", max_length=120),
    category: str = Query("", max_length=64),
    year: str = Query("", max_length=16),
    limit: int = 200,
    offset: int = 0,
):
    safe_limit = max(1, min(int(limit), 500))
    safe_offset = max(0, int(offset))
    clauses = [sql.SQL("is_public = TRUE")]
    params: list = []
    if category.strip():
        clauses.append(sql.SQL("category = %s"))
        params.append(category.strip())
    if year.strip():
        yr_like = f"{year.strip()}%"
        clauses.append(
            sql.SQL("(effective_date LIKE %s OR (effective_date = '' AND to_char(created_at AT TIME ZONE " + CITY_TIMEZONE_SQL + ", 'YYYY-MM-DD') LIKE %s))")
        )
        params.extend([yr_like, yr_like])
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            sql.SQL(
                "(doc_number ILIKE %s OR title ILIKE %s OR counterparty ILIKE %s "
                "OR tags ILIKE %s)"
            )
        )
        params.extend([like, like, like, like])
    today = city_today()
    clauses.append(
        sql.SQL("(NOT auto_unpublish_on_expire OR expiration_date = '' OR expiration_date >= %s)")
    )
    params.append(today.isoformat())
    where_sql = sql.SQL(" AND ").join(clauses)
    params.extend([safe_limit + 1, safe_offset])
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM repository_documents WHERE {} ORDER BY effective_date DESC, id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_COLS), where_sql),
            params,
        ).fetchall()
        rows = cut_page(response, rows, safe_limit, safe_offset)
        items = _hydrate_records(conn, rows, include_internal=False)

        states = public_file_states(conn, "record", [f["id"] for x in items for f in x.get("files") or []])
        for item in items:
            for f in item.get("files") or []:
                f.update(states.get(f["id"], {}))
    return [x for x in items if _is_publicly_visible(x, today)]


@router.get("/public/files/{file_id}/download", dependencies=[Depends(require_public_card_enabled("records"))])
def download_public_file(file_id: int):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT f.filename, f.content_type, f.object_key, d.is_public, d.auto_unpublish_on_expire, d.expiration_date "
            "FROM repository_files f JOIN repository_documents d ON d.id = f.document_id "
            "WHERE f.id = %s AND d.is_public = TRUE",
            (file_id,),
        ).fetchone()
        if not row or not _is_publicly_visible(
            {"is_public": bool(row["is_public"]), "auto_unpublish_on_expire": bool(row["auto_unpublish_on_expire"]), "expiration_date": row["expiration_date"] or ""},
            city_today(conn),
        ):
            raise HTTPException(status_code=404, detail="File not found")

        page = web_only_url(conn, "record", file_id)
    if page:
        # The PDF has been retired in favour of a web page; staff still have it, and it is given on request
        return RedirectResponse(page, status_code=303, headers={"Cache-Control": "no-store"})
    obj = get_object_or_404(document_bucket(), row["object_key"], detail="File not found")
    try:
        data = read_object_limited(obj, MAX_REPO_FILE_BYTES, detail="File exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()
    safe_fn = _SAFE_FILENAME_RE.sub("_", row["filename"] or "document").strip("._") or "document"
    media_type, disp = safe_inline_media_type(data, row["content_type"])
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=300",
        },
    )


# ------------------------------------------------------------------ FOIA / Public Data Requests

FOIA_STATUSES = ("submitted", "in_review", "ready", "fulfilled", "denied")


class FoiaRequestIn(BaseModel):
    requester_name: str = Field(..., max_length=200)
    requester_email: str = Field(default="", max_length=254)
    requester_phone: str = Field(default="", max_length=40)
    subject: str = Field(..., max_length=300)
    description: str = Field(default="", max_length=5000)
    department: str = Field(default="City Clerk", max_length=120)

    _validate_email = field_validator("requester_email")(validate_email_field)


class FoiaRequestPatch(BaseModel):
    status: str | None = Field(default=None, max_length=32)
    assigned_to: str | None = Field(default=None, max_length=120)
    due_date: str | None = Field(default=None, max_length=64)
    fee_estimate: str | None = Field(default=None, max_length=120)
    response_notes: str | None = Field(default=None, max_length=10000)


def _row_to_foia(r) -> dict:
    return {
        "id": r["id"],
        "request_number": r["request_number"],
        "requester_name": r["requester_name"],
        "requester_email": r["requester_email"],
        "requester_phone": r["requester_phone"],
        "subject": r["subject"],
        "description": r["description"],
        "department": r["department"],
        "status": r["status"],
        "due_date": r["due_date"],
        "assigned_to": r["assigned_to"],
        "fee_estimate": r["fee_estimate"],
        "response_notes": r["response_notes"],
        "fulfillment_filename": r["fulfillment_filename"] or "",
        "fulfilled_at": r["fulfilled_at"].isoformat() if r["fulfilled_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


_FOIA_COLS = (
    "id, request_number, requester_name, requester_email, requester_phone, "
    "subject, description, department, status, due_date, assigned_to, "
    "fee_estimate, response_notes, fulfillment_filename, fulfilled_at, created_at, updated_at"
)


@router.post("/requests/public", status_code=201, dependencies=[Depends(require_public_card_enabled("records"))], response_model=RecordsRequestReceiptOut, response_model_exclude_unset=True)
def submit_public_foia_request(body: FoiaRequestIn):
    name = body.requester_name.strip()
    subj = body.subject.strip()
    if not name or not subj:
        raise HTTPException(status_code=400, detail="Your name and request subject are required")
    today = city_today()
    yr = today.year
    due = (today + timedelta(days=get_sla_target_days("foia_deadline", 10))).isoformat()
    tmp = f"PRR-{yr}-{uuid.uuid4().hex[:8].upper()}"
    with pool.connection() as conn, conn.transaction():
        row = returned_row(conn.execute(
            "INSERT INTO public_records_requests "
            "(request_number, requester_name, requester_email, requester_phone, subject, description, department, due_date) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (tmp, name, body.requester_email.strip(), body.requester_phone.strip(), subj, body.description.strip(), body.department.strip() or "City Clerk", due),
        ))
        final_num = f"PRR-{yr}-{row['id']:04d}-{secrets.token_hex(6).upper()}"
        full = returned_row(conn.execute(
            sql.SQL("UPDATE public_records_requests SET request_number = %s WHERE id = %s RETURNING {}").format(
                sql.SQL(_FOIA_COLS)
            ),
            (final_num, row["id"]),
        ))
        mail.send_notification_email(
            "records_foia",
            f"[DocketHall] New FOIA Request {full['request_number']}: {subj}",
            f"Requester: {name} ({body.requester_email.strip() or 'no email'})\nDue: {due}\n\n{body.description.strip()}",
            link_path="/app#records-repo/foia",
            conn=conn,
        )
    return {
        "request_number": full["request_number"],
        "subject": full["subject"],
        "status": full["status"],
        "due_date": full["due_date"],
        "created_at": full["created_at"].isoformat() if full["created_at"] else None,
    }


@router.get("/requests/public-lookup", dependencies=[Depends(require_public_card_enabled("records"))], response_model=RecordsRequestStatusOut, response_model_exclude_unset=True)
def lookup_public_foia_request(request_number: str = Query("", max_length=64)):
    num = request_number.strip().upper()
    if not num:
        raise HTTPException(status_code=400, detail="Request number is required")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT request_number, subject, department, status, due_date, fee_estimate, response_notes, fulfillment_filename, fulfilled_at, created_at "
            "FROM public_records_requests WHERE UPPER(request_number) = %s",
            (num,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Records request not found")
    return {
        "request_number": row["request_number"],
        "subject": row["subject"],
        "department": row["department"],
        "status": row["status"],
        "due_date": row["due_date"],
        "fee_estimate": row["fee_estimate"],
        "response_notes": row["response_notes"],
        "fulfillment_filename": row["fulfillment_filename"] or "",
        "fulfilled_at": row["fulfilled_at"].isoformat() if row["fulfilled_at"] else None,
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


def _email_foia_requester(row: Row, *, conn: Conn | None = None) -> None:
    """Tell the requester their request was answered (packet ready, fulfilled or denied)."""
    if not row["requester_email"] or "@" not in row["requester_email"]:
        return
    mail.send_direct_email(
        [row["requester_email"]],
        f"[DocketHall] Public Records Request {row['request_number']} — {row['status'].replace('_', ' ').title()}",
        f"Hello {row['requester_name']},\n\nYour public records request ({row['request_number']}: {row['subject']}) is now marked '{row['status']}'.\n\n{row['response_notes'] or ''}",
        link_path="/#records",
        conn=conn,
    )


@router.post("/requests/{req_id}/fulfillment-file")
async def upload_foia_fulfillment_file(
    req_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("records.manage")),
):
    require_not_demo_mode("Uploading FOIA fulfillment files")
    raw = await file.read(MAX_REPO_FILE_BYTES + 1)
    if not raw or len(raw) > MAX_REPO_FILE_BYTES:
        raise HTTPException(status_code=400, detail="File empty or too large")

    def _store_foia() -> dict:
        with pool.connection() as conn:
            cur = conn.execute(
                "SELECT fulfillment_object_key FROM public_records_requests WHERE id = %s",
                (req_id,),
            ).fetchone()
            if not cur:
                raise HTTPException(status_code=404, detail="Records request not found")
        orig_name = (file.filename or "fulfillment.pdf").strip() or "fulfillment.pdf"
        ctype = validate_document_upload(orig_name, raw, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS)
        safe_name = _SAFE_FILENAME_RE.sub("_", orig_name).strip("._") or "fulfillment"
        obj_key = tenant_object_key(f"foia/{req_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                locked = conn.execute(
                    "SELECT fulfillment_object_key, status FROM public_records_requests WHERE id = %s FOR UPDATE",
                    (req_id,),
                ).fetchone()
                if not locked:
                    raise HTTPException(status_code=404, detail="Records request not found")
                old_key = locked["fulfillment_object_key"]
                row = returned_row(conn.execute(
                    sql.SQL(
                        "UPDATE public_records_requests SET fulfillment_object_key = %s, fulfillment_filename = %s, "
                        "status = CASE WHEN status IN ('submitted','in_review') THEN 'ready' ELSE status END, updated_at = now() "
                        "WHERE id = %s RETURNING {}"
                    ).format(sql.SQL(_FOIA_COLS)),
                    (obj_key, orig_name, req_id),
                ))
                if row["status"] != locked["status"]:
                    _email_foia_requester(row, conn=conn)
        if old_key and old_key != obj_key:
            remove_storage_objects([old_key])
        record_audit(user["username"], "records.foia_upload", "public_records_requests", row["id"], f"{row['request_number']}: {orig_name}")
        return _row_to_foia(row)

    return await run_in_threadpool(_store_foia)


@router.get("/requests/public-download/{request_number}", dependencies=[Depends(require_public_card_enabled("records"))])
def download_foia_fulfillment_file(request_number: str):
    num = request_number.strip().upper()
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT fulfillment_object_key, fulfillment_filename, status FROM public_records_requests WHERE UPPER(request_number) = %s",
            (num,),
        ).fetchone()
    if not row or not row["fulfillment_object_key"] or row["status"] not in ("ready", "fulfilled"):
        raise HTTPException(status_code=404, detail="Fulfillment file not available")
    return _foia_file_response(row["fulfillment_object_key"], row["fulfillment_filename"])


@router.get("/requests/{req_id}/fulfillment-file")
def download_foia_fulfillment_file_staff(
    req_id: int,
    _: dict = Depends(require_permission("records.view", "records.manage")),
):
    """Staff copy of the packet, available whatever the request status or public card settings."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT fulfillment_object_key, fulfillment_filename FROM public_records_requests WHERE id = %s",
            (req_id,),
        ).fetchone()
    if not row or not row["fulfillment_object_key"]:
        raise HTTPException(status_code=404, detail="Fulfillment file not available")
    return _foia_file_response(row["fulfillment_object_key"], row["fulfillment_filename"])


def _foia_file_response(object_key: str, filename: str) -> Response:
    obj = get_object_or_404(document_bucket(), object_key, detail="Fulfillment file not available")
    try:
        data = read_object_limited(obj, MAX_REPO_FILE_BYTES, detail="Fulfillment file exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()
    safe_fn = _SAFE_FILENAME_RE.sub("_", filename or "records").strip("._") or "records"
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/requests")
def list_foia_requests(
    response: Response,
    status: str = Query("", max_length=64),
    q: str = Query("", max_length=120),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("records.view", "records.manage")),
):
    st = status.strip().lower()
    ql = f"%{q.strip()}%"
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM public_records_requests "
                "WHERE (%s = '' OR status = %s) "
                "AND (%s = '%%' OR request_number ILIKE %s OR subject ILIKE %s OR requester_name ILIKE %s) "
                "ORDER BY id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_FOIA_COLS)),
            (st, st, ql, ql, ql, ql, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_foia(r) for r in rows]


def edit_foia_request(req_id: int, body: FoiaRequestPatch, user: dict) -> dict:
    """Change a records request, and tell the requester when it is ready, fulfilled or denied."""
    require_not_demo_mode("Updating FOIA requests")
    norm_status = body.status.strip().lower() if body.status is not None else None
    if norm_status is not None and norm_status not in FOIA_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid FOIA request status")
    due_date = _validate_optional_iso_date(body.due_date, "due_date") if body.due_date is not None else None
    ful_clause = sql.SQL(", fulfilled_at = COALESCE(fulfilled_at, now())") if norm_status == "fulfilled" else sql.SQL("")
    with pool.connection() as conn, conn.transaction():
        prev_row = conn.execute(
            "SELECT status FROM public_records_requests WHERE id = %s FOR UPDATE",
            (req_id,),
        ).fetchone()
        if not prev_row:
            raise HTTPException(status_code=404, detail="Records request not found")
        prev_status = (prev_row["status"] or "").strip().lower()
        row = conn.execute(
            sql.SQL(
                "UPDATE public_records_requests SET "
                "status = COALESCE(%s, status), "
                "assigned_to = COALESCE(%s, assigned_to), "
                "due_date = COALESCE(%s, due_date), "
                "fee_estimate = COALESCE(%s, fee_estimate), "
                "response_notes = COALESCE(%s, response_notes), "
                "updated_at = now(){} "
                "WHERE id = %s RETURNING {}"
            ).format(ful_clause, sql.SQL(_FOIA_COLS)),
            (
                norm_status,
                body.assigned_to.strip() if body.assigned_to is not None else None,
                due_date,
                body.fee_estimate.strip() if body.fee_estimate is not None else None,
                body.response_notes.strip() if body.response_notes is not None else None,
                req_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Records request not found")
        if norm_status is not None and norm_status != prev_status and norm_status in ("ready", "fulfilled", "denied"):
            _email_foia_requester(row, conn=conn)
    record_audit(user["username"], "records.foia_update", "public_records_requests", req_id, f"Updated {row['request_number']} -> {row['status']}")
    return _row_to_foia(row)


@router.patch("/requests/{req_id}")
def update_foia_request(
    req_id: int,
    body: FoiaRequestPatch,
    user: dict = Depends(require_permission("records.manage")),
):
    return edit_foia_request(req_id, body, user)


@router.delete("/requests/{req_id}")
def delete_foia_request(req_id: int, user: dict = Depends(require_permission("records.manage"))):
    require_not_demo_mode("Deleting FOIA requests")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM public_records_requests WHERE id = %s RETURNING request_number, fulfillment_object_key",
            (req_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Records request not found")
    if row["fulfillment_object_key"]:
        try:
            document_storage().remove_object(document_bucket(), row["fulfillment_object_key"])
        except Exception:
            logger.warning("Records notification or storage cleanup failed", exc_info=True)
    record_audit(user["username"], "records.foia_delete", "public_records_requests", req_id, f"Deleted {row['request_number']}")
    return {"deleted": True, "id": req_id}


# ------------------------------------------------------------------ staff endpoints
@router.get("")
def list_records(
    response: Response,
    q: str = Query("", max_length=120),
    category: str = Query("", max_length=120),
    status: str = Query("", max_length=64),
    expiring_only: bool = False,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(require_permission("records.view", "records.manage")),
):
    cat = category.strip()
    st = status.strip()
    like = f"%{q.strip()}%"
    exp_pred = (
        "status IN ('active', 'pending') "
        "AND expiration_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' "
        "AND expiration_date::date <= (%s::date + renewal_notice_days)"
    )
    today = city_today()
    clauses = [sql.SQL("TRUE")]
    params: list = []
    if cat:
        clauses.append(sql.SQL("category = %s"))
        params.append(cat)
    if st:
        clauses.append(sql.SQL("status = %s"))
        params.append(st)
    if expiring_only:
        clauses.append(sql.SQL(exp_pred))
        params.append(today)
    if q.strip():
        clauses.append(
            sql.SQL(
                "(doc_number ILIKE %s OR title ILIKE %s OR counterparty ILIKE %s "
                "OR tags ILIKE %s)"
            )
        )
        params.extend([like, like, like, like])
    where_sql = sql.SQL(" AND ").join(clauses)
    with pool.connection() as conn:
        expiring_count = int(
            returned_row(conn.execute(
                sql.SQL("SELECT COUNT(*) FROM repository_documents WHERE {}").format(sql.SQL(exp_pred)), (today,)
            ))[0]
            or 0
        )
        rows = conn.execute(
            sql.SQL("SELECT {} FROM repository_documents WHERE {} ORDER BY updated_at DESC, id DESC LIMIT %s OFFSET %s").format(
                sql.SQL(_COLS), where_sql
            ),
            (*params, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        items = _hydrate_records(conn, rows, include_internal=has_permission(user, "records.manage"))
    return {"items": items, "expiring_count": expiring_count}


def add_record(body: RecordCreateIn, user: dict, *, request: Request | None = None) -> dict:
    """Add a repository record, and tell subscribers if it is public."""
    require_not_demo_mode("Creating repository records")
    if not body.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")
    if body.status not in RECORD_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    eff_date = _validate_optional_iso_date(body.effective_date, "effective_date")
    exp_date = _validate_optional_iso_date(body.expiration_date, "expiration_date")

    with pool.connection() as conn, conn.transaction():
        doc_id = insert_record(conn, {
            "doc_number": body.doc_number.strip(),
            "category": body.category.strip() or "Resolution",
            "title": body.title.strip(),
            "counterparty": body.counterparty.strip(),
            "effective_date": eff_date,
            "expiration_date": exp_date,
            "renewal_notice_days": min(3650, max(0, int(body.renewal_notice_days))),
            "status": body.status,
            "tags": body.tags.strip(),
            "notes": body.notes.strip(),
            "is_public": body.is_public,
            "auto_unpublish_on_expire": body.auto_unpublish_on_expire,
            "created_by": user["username"],
        })
        if not body.doc_number.strip():
            number_record(conn, doc_id, city_today(conn).year)
        rec = _get_record_or_404(conn, doc_id)
        record_audit(user["username"], "records.created", "repository_documents", doc_id, f"Created record {rec['doc_number']}: {rec['title']}", conn=conn)
        if rec["is_public"]:
            notify_topic_subscribers(
                "records",
                f"[DocketHall] New Public Record Published: {rec['title']}",
                f"{rec['category']}: {rec['title']} ({rec['doc_number']}) has been published to Public Records.",
                link_path="/#records",
                request=request,
                conn=conn,
            )
    return rec


@router.post("", status_code=201)
def create_record(
    body: RecordCreateIn,
    request: Request,
    user: dict = Depends(require_permission("records.manage")),
):
    return add_record(body, user, request=request)


def edit_record(doc_id: int, body: RecordPatchIn, user: dict) -> dict:
    """Change a repository record, and tell subscribers if it becomes public."""
    require_not_demo_mode("Updating repository records")
    if body.status is not None and body.status not in RECORD_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    eff_date = _validate_optional_iso_date(body.effective_date, "effective_date") if body.effective_date is not None else None
    exp_date = _validate_optional_iso_date(body.expiration_date, "expiration_date") if body.expiration_date is not None else None
    with pool.connection() as conn, conn.transaction():
        prev = conn.execute("SELECT is_public FROM repository_documents WHERE id = %s FOR UPDATE", (doc_id,)).fetchone()
        was_public = bool(prev and prev["is_public"])
        row = conn.execute(
            "UPDATE repository_documents SET "
            "doc_number = COALESCE(%s, doc_number), "
            "category = COALESCE(%s, category), "
            "title = COALESCE(%s, title), "
            "counterparty = COALESCE(%s, counterparty), "
            "effective_date = COALESCE(%s, effective_date), "
            "expiration_date = COALESCE(%s, expiration_date), "
            "renewal_notice_days = COALESCE(%s, renewal_notice_days), "
            "status = COALESCE(%s, status), "
            "tags = COALESCE(%s, tags), "
            "notes = COALESCE(%s, notes), "
            "is_public = COALESCE(%s, is_public), "
            "auto_unpublish_on_expire = COALESCE(%s, auto_unpublish_on_expire), "
            "updated_at = now() "
            "WHERE id = %s RETURNING id",
            (
                (body.doc_number.strip() or None) if body.doc_number is not None else None,
                (body.category.strip() or None) if body.category is not None else None,
                (body.title.strip() or None) if body.title is not None else None,
                body.counterparty.strip() if body.counterparty is not None else None,
                eff_date,
                exp_date,
                min(3650, max(0, int(body.renewal_notice_days))) if body.renewal_notice_days is not None else None,
                body.status,
                body.tags.strip() if body.tags is not None else None,
                body.notes.strip() if body.notes is not None else None,
                body.is_public,
                body.auto_unpublish_on_expire,
                doc_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Repository record not found")
        rec = _get_record_or_404(conn, doc_id)
        record_audit(user["username"], "records.updated", "repository_documents", doc_id, f"Updated record {rec['doc_number']}: {rec['title']}", conn=conn)
        if not was_public and rec.get("is_public"):
            notify_topic_subscribers("records", f"New Public Record: {rec['title']}", f"{rec['category']} — {rec['title']}", link_path="/#records", conn=conn)
    return rec


@router.patch("/{doc_id}")
def update_record(
    doc_id: int,
    body: RecordPatchIn,
    user: dict = Depends(require_permission("records.manage")),
):
    return edit_record(doc_id, body, user)


@router.delete("/{doc_id}")
def delete_record(doc_id: int, user: dict = Depends(require_permission("records.manage"))):
    require_not_demo_mode("Deleting repository records")
    with pool.connection() as conn, conn.transaction():
        parent = conn.execute(
            "SELECT id, doc_number, title FROM repository_documents WHERE id = %s FOR UPDATE",
            (doc_id,),
        ).fetchone()
        if not parent:
            raise HTTPException(status_code=404, detail="Repository record not found")
        keys = [
            r["object_key"]
            for r in conn.execute("SELECT object_key FROM repository_files WHERE document_id = %s", (doc_id,)).fetchall()
        ]
        file_ids = [r["id"] for r in conn.execute("SELECT id FROM repository_files WHERE document_id = %s", (doc_id,)).fetchall()]
        keys += pdf_companions.forget_originals(conn, "record", file_ids)
        conn.execute("DELETE FROM repository_documents WHERE id = %s", (doc_id,))
        record_audit(user["username"], "records.deleted", "repository_documents", doc_id, f"Deleted record {parent['doc_number']}: {parent['title']}", conn=conn)
    remove_storage_objects(keys)
    return {"deleted": True, "id": doc_id}


@router.post("/{doc_id}/files", status_code=201)
async def upload_record_file(
    doc_id: int,
    file: UploadFile = File(...),
    title: str = Form("", max_length=300),
    override_reason: str = Form("", max_length=500),
    user: dict = Depends(require_permission("records.manage")),
):
    require_not_demo_mode("Uploading repository files")
    def _preflight_record() -> None:
        with pool.connection() as conn:
            _get_record_or_404(conn, doc_id)

    await run_in_threadpool(_preflight_record)
    raw = await file.read(MAX_REPO_FILE_BYTES + 1)
    if len(raw) > MAX_REPO_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 50 MB limit")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    def _store_record_file() -> dict:
        orig_name = (file.filename or "document").strip() or "document"
        ctype = validate_document_upload(orig_name, raw, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS)

        # A new file has no approval or exemption yet, so no file id is passed
        with pool.connection() as conn:
            if ctype == "application/pdf":
                pdf_companions.enforce_pdf_upload_policy(
                    conn, user, "record", 0, raw, filename=orig_name, override_reason=override_reason,
                )
            else:
                enforce_document_upload_policy(
                    conn, user, "record", 0, raw, filename=orig_name, override_reason=override_reason,
                )
        safe_name = _SAFE_FILENAME_RE.sub("_", orig_name).strip("._") or "document"
        obj_key = tenant_object_key(f"records/{doc_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        sha = hashlib.sha256(raw).hexdigest()
        with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                locked = conn.execute(
                    "SELECT id FROM repository_documents WHERE id = %s FOR SHARE",
                    (doc_id,),
                ).fetchone()
                if not locked:
                    raise HTTPException(status_code=404, detail="Repository record not found")
                conn.execute(
                    "INSERT INTO repository_files "
                    "(document_id, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (doc_id, title.strip() or orig_name, orig_name, ctype, len(raw), sha, obj_key, user["username"]),
                )
                conn.execute("UPDATE repository_documents SET updated_at = now() WHERE id = %s", (doc_id,))
                record_audit(user["username"], "records.file_uploaded", "repository_documents", doc_id, f"Uploaded file '{orig_name}' to record #{doc_id}", conn=conn)
                return _get_record_or_404(conn, doc_id)

    return await run_in_threadpool(_store_record_file)


@router.get("/files/{file_id}/download")
def download_record_file(
    file_id: int,
    _: dict = Depends(require_permission("records.view", "records.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT filename, content_type, object_key FROM repository_files WHERE id = %s", (file_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="File not found")
    obj = get_object_or_404(document_bucket(), row["object_key"], detail="File not found")
    try:
        data = read_object_limited(obj, MAX_REPO_FILE_BYTES, detail="File exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()
    safe_fn = _SAFE_FILENAME_RE.sub("_", row["filename"] or "document").strip("._") or "document"
    media_type, disp = safe_inline_media_type(data, row["content_type"])
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/files/{file_id}/compliance")
def check_record_file_compliance(
    file_id: int,
    _: dict = Depends(require_permission("records.view", "records.manage")),
):

    with pool.connection() as conn:
        row = conn.execute(
            "SELECT filename, content_type, object_key FROM repository_files WHERE id = %s",
            (file_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="File not found")
    tenant_slug = tenancy.get_current_tenant_slug() or "default"
    if not _TENANT_CHECK_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF compliance checks for this organization. Please retry shortly.")
    try:
        if not pdf_check._PDF_CHECK_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=503, detail="PDF compliance checker is busy. Please retry shortly.")
        try:
            obj = get_object_or_404(document_bucket(), row["object_key"], detail="File not found")
            try:
                data = read_object_limited(obj, MAX_REPO_FILE_BYTES, detail="File exceeds size limit")
            finally:
                obj.close()
                obj.release_conn()
            name = row["filename"] or f"file_{file_id}.pdf"
            if name.lower().endswith((".docx", ".xlsx", ".pptx")):
                return check_office_compliance(data, name)
            return check_pdf_compliance(data, name)
        finally:
            pdf_check._PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)


@router.delete("/{doc_id}/files/{file_id}")
def delete_record_file(
    doc_id: int,
    file_id: int,
    user: dict = Depends(require_permission("records.manage")),
):
    require_not_demo_mode("Deleting repository files")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM repository_files WHERE id = %s AND document_id = %s RETURNING object_key, filename",
            (file_id, doc_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="File not found")
        originals = pdf_companions.forget_originals(conn, "record", [file_id])
        record_audit(user["username"], "records.file_deleted", "repository_documents", doc_id, f"Deleted file '{row['filename']}' from record #{doc_id}", conn=conn)
        rec = _get_record_or_404(conn, doc_id)
    remove_storage_objects([row["object_key"]])
    remove_storage_objects(originals)
    return rec


@router.get("/{doc_id}")
def get_record(
    doc_id: int,
    user: dict = Depends(require_permission("records.view", "records.manage")),
):
    """One record, for links to records the list is not currently showing."""
    with pool.connection() as conn:
        return _get_record_or_404(conn, doc_id, include_internal=has_permission(user, "records.manage"))


def foia_request_items(cur: Cursor) -> list[dict]:
    """New records requests, for the notification bell."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, request_number, subject, requester_name, created_at
        FROM public_records_requests
        WHERE status = 'submitted'
        ORDER BY id DESC
        LIMIT 20
        """
    )
    for r in cur.fetchall():
        req_id, req_num, subj = r["id"], r["request_number"], r["subject"]
        req_name, created_at = r["requester_name"], r["created_at"]
        items.append({
            "key": f"foia-{req_id}",
            "category": "records",
            "badge": "FOIA Request",
            "severity": "urgent",
            "title": f"{req_num} · {snippet(subj, 60)}",
            "detail": f"Submitted by {req_name} — awaiting review.",
            "route": "#records-repo/foia",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def is_file_public(conn: Conn, file_id: int) -> bool:
    """Whether residents can open this file of a public document now."""
    row = conn.execute(
        "SELECT d.is_public, d.auto_unpublish_on_expire, d.expiration_date "
        "FROM repository_files f JOIN repository_documents d ON d.id = f.document_id "
        "WHERE f.id = %s",
        (file_id,),
    ).fetchone()
    if not row or not row["is_public"]:
        return False
    if row["auto_unpublish_on_expire"] and row["expiration_date"]:
        try:
            if date.fromisoformat(str(row["expiration_date"]).strip()) < city_today(conn):
                return False
        except ValueError:
            return False
    return True
