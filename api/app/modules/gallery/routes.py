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

"""Photo Gallery module: albums, captions/credits, alt text, display schedules, likes, and slideshow."""
from __future__ import annotations

import logging
from datetime import datetime, UTC
import io
import os
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from ...dates import parse_optional_date, parse_optional_timestamp
from ...audit import record_audit
from ...auth.sessions import require_permission
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...images import detect_safe_image_type, strip_image_metadata
from ...civic_time import CITY_TODAY_SQL
from ...db import pool
from ...slugs import slugify
from ...storage import document_bucket, document_storage, staged_object
from ...tenancy import tenant_object_key
from ...paging import cut_page
from ...rows import Conn, returned_row
from .records import ALBUM_COLS, ALBUM_COLS_A, MAX_IMAGE_BYTES, PHOTO_COLS, SAFE_FILE_RE, album_dict, photo_dict

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/gallery", tags=["gallery"])

def _slugify(text: str) -> str:
    return slugify(text, max_len=64) or f"album-{uuid.uuid4().hex[:6]}"


def _unique_album_slug(conn: Conn, title: str, exclude_id: int | None = None) -> str:
    base = _slugify(title)
    candidate = base
    suffix = 2
    while True:
        row = conn.execute(
            "SELECT id FROM photo_albums WHERE slug = %s",
            (candidate,),
        ).fetchone()
        if not row or (exclude_id is not None and row[0] == exclude_id):
            return candidate
        candidate = f"{base[:58].rstrip('-')}-{suffix}"
        suffix += 1


class AlbumIn(BaseModel):
    title: str = Field(..., max_length=200)
    description: str = Field("", max_length=5000)
    sort_order: int = 0
    is_public: bool = True
    allow_likes: bool = True


class AlbumPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=5000)
    cover_photo_id: int | None = None
    sort_order: int | None = None
    is_public: bool | None = None
    allow_likes: bool | None = None


class PhotoPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    alt_text: str | None = Field(None, max_length=500)
    caption: str | None = Field(None, max_length=2000)
    credit: str | None = Field(None, max_length=200)
    is_published: bool | None = None
    publish_at: str | None = Field(None, max_length=64)
    expires_at: str | None = Field(None, max_length=32)
    sort_order: int | None = None


# ------------------------------------------------------------------ Staff API
@router.get("/albums")
def list_albums(_: dict = Depends(require_permission("gallery.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {}, COUNT(p.id) AS photo_count, MIN(p.id) AS first_photo_id "
                "FROM photo_albums a "
                "LEFT JOIN photo_items p ON p.album_id = a.id "
                "GROUP BY a.id "
                "ORDER BY a.sort_order ASC, a.id DESC"
            ).format(sql.SQL(ALBUM_COLS_A))
        ).fetchall()
        return [album_dict(conn, r) for r in rows]


@router.post("/albums", status_code=201)
def create_album(body: AlbumIn, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Creating photo albums")
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Album title is required")
    with pool.connection() as conn:
        row = None
        for attempt in range(5):
            slug = _unique_album_slug(conn, title) if attempt == 0 else f"{_slugify(title)[:56].rstrip('-')}-{uuid.uuid4().hex[:6]}"
            try:
                with conn.transaction():
                    row = conn.execute(
                        sql.SQL(
                            "INSERT INTO photo_albums (slug, title, description, sort_order, is_public, allow_likes, created_by) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {}"
                        ).format(sql.SQL(ALBUM_COLS)),
                        (slug, title, body.description.strip(), int(body.sort_order), bool(body.is_public), bool(body.allow_likes), user["username"]),
                    ).fetchone()
                break
            except UniqueViolation:
                continue
        if row is None:
            raise HTTPException(status_code=409, detail="Album slug already exists")
        album = album_dict(conn, row, photo_count=0, first_photo_id=None)
    record_audit(user["username"], "gallery.album_created", "photo_albums", row["id"], f"Created album '{title}'")
    return album


@router.patch("/albums/{album_id}")
def update_album(album_id: int, body: AlbumPatch, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Updating photo albums")
    with pool.connection() as conn:
        existing = conn.execute("SELECT id FROM photo_albums WHERE id = %s", (album_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Album not found")
        if body.cover_photo_id is not None:
            p_ok = conn.execute(
                "SELECT 1 FROM photo_items WHERE id = %s AND album_id = %s",
                (body.cover_photo_id, album_id),
            ).fetchone()
            if not p_ok:
                raise HTTPException(status_code=400, detail="Cover photo must belong to this album")
        row = conn.execute(
            sql.SQL(
                "UPDATE photo_albums SET "
                "title = COALESCE(%s, title), "
                "description = COALESCE(%s, description), "
                "cover_photo_id = CASE WHEN %s THEN %s ELSE cover_photo_id END, "
                "sort_order = COALESCE(%s, sort_order), "
                "is_public = COALESCE(%s, is_public), "
                "allow_likes = COALESCE(%s, allow_likes), "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(ALBUM_COLS)),
            (
                body.title.strip() if body.title is not None else None,
                body.description.strip() if body.description is not None else None,
                "cover_photo_id" in body.model_fields_set,
                body.cover_photo_id,
                body.sort_order,
                body.is_public,
                body.allow_likes,
                album_id,
            ),
        ).fetchone()
        album = album_dict(conn, row)
    record_audit(user["username"], "gallery.album_updated", "photo_albums", album_id, f"Updated album '{album['title']}'")
    return album


@router.delete("/albums/{album_id}")
def delete_album(album_id: int, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Deleting photo albums")
    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT title FROM photo_albums WHERE id = %s FOR UPDATE", (album_id,)).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Album not found")
        keys = [r[0] for r in conn.execute("SELECT object_key FROM photo_items WHERE album_id = %s", (album_id,)).fetchall()]
        row = conn.execute("DELETE FROM photo_albums WHERE id = %s RETURNING title", (album_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Album not found")
    for k in keys:
        try:
            document_storage().remove_object(document_bucket(), k)
        except Exception:
            logger.warning("Could not delete a stored photo", exc_info=True)
    record_audit(user["username"], "gallery.album_deleted", "photo_albums", album_id, f"Deleted album '{row[0]}'")
    return {"deleted": True, "id": album_id}


@router.get("/photos")
def list_photos(
    response: Response,
    album_id: int | None = Query(None),
    q: str = Query("", max_length=120),
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: dict = Depends(require_permission("gallery.manage", "blog.manage", "pages.manage", "notices.manage")),
):
    """List gallery photos for management and for picking images inside Blog Posts / City Pages."""
    clauses = ["1=1"]
    if not has_permission(user, "gallery.manage"):  # a picture residents cannot see would not show in a post
        clauses.append(
            "a.is_public AND p.is_published AND (p.publish_at IS NULL OR p.publish_at <= now()) "
            f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL})"
        )
    params: list = []
    if album_id is not None:
        clauses.append("p.album_id = %s")
        params.append(album_id)
    if q.strip():
        clauses.append("(p.title ILIKE %s OR p.alt_text ILIKE %s OR p.caption ILIKE %s OR a.title ILIKE %s)")
        pat = f"%{q.strip()}%"
        params.extend([pat, pat, pat, pat])
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT p.id, p.album_id, p.title, p.alt_text, p.caption, p.credit, p.filename, p.content_type, "
                "p.size_bytes, p.is_published, p.publish_at, p.expires_at, p.sort_order, p.likes_count, "
                "p.uploaded_by, p.created_at, p.updated_at, a.title AS album_title "
                "FROM photo_items p JOIN photo_albums a ON a.id = p.album_id "
                "WHERE {} "
                "ORDER BY p.sort_order ASC, p.id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(" AND ").join(sql.SQL(c) for c in clauses)),
            (*params, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        return [photo_dict(r, r["album_title"]) for r in rows]


_strip_image_metadata = strip_image_metadata


@router.post("/albums/{album_id}/photos", status_code=201)
async def upload_photo(
    album_id: int,
    file: UploadFile = File(...),
    title: str = Form("", max_length=200),
    alt_text: str = Form("", max_length=500),
    caption: str = Form("", max_length=2000),
    credit: str = Form("", max_length=200),
    is_published: bool = Form(True),
    publish_at: str = Form("", max_length=64),
    expires_at: str = Form("", max_length=32),
    set_as_cover: bool = Form(False),
    user: dict = Depends(require_permission("gallery.manage", "blog.manage", "pages.manage")),
):
    require_not_demo_mode("Uploading gallery photos")
    clean_alt = alt_text.strip()
    if not clean_alt:
        raise HTTPException(status_code=400, detail="Alternative (Alt) Text is required for accessibility compliance")
    raw = await file.read(MAX_IMAGE_BYTES + 1)
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Image must be non-empty and under 10 MB")

    def _store_photo(raw: bytes) -> dict:
        detected = detect_safe_image_type(raw)
        if not detected:
            raise HTTPException(status_code=400, detail="Unsupported image format (use PNG, JPEG, GIF, or WebP)")
        ext, ctype = detected
        try:
            raw = _strip_image_metadata(raw, ext, strict=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        pub_ts = parse_optional_timestamp(publish_at) or datetime.now(UTC)
        exp_dt = parse_optional_date(expires_at)

        with pool.connection() as conn:
            alb = conn.execute("SELECT id, title, cover_photo_id FROM photo_albums WHERE id = %s", (album_id,)).fetchone()
            if not alb:
                raise HTTPException(status_code=404, detail="Album not found")

        orig = SAFE_FILE_RE.sub("_", os.path.basename(file.filename or f"photo.{ext}")) or f"photo.{ext}"
        clean_title = title.strip() or os.path.splitext(orig)[0]
        obj_key = tenant_object_key(f"gallery/{album_id}/{uuid.uuid4().hex[:12]}-{orig}")
        with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                locked_alb = conn.execute(
                    "SELECT id, cover_photo_id FROM photo_albums WHERE id = %s FOR UPDATE",
                    (album_id,),
                ).fetchone()
                if not locked_alb:
                    raise HTTPException(status_code=404, detail="Album not found")
                row = returned_row(conn.execute(
                    sql.SQL(
                        "INSERT INTO photo_items "
                        "(album_id, title, alt_text, caption, credit, object_key, filename, content_type, size_bytes, is_published, publish_at, expires_at, uploaded_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {}"
                    ).format(sql.SQL(PHOTO_COLS)),
                    (
                        album_id,
                        clean_title,
                        clean_alt,
                        caption.strip(),
                        credit.strip(),
                        obj_key,
                        orig,
                        ctype,
                        len(raw),
                        bool(is_published),
                        pub_ts,
                        exp_dt,
                        user["username"],
                    ),
                ))
                if set_as_cover or locked_alb["cover_photo_id"] is None:
                    conn.execute("UPDATE photo_albums SET cover_photo_id = %s, updated_at = now() WHERE id = %s", (row["id"], album_id))

        record_audit(user["username"], "gallery.photo_uploaded", "photo_items", row["id"], f"Uploaded '{clean_title}' to album #{album_id}")
        return photo_dict(row, alb["title"])

    return await run_in_threadpool(_store_photo, raw)


@router.patch("/photos/{photo_id}")
def update_photo(photo_id: int, body: PhotoPatch, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Updating gallery photos")
    if body.alt_text is not None and not body.alt_text.strip():
        raise HTTPException(status_code=400, detail="Alternative (Alt) Text cannot be empty")
    pub_ts = parse_optional_timestamp(body.publish_at) if body.publish_at is not None else None
    exp_dt = parse_optional_date(body.expires_at) if body.expires_at is not None else None
    clear_exp = "expires_at" in body.model_fields_set and exp_dt is None
    # Clearing the start date means "show it now"; a photo already showing keeps its date.
    clear_pub = "publish_at" in body.model_fields_set and pub_ts is None

    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL(
                "UPDATE photo_items SET "
                "title = COALESCE(%s, title), "
                "alt_text = COALESCE(%s, alt_text), "
                "caption = COALESCE(%s, caption), "
                "credit = COALESCE(%s, credit), "
                "is_published = COALESCE(%s, is_published), "
                "publish_at = CASE WHEN %s THEN LEAST(publish_at, now()) ELSE COALESCE(%s, publish_at) END, "
                "expires_at = CASE WHEN %s THEN NULL ELSE COALESCE(%s, expires_at) END, "
                "sort_order = COALESCE(%s, sort_order), "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(PHOTO_COLS)),
            (
                body.title.strip() if body.title is not None else None,
                body.alt_text.strip() if body.alt_text is not None else None,
                body.caption.strip() if body.caption is not None else None,
                body.credit.strip() if body.credit is not None else None,
                body.is_published,
                clear_pub,
                pub_ts,
                clear_exp,
                exp_dt,
                body.sort_order,
                photo_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Photo not found")
        alb = conn.execute("SELECT title FROM photo_albums WHERE id = %s", (row["album_id"],)).fetchone()
    record_audit(user["username"], "gallery.photo_updated", "photo_items", photo_id, f"Updated photo '{row['title']}'")
    return photo_dict(row, alb[0] if alb else "")


@router.delete("/photos/{photo_id}")
def delete_photo(photo_id: int, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Deleting gallery photos")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("DELETE FROM photo_items WHERE id = %s RETURNING object_key, title, album_id", (photo_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Photo not found")
        conn.execute(
            "UPDATE photo_albums SET cover_photo_id = NULL WHERE id = %s AND cover_photo_id = %s",
            (row["album_id"], photo_id),
        )
    if row["object_key"]:
        try:
            document_storage().remove_object(document_bucket(), row["object_key"])
        except Exception:
            logger.warning("Could not delete a stored photo", exc_info=True)
    record_audit(user["username"], "gallery.photo_deleted", "photo_items", photo_id, f"Deleted photo '{row['title']}'")
    return {"deleted": True, "id": photo_id}
