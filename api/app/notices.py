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

"""News Flash, Public Notices, Bids/RFPs, and Job Postings module."""
import logging
import hashlib
import os
import re
import threading
import time
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response
from psycopg import sql
from pydantic import BaseModel, Field, field_validator

from .dates import parse_optional_date, parse_optional_timestamp
from .email_addresses import validate_email_field
from .images import strip_image_metadata
from .civic_time import CITY_TODAY_SQL, city_today

from .audit import record_audit
from .auth.config import is_demo_mode, require_not_demo_mode
from .auth.sessions import require_permission
from .db import pool
from .pdf.ua import is_placeholder_alt
from .notice_categories import off_notice_categories, require_notice_category
from .registry import is_module_enabled, require_public_card_enabled
from .mail import send_notification_email
from .storage import (
    document_bucket,
    document_storage,
    remove_storage_objects,
    safe_inline_media_type,
    staged_object,
    validate_document_upload,
)
from .tenancy import get_current_tenant_slug, tenant_object_key
from .locks import AdvisoryLock
from .pdf_accessibility.companions import enforce_document_upload_policy, mark_companion_stale_if_changed, web_only_url
from . import storage
from .pdf_accessibility import companions as pdf_companions
from .paging import cut_page
from . import migrations
from .notices_answers import NoticeResponseReceiptOut, PublicNoticeOut
from .rows import Conn, Cursor, returned_row

logger = logging.getLogger(__name__)

NOTICE_CATEGORIES = ("news", "public_notice", "bid", "job")

SCHEMA = """
CREATE TABLE IF NOT EXISTS city_notices (
    id              BIGSERIAL PRIMARY KEY,
    title           TEXT NOT NULL,
    category        TEXT NOT NULL DEFAULT 'news',
    summary         TEXT NOT NULL DEFAULT '',
    body            TEXT NOT NULL DEFAULT '',
    department      TEXT NOT NULL DEFAULT '',
    contact_info    TEXT NOT NULL DEFAULT '',
    attachment_url  TEXT NOT NULL DEFAULT '',
    attachment_key  TEXT NOT NULL DEFAULT '',
    attachment_filename TEXT NOT NULL DEFAULT '',
    publish_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    scheduled_publish_at TIMESTAMPTZ,
    expires_at      DATE,
    deadline_at     DATE,
    is_pinned       BOOLEAN NOT NULL DEFAULT FALSE,
    is_published    BOOLEAN NOT NULL DEFAULT TRUE,
    created_by      TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE city_notices ADD COLUMN IF NOT EXISTS attachment_key TEXT NOT NULL DEFAULT '';
ALTER TABLE city_notices ADD COLUMN IF NOT EXISTS attachment_filename TEXT NOT NULL DEFAULT '';
ALTER TABLE city_notices ADD COLUMN IF NOT EXISTS scheduled_publish_at TIMESTAMPTZ;
ALTER TABLE city_notices ADD COLUMN IF NOT EXISTS attachment_alt TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS city_notices_cat_idx ON city_notices(category, is_published, publish_at DESC);
CREATE TABLE IF NOT EXISTS city_notice_responses (
    id              BIGSERIAL PRIMARY KEY,
    notice_id       BIGINT NOT NULL REFERENCES city_notices(id) ON DELETE CASCADE,
    response_type   TEXT NOT NULL DEFAULT 'job_application',
    applicant_name  TEXT NOT NULL,
    applicant_email TEXT NOT NULL DEFAULT '',
    applicant_phone TEXT NOT NULL DEFAULT '',
    organization    TEXT NOT NULL DEFAULT '',
    cover_note      TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS city_notice_responses_idx ON city_notice_responses(notice_id, id DESC);
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.NOTICES_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)


router = APIRouter(prefix="/api/notices", tags=["notices"])


class NoticeIn(BaseModel):
    title: str = Field(..., max_length=300)
    category: Literal["news", "public_notice", "bid", "job"] = "news"
    summary: str = Field(default="", max_length=2000)
    body: str = Field(default="", max_length=50000)
    department: str = Field(default="", max_length=120)
    contact_info: str = Field(default="", max_length=500)
    attachment_url: str = Field(default="", max_length=2048)
    attachment_alt: str = Field(default="", max_length=2000)
    expires_at: str | None = Field(default=None, max_length=64)
    deadline_at: str | None = Field(default=None, max_length=64)
    publish_at: str | None = Field(default=None, max_length=64)
    is_pinned: bool = False
    is_published: bool = True


class NoticePatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    category: Literal["news", "public_notice", "bid", "job"] | None = None
    summary: str | None = Field(default=None, max_length=2000)
    body: str | None = Field(default=None, max_length=50000)
    department: str | None = Field(default=None, max_length=120)
    contact_info: str | None = Field(default=None, max_length=500)
    attachment_url: str | None = Field(default=None, max_length=2048)
    attachment_alt: str | None = Field(default=None, max_length=2000)
    expires_at: str | None = Field(default=None, max_length=64)
    deadline_at: str | None = Field(default=None, max_length=64)
    publish_at: str | None = Field(default=None, max_length=64)
    is_pinned: bool | None = None
    is_published: bool | None = None


_ALLOWED_NOTICE_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".csv", ".doc", ".docx", ".xls", ".xlsx"}


def _validate_attachment_url(url: str) -> str:
    raw_str = url or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_str) or "\\" in raw_str or "%5c" in raw_str.lower():
        raise HTTPException(status_code=400, detail="Attachment URL contains invalid characters")
    clean = raw_str.strip()
    if not clean:
        return ""
    if clean.startswith("/") and not clean.startswith("//"):
        return clean
    if clean.lower().startswith(("http://", "https://")):
        return clean
    raise HTTPException(status_code=400, detail="Attachment URL must start with https://, http://, or /")


_IMAGE_ATTACHMENT_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
_ALT_REQUIRED = "Add an image description for the attached picture before publishing this notice"


def _is_image_attachment(filename: str | None) -> bool:
    return (filename or "").lower().endswith(_IMAGE_ATTACHMENT_EXTS)


def _upload_description(notice_id: int, alt_text, ext: str) -> str:
    """The description sent with an upload; a picture added to a live notice must have one."""
    description = alt_text.strip() if isinstance(alt_text, str) else ""  # direct callers get the Form default
    if ext in _IMAGE_ATTACHMENT_EXTS and is_placeholder_alt(description):
        with pool.connection() as conn:
            row = conn.execute("SELECT is_published FROM city_notices WHERE id = %s", (notice_id,)).fetchone()
        if row and row[0]:
            raise HTTPException(status_code=400, detail=_ALT_REQUIRED)
    return description


def _uploaded_attachment_url(notice_id: int) -> str:
    return f"/api/notices/public/{notice_id}/attachment"


def _row_to_notice(r, public_only: bool = False) -> dict:
    out = {
        "id": r["id"],
        "title": r["title"],
        "category": r["category"],
        "summary": r["summary"],
        "body": r["body"],
        "department": r["department"],
        "contact_info": r["contact_info"],
        "attachment_url": r["attachment_url"],
        "publish_at": r["publish_at"].isoformat() if r["publish_at"] else None,
        "expires_at": r["expires_at"].isoformat() if r["expires_at"] else None,
        "deadline_at": r["deadline_at"].isoformat() if r["deadline_at"] else None,
        "is_pinned": bool(r["is_pinned"]),
        "is_published": bool(r["is_published"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "attachment_alt": r["attachment_alt"],
        "attachment_filename": r["attachment_filename"],
    }
    if not public_only:
        out["created_by"] = r["created_by"]
    return out


_COLS = (
    "id, title, category, summary, body, department, contact_info, attachment_url, "
    "publish_at, expires_at, deadline_at, is_pinned, is_published, created_by, created_at, updated_at, "
    "attachment_alt, attachment_filename"
)


@router.get(
    "/public", dependencies=[Depends(require_public_card_enabled("notices"))],
    response_model=list[PublicNoticeOut],
    response_model_exclude_unset=True,
)
def list_public_notices(
    response: Response,
    category: str | None = Query(None, max_length=64),
    q: str = Query("", max_length=200),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    clauses = [
        sql.SQL("is_published = TRUE"),
        sql.SQL("publish_at <= now()"),
        sql.SQL("(expires_at IS NULL OR expires_at >= %s)"),
    ]
    params: list = [city_today()]
    off = off_notice_categories()
    if off:
        clauses.append(sql.SQL("NOT (category = ANY(%s))"))
        params.append(off)
    if category and category in NOTICE_CATEGORIES:
        clauses.append(sql.SQL("category = %s"))
        params.append(category)
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(sql.SQL("(title ILIKE %s OR summary ILIKE %s OR body ILIKE %s OR department ILIKE %s)"))
        params.extend([like, like, like, like])
    where = sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM city_notices {} "
                "ORDER BY is_pinned DESC, publish_at DESC, id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_COLS), where),
            (*params, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_notice(r, public_only=True) for r in rows]


@router.get("")
def list_all_notices(
    response: Response,
    category: str | None = Query(None, max_length=64),
    q: str = Query("", max_length=200),
    limit: int = Query(200, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("notices.manage")),
):
    clauses = []
    params: list = []
    off = off_notice_categories()
    if off:
        clauses.append(sql.SQL("NOT (category = ANY(%s))"))
        params.append(off)
    if category and category in NOTICE_CATEGORIES:
        clauses.append(sql.SQL("category = %s"))
        params.append(category)
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(sql.SQL("(title ILIKE %s OR summary ILIKE %s OR body ILIKE %s OR department ILIKE %s)"))
        params.extend([like, like, like, like])
    where = (sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)) if clauses else sql.SQL("")
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM city_notices {} "
                "ORDER BY is_pinned DESC, publish_at DESC, id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_COLS), where),
            (*params, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_notice(r) for r in rows]


def add_notice(body: NoticeIn, user: dict, *, request: Request | None = None) -> dict:
    """Add a notice, and tell subscribers if it is published."""
    title = body.title.strip()
    require_not_demo_mode("Creating notices")
    require_notice_category(body.category)
    if not title:
        raise HTTPException(status_code=400, detail="Title is required")
    exp_date = parse_optional_date(body.expires_at)
    dead_date = parse_optional_date(body.deadline_at)
    pub_dt = parse_optional_timestamp(body.publish_at, "publish_at must be an ISO-8601 date/time")
    sched_dt = pub_dt if (not body.is_published and pub_dt is not None) else None
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            sql.SQL(
                "INSERT INTO city_notices "
                "(title, category, summary, body, department, contact_info, attachment_url, "
                " publish_at, scheduled_publish_at, expires_at, deadline_at, is_pinned, is_published, created_by, "
                " attachment_alt) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now()), %s, %s, %s, %s, %s, %s, %s) "
                "RETURNING {}"
            ).format(sql.SQL(_COLS)),
            (
                title,
                body.category,
                body.summary.strip(),
                body.body.strip(),
                body.department.strip(),
                body.contact_info.strip(),
                _validate_attachment_url(body.attachment_url),
                pub_dt,
                sched_dt,
                exp_date,
                dead_date,
                body.is_pinned,
                body.is_published,
                user["username"],
                body.attachment_alt.strip(),
            ),
        ).fetchone()
        notice = _row_to_notice(row)
        if body.is_published:
            send_notification_email(
                "notices_published",
                f"[DocketHall] {title}",
                f"A new {body.category.replace('_', ' ')} was published: {title}\n\n{body.summary.strip()}",
                link_path="/#notices",
                request=request,
                conn=conn,
            )
    record_audit(user["username"], "notice.create", "city_notices", str(notice["id"]), f"[{body.category}] {title}")
    return notice


@router.post("", status_code=201)
def create_notice(
    body: NoticeIn,
    request: Request,
    user: dict = Depends(require_permission("notices.manage")),
):
    return add_notice(body, user, request=request)


def edit_notice(  # noqa: C901
    notice_id: int,
    body: NoticePatch,
    user: dict,
    *,
    request: Request | None = None,
) -> dict:
    """Change a notice. A file it replaces is removed once the change is saved."""
    require_not_demo_mode("Updating notices")
    if body.category is not None:
        require_notice_category(body.category)
    exp_date = parse_optional_date(body.expires_at) if body.expires_at is not None else None
    dead_date = parse_optional_date(body.deadline_at) if body.deadline_at is not None else None
    pub_dt = parse_optional_timestamp(body.publish_at, "publish_at must be an ISO-8601 date/time") if body.publish_at is not None else None
    clear_exp = body.expires_at is not None and not body.expires_at.strip()
    clear_dead = body.deadline_at is not None and not body.deadline_at.strip()
    clear_pub = body.publish_at is not None and not body.publish_at.strip()
    with pool.connection() as conn, conn.transaction():
        prev = conn.execute(
            "SELECT is_published, scheduled_publish_at, attachment_key, attachment_filename, attachment_alt "
            "FROM city_notices WHERE id = %s FOR UPDATE",
            (notice_id,),
        ).fetchone()
        if not prev:
            raise HTTPException(status_code=404, detail="Notice not found")
        was_published = bool(prev["is_published"])
        new_url = _validate_attachment_url(body.attachment_url) if body.attachment_url is not None else None
        drop_file = bool(prev["attachment_key"]) and new_url is not None and new_url != _uploaded_attachment_url(notice_id)
        target_published = body.is_published if body.is_published is not None else was_published
        if target_published or clear_pub:
            next_sched = None
        elif pub_dt is not None:
            next_sched = pub_dt
        elif body.is_published is False:
            next_sched = None
        else:
            next_sched = prev["scheduled_publish_at"]
        # Checked when staff publish or schedule, not by the scheduler: a legal notice must still post on time.
        publishing = (target_published and not was_published) or (next_sched is not None and next_sched != prev["scheduled_publish_at"])
        alt_now = body.attachment_alt if body.attachment_alt is not None else prev["attachment_alt"]
        if publishing and not drop_file and prev["attachment_key"] and _is_image_attachment(prev["attachment_filename"]) and is_placeholder_alt(alt_now):
            raise HTTPException(status_code=400, detail=_ALT_REQUIRED)
        row = conn.execute(
            sql.SQL(
                "UPDATE city_notices SET "
                "title = COALESCE(%s, title), "
                "category = COALESCE(%s, category), "
                "summary = COALESCE(%s, summary), "
                "body = COALESCE(%s, body), "
                "department = COALESCE(%s, department), "
                "contact_info = COALESCE(%s, contact_info), "
                "attachment_url = COALESCE(%s, attachment_url), "
                "attachment_key = CASE WHEN %s THEN '' ELSE attachment_key END, "
                "attachment_filename = CASE WHEN %s THEN '' ELSE attachment_filename END, "
                "attachment_alt = CASE WHEN %s THEN '' ELSE COALESCE(%s, attachment_alt) END, "
                "publish_at = COALESCE(%s, publish_at), "
                "scheduled_publish_at = %s, "
                "expires_at = CASE WHEN %s THEN NULL ELSE COALESCE(%s, expires_at) END, "
                "deadline_at = CASE WHEN %s THEN NULL ELSE COALESCE(%s, deadline_at) END, "
                "is_pinned = COALESCE(%s, is_pinned), "
                "is_published = COALESCE(%s, is_published), "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_COLS)),
            (
                body.title.strip() if body.title is not None else None,
                body.category,
                body.summary.strip() if body.summary is not None else None,
                body.body.strip() if body.body is not None else None,
                body.department.strip() if body.department is not None else None,
                body.contact_info.strip() if body.contact_info is not None else None,
                new_url,
                drop_file,
                drop_file,
                drop_file,
                body.attachment_alt.strip() if body.attachment_alt is not None else None,
                pub_dt,
                next_sched,
                clear_exp,
                exp_date,
                clear_dead,
                dead_date,
                body.is_pinned,
                body.is_published,
                notice_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Notice not found")
        if drop_file:
            mark_companion_stale_if_changed(conn, "notice", notice_id, "removed")
        if not was_published and row["is_published"]:
            send_notification_email(
                "notices_published",
                f"[DocketHall] {row['title']}",
                f"A {row['category'].replace('_', ' ')} was published: {row['title']}\n\n{row['summary'] or ''}",
                link_path="/#notices",
                request=request,
                conn=conn,
            )
    if drop_file:
        remove_storage_objects([prev["attachment_key"]])
    record_audit(user["username"], "notice.update", "city_notices", str(notice_id), f"Updated notice #{notice_id}")
    return _row_to_notice(row)


@router.patch("/{notice_id}")
def update_notice(
    notice_id: int,
    body: NoticePatch,
    request: Request,
    user: dict = Depends(require_permission("notices.manage")),
):
    return edit_notice(notice_id, body, user, request=request)


def run_scheduled_publishing(request: Request | None = None) -> int:
    """Publish draft notices whose explicit scheduled_publish_at timestamp has arrived."""
    if is_demo_mode() or not is_module_enabled("communications"):
        return 0
    with pool.connection() as conn, conn.transaction():
        rows = conn.execute(
            sql.SQL(
                "UPDATE city_notices SET is_published = TRUE, "
                "publish_at = COALESCE(scheduled_publish_at, now()), "
                "scheduled_publish_at = NULL, updated_at = now() "
                "WHERE is_published = FALSE AND scheduled_publish_at IS NOT NULL "
                "AND scheduled_publish_at <= now() "
                "RETURNING {}"
            ).format(sql.SQL(_COLS))
        ).fetchall()
        for r in rows:
            record_audit("system", "notice.scheduled_publish", "city_notices", str(r["id"]), f"[{r['category']}] {r['title']}", conn=conn)
            send_notification_email(
                "notices_published",
                f"[DocketHall] {r['title']}",
                f"A scheduled {r['category'].replace('_', ' ')} was published: {r['title']}\n\n{r['summary'] or ''}",
                link_path="/#notices",
                request=request,
                conn=conn,
            )
    return len(rows)


@router.delete("/{notice_id}")
def delete_notice(
    notice_id: int,
    user: dict = Depends(require_permission("notices.manage")),
):
    require_not_demo_mode("Deleting notices")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM city_notices WHERE id = %s RETURNING id, title, attachment_key",
            (notice_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Notice not found")
    if row["attachment_key"]:
        try:
            document_storage().remove_object(document_bucket(), row["attachment_key"])
        except Exception:
            logger.warning("Could not delete a stored attachment", exc_info=True)
    record_audit(user["username"], "notice.delete", "city_notices", str(notice_id), f"Deleted notice #{notice_id}: {row['title']}")
    return {"deleted": True, "id": notice_id}


_SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_MAX_NOTICE_BYTES = 25 * 1024 * 1024


@router.post("/{notice_id}/attachment")
async def upload_notice_attachment(
    notice_id: int,
    file: UploadFile = File(...),
    override_reason: str = Form("", max_length=500),
    alt_text: str = Form("", max_length=2000),
    user: dict = Depends(require_permission("notices.manage")),
):
    require_not_demo_mode("Uploading notice attachments")
    raw = await file.read(_MAX_NOTICE_BYTES + 1)
    if not raw or len(raw) > _MAX_NOTICE_BYTES:
        raise HTTPException(status_code=400, detail="File must be non-empty and under 25 MB")

    def _store_notice_attachment() -> dict:
        with pool.connection() as conn:
            cur = conn.execute(
                "SELECT attachment_key FROM city_notices WHERE id = %s",
                (notice_id,),
            ).fetchone()
            if not cur:
                raise HTTPException(status_code=404, detail="Notice not found")
        orig = _SAFE_FILE_RE.sub("_", os.path.basename(file.filename or "attachment.pdf")) or "attachment.pdf"
        ctype = validate_document_upload(orig, raw, allowed_exts=_ALLOWED_NOTICE_EXTS)
        ext = os.path.splitext(orig)[1].lower()
        description = _upload_description(notice_id, alt_text, ext)
        if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            try:
                cleaned = strip_image_metadata(raw, ext, strict=True)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            cleaned = raw
        if ext == ".pdf":
            with pool.connection() as conn:
                pdf_companions.enforce_pdf_upload_policy(
                    conn,
                    user,
                    "notice",
                    notice_id,
                    raw,
                    filename=orig,
                    override_reason=override_reason,
                )
        else:
            with pool.connection() as conn:
                enforce_document_upload_policy(
                    conn, user, "notice", notice_id, raw, filename=orig, override_reason=override_reason,
                )
        obj_key = tenant_object_key(f"notices/{notice_id}/{uuid.uuid4().hex[:12]}-{orig}")
        public_url = _uploaded_attachment_url(notice_id)
        with staged_object(document_storage(), document_bucket(), obj_key, __import__("io").BytesIO(cleaned), length=len(cleaned), content_type=ctype):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                locked = conn.execute(
                    "SELECT attachment_key FROM city_notices WHERE id = %s FOR UPDATE",
                    (notice_id,),
                ).fetchone()
                if not locked:
                    raise HTTPException(status_code=404, detail="Notice not found")
                old_key = locked[0]
                row = conn.execute(
                    sql.SQL(
                        "UPDATE city_notices SET attachment_key = %s, attachment_filename = %s, attachment_url = %s, "
                        "attachment_alt = %s, updated_at = now() "
                        "WHERE id = %s RETURNING {}"
                    ).format(sql.SQL(_COLS)),
                    (obj_key, orig, public_url, description, notice_id),
                ).fetchone()
                mark_companion_stale_if_changed(conn, "notice", notice_id, hashlib.sha256(cleaned).hexdigest())
        if old_key and old_key != obj_key:
            remove_storage_objects([old_key])
        record_audit(user["username"], "notice.attachment", "city_notices", str(notice_id), f"Uploaded {orig} to notice #{notice_id}")
        return _row_to_notice(row)

    return await run_in_threadpool(_store_notice_attachment)


@router.get("/public/{notice_id}/attachment", dependencies=[Depends(require_public_card_enabled("notices"))])
def download_notice_attachment(notice_id: int):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT attachment_key, attachment_filename FROM city_notices "
            "WHERE id = %s AND is_published = TRUE AND publish_at <= now() "
            "AND (expires_at IS NULL OR expires_at >= %s) AND NOT (category = ANY(%s))",
            (notice_id, city_today(conn), off_notice_categories()),
        ).fetchone()
    if not row or not row["attachment_key"]:
        raise HTTPException(status_code=404, detail="Attachment not found")

    with pool.connection() as conn:
        page = web_only_url(conn, "notice", notice_id)
    if page:
        return RedirectResponse(page, status_code=303, headers={"Cache-Control": "no-store"})
    resp = storage.get_object_or_404(document_bucket(), row["attachment_key"], detail="Attachment file not found in storage")
    try:
        data = storage.read_object_limited(resp, _MAX_NOTICE_BYTES, detail="Attachment exceeds size limit")
    finally:
        resp.close()
        resp.release_conn()

    raw_fname = os.path.basename(row["attachment_filename"] or f"notice-{notice_id}.pdf")
    fname = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_fname).strip("._") or f"notice-{notice_id}.pdf"
    is_pdf = fname.lower().endswith(".pdf")
    media, disp = safe_inline_media_type(data, "application/pdf" if is_pdf else "application/octet-stream")
    return Response(
        content=data,
        media_type=media,
        headers={
            "Content-Disposition": f'{disp}; filename="{fname}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=300",
        },
    )


class NoticeResponseIn(BaseModel):
    applicant_name: str = Field(..., max_length=200)
    applicant_email: str = Field(default="", max_length=254)
    applicant_phone: str = Field(default="", max_length=40)
    organization: str = Field(default="", max_length=200)
    cover_note: str = Field(default="", max_length=5000)

    _validate_email = field_validator("applicant_email")(validate_email_field)


_MAX_RESPONSES_PER_NOTICE = 500
_NOTICE_RESPONSE_NOTIFY_COOLDOWN_SECONDS = 300.0
_NOTICE_RESPONSE_NOTIFY_LAST: dict[tuple[str, int], float] = {}
_NOTICE_RESPONSE_NOTIFY_LOCK = threading.Lock()


def _should_send_notice_response_notification(notice_id: int) -> bool:
    now = time.monotonic()
    key = (get_current_tenant_slug() or "default", notice_id)
    with _NOTICE_RESPONSE_NOTIFY_LOCK:
        last = _NOTICE_RESPONSE_NOTIFY_LAST.get(key)
        if last is not None and now - last < _NOTICE_RESPONSE_NOTIFY_COOLDOWN_SECONDS:
            return False
        _NOTICE_RESPONSE_NOTIFY_LAST[key] = now
        return True


@router.post(
    "/public/{notice_id}/respond", status_code=201, dependencies=[Depends(require_public_card_enabled("notices"))],
    response_model=NoticeResponseReceiptOut,
    response_model_exclude_unset=True,
)
def submit_notice_response(notice_id: int, body: NoticeResponseIn, request: Request):
    name = body.applicant_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Your name is required")
    with pool.connection() as conn, conn.transaction():
        today = city_today(conn)
        n = conn.execute(
            "SELECT id, category, is_published, title, "
            "(publish_at <= now()) AS is_due, (expires_at IS NULL OR expires_at >= %s) AS unexpired, "
            "(deadline_at IS NOT NULL AND deadline_at < %s) AS deadline_passed "
            "FROM city_notices WHERE id = %s FOR UPDATE",
            (today, today, notice_id),
        ).fetchone()
        if not n or not n["is_published"] or not n["is_due"] or not n["unexpired"]:
            raise HTTPException(status_code=404, detail="Posting not found")
        require_notice_category(n["category"])
        if n["deadline_passed"]:
            raise HTTPException(status_code=400, detail="The response deadline for this posting has passed")
        if n["category"] not in ("job", "bid"):
            raise HTTPException(status_code=400, detail="Responses are only enabled for job and bid postings")
        resp_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM city_notice_responses WHERE notice_id = %s",
            (notice_id,),
        ))[0]
        if resp_cnt >= _MAX_RESPONSES_PER_NOTICE:
            raise HTTPException(status_code=409, detail="Response limit reached for this posting")
        rtype = "job_application" if n["category"] == "job" else "bid_planholder"
        row = returned_row(conn.execute(
            "INSERT INTO city_notice_responses "
            "(notice_id, response_type, applicant_name, applicant_email, applicant_phone, organization, cover_note) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, notice_id, response_type, applicant_name, applicant_email, applicant_phone, organization, cover_note, created_at",
            (
                notice_id,
                rtype,
                name,
                body.applicant_email.strip(),
                body.applicant_phone.strip(),
                body.organization.strip(),
                body.cover_note.strip(),
            ),
        ))
        if _should_send_notice_response_notification(notice_id):
            send_notification_email(
                "notices_responses",
                f"[DocketHall] New {'Job Application' if n['category'] == 'job' else 'Bid Plan-Holder'}: {n['title']}",
                f"Submitted by {name} ({body.applicant_email.strip() or body.applicant_phone.strip() or 'no contact'}).",
                link_path=f"/app#notices-manage/{notice_id}",
                request=request,
                conn=conn,
            )
    return {
        "id": row["id"],
        "notice_id": row["notice_id"],
        "response_type": row["response_type"],
        "applicant_name": row["applicant_name"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


@router.get("/{notice_id}/responses")
def list_notice_responses(
    response: Response,
    notice_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("notices.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, notice_id, response_type, applicant_name, applicant_email, applicant_phone, organization, cover_note, created_at "
            "FROM city_notice_responses WHERE notice_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
            (notice_id, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return {
        "items": [
            {
                "id": r["id"],
                "notice_id": r["notice_id"],
                "response_type": r["response_type"],
                "applicant_name": r["applicant_name"],
                "applicant_email": r["applicant_email"],
                "applicant_phone": r["applicant_phone"],
                "organization": r["organization"],
                "cover_note": r["cover_note"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in rows
        ]
    }


@router.get("/{notice_id}")
def get_notice(notice_id: int, _: dict = Depends(require_permission("notices.manage"))):
    """One notice, for links to posts the list is not currently showing."""
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT {} FROM city_notices WHERE id = %s").format(sql.SQL(_COLS)), (notice_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Notice not found")
    return _row_to_notice(row)


def notice_response_items(cur: Cursor) -> list[dict]:
    """Recent job applications and plan holders, for the notification bell."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT r.id, r.notice_id, n.title, r.response_type, r.applicant_name, r.created_at
        FROM city_notice_responses r
        JOIN city_notices n ON n.id = r.notice_id
        WHERE r.created_at > now() - interval '14 days'
        ORDER BY r.id DESC
        LIMIT 20
        """
    )
    for r in cur.fetchall():
        rid, nid, ntitle = r["id"], r["notice_id"], r["title"]
        rtype, aname, created_at = r["response_type"], r["applicant_name"], r["created_at"]
        kind = "Job Application" if rtype == "job_application" else "Bid Plan-Holder"
        items.append({
            "key": f"notice-resp-{rid}",
            "category": "notices",
            "badge": kind,
            "severity": "action",
            "title": ntitle,
            "detail": f"Submitted by {aname}.",
            "route": f"#notices-manage/{nid}",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def is_notice_public(conn: Conn, notice_id: int) -> bool:
    """Whether residents can see this notice now."""
    row = conn.execute(
        "SELECT 1 FROM city_notices WHERE id = %s AND is_published = TRUE "
        "AND publish_at <= now() AND NOT category = ANY(%s) "
        f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})",
        (notice_id, off_notice_categories()),
    ).fetchone()
    return row is not None
