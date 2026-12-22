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

from datetime import date, datetime, timezone
import io
import os
import re
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from .agendas import _bucket, _storage
from .audit import record_audit
from .auth import current_user, db_user_id, has_permission, require_not_demo_mode, require_permission
from .blog_utils import detect_safe_image_type, strip_image_metadata
from .civic_time import CITY_TODAY_SQL
from .db import pool
from .public_limits import within_limit
from .rate_limit import get_client_ip
from .registry import require_public_card_enabled
from .storage import get_object_or_404, read_object_limited, staged_object
from .tenancy import tenant_object_key

router = APIRouter(prefix="/api/gallery", tags=["gallery"])

_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_SLUG_RE = re.compile(r"[^a-z0-9]+")

SCHEMA = """
CREATE TABLE IF NOT EXISTS photo_albums (
    id              BIGSERIAL PRIMARY KEY,
    slug            TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    cover_photo_id  BIGINT,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    is_public       BOOLEAN NOT NULL DEFAULT TRUE,
    allow_likes     BOOLEAN NOT NULL DEFAULT TRUE,
    created_by      TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS photo_albums_public_idx ON photo_albums(is_public, sort_order, id);

CREATE TABLE IF NOT EXISTS photo_items (
    id              BIGSERIAL PRIMARY KEY,
    album_id        BIGINT NOT NULL REFERENCES photo_albums(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    alt_text        TEXT NOT NULL,
    caption         TEXT NOT NULL DEFAULT '',
    credit          TEXT NOT NULL DEFAULT '',
    object_key      TEXT NOT NULL,
    filename        TEXT NOT NULL DEFAULT '',
    content_type    TEXT NOT NULL DEFAULT 'image/jpeg',
    size_bytes      INTEGER NOT NULL DEFAULT 0,
    is_published    BOOLEAN NOT NULL DEFAULT TRUE,
    publish_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      DATE,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    likes_count     INTEGER NOT NULL DEFAULT 0,
    uploaded_by     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS photo_items_album_idx ON photo_items(album_id, sort_order, id);
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute(SCHEMA)


def _slugify(text: str) -> str:
    base = _SLUG_RE.sub("-", (text or "").lower()).strip("-")
    return base[:64] or f"album-{uuid.uuid4().hex[:6]}"


def _unique_album_slug(conn, title: str, exclude_id: int | None = None) -> str:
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
        candidate = f"{base[:58]}-{suffix}"
        suffix += 1


def _parse_optional_ts(val: str | None) -> datetime | None:
    if val is None or not str(val).strip():
        return None
    s = str(val).strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid datetime format '{s}'") from exc


def _parse_optional_date(val: str | None) -> date | None:
    if val is None or not str(val).strip():
        return None
    s = str(val).strip()
    try:
        return date.fromisoformat(s)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date format '{s}'; expected YYYY-MM-DD") from exc


def _photo_dict(r, album_title: str = "", *, public_only: bool = False) -> dict:
    pid = r[0]
    out = {
        "id": pid,
        "album_id": r[1],
        "album_title": album_title,
        "title": r[2],
        "alt_text": r[3],
        "caption": r[4],
        "credit": r[5],
        "filename": r[6],
        "content_type": r[7],
        "size_bytes": r[8],
        "is_published": bool(r[9]),
        "publish_at": r[10].isoformat() if r[10] else None,
        "expires_at": r[11].isoformat() if r[11] else None,
        "sort_order": r[12],
        "likes_count": r[13],
        "created_at": r[15].isoformat() if r[15] else None,
        "updated_at": r[16].isoformat() if r[16] else None,
        "image_url": f"/api/gallery/public/photos/{pid}/image",
    }
    if not public_only:
        out["uploaded_by"] = r[14]
    return out


_PHOTO_COLS = (
    "id, album_id, title, alt_text, caption, credit, filename, content_type, "
    "size_bytes, is_published, publish_at, expires_at, sort_order, likes_count, "
    "uploaded_by, created_at, updated_at"
)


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


def _album_dict(conn, r, *, public_only: bool = False, photo_count: int | None = None, first_photo_id: int | None = None) -> dict:
    aid = r[0]
    cover_id = r[4]
    if len(r) >= 13:
        resolved_count = int(r[11] or 0)
        resolved_first = r[12]
    elif photo_count is not None:
        resolved_count = photo_count
        resolved_first = first_photo_id
    else:
        if public_only:
            count_row = conn.execute(
                "SELECT COUNT(*), MIN(id) FROM photo_items "
                "WHERE album_id = %s AND is_published = TRUE AND publish_at <= now() "
                f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})",
                (aid,),
            ).fetchone()
        else:
            count_row = conn.execute(
                "SELECT COUNT(*), MIN(id) FROM photo_items WHERE album_id = %s",
                (aid,),
            ).fetchone()
        resolved_count = int(count_row[0] or 0) if count_row else 0
        resolved_first = count_row[1] if count_row else None
    # Public queries already resolve a cover that visitors are allowed to see.
    effective_cover = resolved_first if public_only else (cover_id or resolved_first)
    out = {
        "id": aid,
        "slug": r[1],
        "title": r[2],
        "description": r[3],
        "cover_photo_id": cover_id,
        "cover_image_url": f"/api/gallery/public/photos/{effective_cover}/image" if effective_cover else "",
        "sort_order": r[5],
        "is_public": bool(r[6]),
        "allow_likes": bool(r[7]),
        "created_at": r[9].isoformat() if r[9] else None,
        "updated_at": r[10].isoformat() if r[10] else None,
        "photo_count": resolved_count,
    }
    if not public_only:
        out["created_by"] = r[8]
    return out


_ALBUM_COLS = (
    "id, slug, title, description, cover_photo_id, sort_order, "
    "is_public, allow_likes, created_by, created_at, updated_at"
)
_ALBUM_COLS_A = (
    "a.id, a.slug, a.title, a.description, a.cover_photo_id, a.sort_order, "
    "a.is_public, a.allow_likes, a.created_by, a.created_at, a.updated_at"
)


# ------------------------------------------------------------------ Public API
@router.get("/public/albums", dependencies=[Depends(require_public_card_enabled("gallery"))])
def list_public_albums():
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {}, COUNT(p.id), COALESCE(MAX(p.id) FILTER (WHERE p.id = a.cover_photo_id), MIN(p.id)) "
                "FROM photo_albums a "
                "LEFT JOIN photo_items p ON p.album_id = a.id "
                "AND p.is_published = TRUE AND p.publish_at <= now() "
                f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
                "WHERE a.is_public = TRUE "
                "GROUP BY a.id "
                "ORDER BY a.sort_order ASC, a.id DESC"
            ).format(sql.SQL(_ALBUM_COLS_A))
        ).fetchall()
        return [_album_dict(conn, r, public_only=True) for r in rows]


@router.get("/public/albums/{album_ref}", dependencies=[Depends(require_public_card_enabled("gallery"))])
def get_public_album(album_ref: str, offset: int = Query(0, ge=0)):
    ref = album_ref.strip()
    with pool.connection() as conn:
        if ref.isdigit():
            row = conn.execute(
                sql.SQL(
                    "SELECT {}, COUNT(p.id), COALESCE(MAX(p.id) FILTER (WHERE p.id = a.cover_photo_id), MIN(p.id)) "
                    "FROM photo_albums a "
                    "LEFT JOIN photo_items p ON p.album_id = a.id "
                    "AND p.is_published = TRUE AND p.publish_at <= now() "
                    f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
                    "WHERE a.id = %s AND a.is_public = TRUE GROUP BY a.id"
                ).format(sql.SQL(_ALBUM_COLS_A)),
                (int(ref),),
            ).fetchone()
        else:
            row = conn.execute(
                sql.SQL(
                    "SELECT {}, COUNT(p.id), COALESCE(MAX(p.id) FILTER (WHERE p.id = a.cover_photo_id), MIN(p.id)) "
                    "FROM photo_albums a "
                    "LEFT JOIN photo_items p ON p.album_id = a.id "
                    "AND p.is_published = TRUE AND p.publish_at <= now() "
                    f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
                    "WHERE a.slug = %s AND a.is_public = TRUE GROUP BY a.id"
                ).format(sql.SQL(_ALBUM_COLS_A)),
                (ref,),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Photo album not found")
        album = _album_dict(conn, row, public_only=True)
        photos = conn.execute(
            sql.SQL(
                "SELECT {} FROM photo_items "
                "WHERE album_id = %s AND is_published = TRUE AND publish_at <= now() "
                f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) "
                "ORDER BY sort_order ASC, id ASC LIMIT 500 OFFSET %s"
            ).format(sql.SQL(_PHOTO_COLS)),
            (row[0], offset),
        ).fetchall()
        album["photos"] = [_photo_dict(p, album["title"], public_only=True) for p in photos]
        return album


@router.get("/public/photos/{photo_id}/image")
def get_photo_image(photo_id: int, request: Request):
    user = current_user(request)
    is_mgr = bool(user and has_permission(user, "gallery.manage"))
    from .registry import is_public_card_enabled
    card_public = any(is_public_card_enabled(card) for card in ("gallery", "blog", "pages"))
    if not is_mgr and not card_public:
        raise HTTPException(status_code=404, detail="Photo not found")
    with pool.connection() as conn:
        if is_mgr:
            row = conn.execute(
                "SELECT p.object_key, p.content_type, p.filename, "
                "       (a.is_public AND p.is_published "
                "        AND (p.publish_at IS NULL OR p.publish_at <= now()) "
                f"        AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL})) "
                "FROM photo_items p JOIN photo_albums a ON a.id = p.album_id "
                "WHERE p.id = %s",
                (photo_id,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT p.object_key, p.content_type, p.filename, TRUE "
                "FROM photo_items p JOIN photo_albums a ON a.id = p.album_id "
                "WHERE p.id = %s AND a.is_public = TRUE AND p.is_published = TRUE "
                "  AND (p.publish_at IS NULL OR p.publish_at <= now()) "
                f"  AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL})",
                (photo_id,),
            ).fetchone()
    if not row or not row[0]:
        raise HTTPException(status_code=404, detail="Photo not found")
    obj = get_object_or_404(_bucket(), row[0], detail="Photo file not found in storage")
    try:
        raw = read_object_limited(obj, _MAX_IMAGE_BYTES, detail="Photo exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()
    safe_fn = _SAFE_FILE_RE.sub("_", row[2] or f"photo-{photo_id}.jpg").strip("._") or f"photo-{photo_id}.jpg"
    detected = detect_safe_image_type(raw)
    media_type = detected[1] if detected else "application/octet-stream"
    disp = "inline" if detected else "attachment"
    is_public_visible = bool(card_public and row[3])
    cache_hdr = "public, max-age=300, stale-while-revalidate=600" if is_public_visible else "private, no-store"
    return Response(
        content=raw,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": cache_hdr,
            "Vary": "Host, Cookie",
        },
    )


@router.post("/public/photos/{photo_id}/like", dependencies=[Depends(require_public_card_enabled("gallery"))])
def like_public_photo(photo_id: int, request: Request):
    uid = db_user_id(current_user(request))
    who = f"user:{uid}" if uid else f"ip:{get_client_ip(request)}"
    # A repeat like from the same person gets the current count back and is not added to it.
    counted = within_limit(f"gallery_like:{photo_id}", who, 1, 3600)
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE photo_items p SET likes_count = p.likes_count + %s "
            "FROM photo_albums a "
            "WHERE p.id = %s AND p.album_id = a.id AND a.is_public = TRUE AND a.allow_likes = TRUE "
            "AND p.is_published = TRUE AND p.publish_at <= now() "
            f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
            "RETURNING p.id, p.likes_count",
            (1 if counted else 0, photo_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Photo not found or likes disabled")
    return {"id": row[0], "likes_count": row[1]}


# ------------------------------------------------------------------ Staff API
@router.get("/albums")
def list_albums(_: dict = Depends(require_permission("gallery.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {}, COUNT(p.id), MIN(p.id) "
                "FROM photo_albums a "
                "LEFT JOIN photo_items p ON p.album_id = a.id "
                "GROUP BY a.id "
                "ORDER BY a.sort_order ASC, a.id DESC"
            ).format(sql.SQL(_ALBUM_COLS_A))
        ).fetchall()
        return [_album_dict(conn, r) for r in rows]


@router.post("/albums", status_code=201)
def create_album(body: AlbumIn, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Creating photo albums")
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Album title is required")
    with pool.connection() as conn:
        row = None
        for attempt in range(5):
            slug = _unique_album_slug(conn, title) if attempt == 0 else f"{_slugify(title)[:56]}-{uuid.uuid4().hex[:6]}"
            try:
                with conn.transaction():
                    row = conn.execute(
                        sql.SQL(
                            "INSERT INTO photo_albums (slug, title, description, sort_order, is_public, allow_likes, created_by) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {}"
                        ).format(sql.SQL(_ALBUM_COLS)),
                        (slug, title, body.description.strip(), int(body.sort_order), bool(body.is_public), bool(body.allow_likes), user["username"]),
                    ).fetchone()
                break
            except UniqueViolation:
                continue
        if row is None:
            raise HTTPException(status_code=409, detail="Album slug already exists")
        album = _album_dict(conn, row, photo_count=0, first_photo_id=None)
    record_audit(user["username"], "gallery.album_created", "photo_albums", row[0], f"Created album '{title}'")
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
            ).format(sql.SQL(_ALBUM_COLS)),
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
        album = _album_dict(conn, row)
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
            _storage().remove_object(_bucket(), k)
        except Exception:
            pass
    record_audit(user["username"], "gallery.album_deleted", "photo_albums", album_id, f"Deleted album '{row[0]}'")
    return {"deleted": True, "id": album_id}


@router.get("/photos")
def list_photos(
    album_id: int | None = Query(None),
    q: str = Query("", max_length=120),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("gallery.manage", "blog.manage", "pages.manage", "notices.manage")),
):
    """List gallery photos for management and for picking images inside Blog Posts / City Pages."""
    clauses = ["1=1"]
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
                "p.uploaded_by, p.created_at, p.updated_at, a.title "
                "FROM photo_items p JOIN photo_albums a ON a.id = p.album_id "
                "WHERE {} "
                "ORDER BY p.sort_order ASC, p.id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(" AND ").join(sql.SQL(c) for c in clauses)),
            (*params, limit, offset),
        ).fetchall()
        return [_photo_dict(r[:17], r[17]) for r in rows]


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
    raw = await file.read(_MAX_IMAGE_BYTES + 1)
    if not raw or len(raw) > _MAX_IMAGE_BYTES:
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
        pub_ts = _parse_optional_ts(publish_at) or datetime.now(timezone.utc)
        exp_dt = _parse_optional_date(expires_at)

        with pool.connection() as conn:
            alb = conn.execute("SELECT id, title, cover_photo_id FROM photo_albums WHERE id = %s", (album_id,)).fetchone()
            if not alb:
                raise HTTPException(status_code=404, detail="Album not found")

        orig = _SAFE_FILE_RE.sub("_", os.path.basename(file.filename or f"photo.{ext}")) or f"photo.{ext}"
        clean_title = title.strip() or os.path.splitext(orig)[0]
        obj_key = tenant_object_key(f"gallery/{album_id}/{uuid.uuid4().hex[:12]}-{orig}")
        with staged_object(_storage(), _bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):
            with pool.connection() as conn, conn.transaction():
                locked_alb = conn.execute(
                    "SELECT id, cover_photo_id FROM photo_albums WHERE id = %s FOR UPDATE",
                    (album_id,),
                ).fetchone()
                if not locked_alb:
                    raise HTTPException(status_code=404, detail="Album not found")
                row = conn.execute(
                    sql.SQL(
                        "INSERT INTO photo_items "
                        "(album_id, title, alt_text, caption, credit, object_key, filename, content_type, size_bytes, is_published, publish_at, expires_at, uploaded_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {}"
                    ).format(sql.SQL(_PHOTO_COLS)),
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
                ).fetchone()
                if set_as_cover or locked_alb[1] is None:
                    conn.execute("UPDATE photo_albums SET cover_photo_id = %s, updated_at = now() WHERE id = %s", (row[0], album_id))

        record_audit(user["username"], "gallery.photo_uploaded", "photo_items", row[0], f"Uploaded '{clean_title}' to album #{album_id}")
        return _photo_dict(row, alb[1])

    return await run_in_threadpool(_store_photo, raw)


@router.patch("/photos/{photo_id}")
def update_photo(photo_id: int, body: PhotoPatch, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Updating gallery photos")
    if body.alt_text is not None and not body.alt_text.strip():
        raise HTTPException(status_code=400, detail="Alternative (Alt) Text cannot be empty")
    pub_ts = _parse_optional_ts(body.publish_at) if body.publish_at is not None else None
    exp_dt = _parse_optional_date(body.expires_at) if body.expires_at is not None else None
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
            ).format(sql.SQL(_PHOTO_COLS)),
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
        alb = conn.execute("SELECT title FROM photo_albums WHERE id = %s", (row[1],)).fetchone()
    record_audit(user["username"], "gallery.photo_updated", "photo_items", photo_id, f"Updated photo '{row[2]}'")
    return _photo_dict(row, alb[0] if alb else "")


@router.delete("/photos/{photo_id}")
def delete_photo(photo_id: int, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Deleting gallery photos")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("DELETE FROM photo_items WHERE id = %s RETURNING object_key, title, album_id", (photo_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Photo not found")
        conn.execute(
            "UPDATE photo_albums SET cover_photo_id = NULL WHERE id = %s AND cover_photo_id = %s",
            (row[2], photo_id),
        )
    if row[0]:
        try:
            _storage().remove_object(_bucket(), row[0])
        except Exception:
            pass
    record_audit(user["username"], "gallery.photo_deleted", "photo_items", photo_id, f"Deleted photo '{row[1]}'")
    return {"deleted": True, "id": photo_id}
