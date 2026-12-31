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

from datetime import datetime, UTC
import io
import os
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from ...refusals import Conflict, NotFound, Refusal
from ...subscriptions.announcements import ask_to_show
from ...registry.file_use import remove_unused_files
from ...values.bounded_types import RequiredText
from ...values.dates import parse_optional_date, parse_optional_timestamp
from ...audit import record_audit
from ...auth.sessions import require_permission
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...storage.images import clean_picture
from ...values.civic_time import require_day_on_show
from ...db import pool
from ...values.slugs import slugify
from ...storage import WEB_PICTURE, document_bucket, document_storage, read_upload, staged_object
from ...tenancy import tenant_object_key
from ...answers.paging import Search, cut_page
from ...db.rows import Conn
from ...saving.two_editors import ask_before_overwriting
from . import queries
from .records import SAFE_FILE_RE, album_dict, photo_dict
from ...answers import DeletedOut
from .staff_answers import GalleryAlbumOut, GalleryPhotoOut

router = APIRouter(prefix="/api/gallery", tags=["gallery"])

def _slugify(text: str) -> str:
    return slugify(text, max_len=64) or f"album-{uuid.uuid4().hex[:6]}"


def _unique_album_slug(conn: Conn, title: str, exclude_id: int | None = None) -> str:
    base = _slugify(title)
    candidate = base
    suffix = 2
    while True:
        taken_by = queries.album_with_slug(conn, candidate)
        if taken_by is None or taken_by == exclude_id:
            return candidate
        candidate = f"{base[:58].rstrip('-')}-{suffix}"
        suffix += 1


class AlbumIn(BaseModel):
    title: RequiredText = Field(..., max_length=200)
    description: str = Field("", max_length=5000)
    sort_order: int = 0
    is_public: bool = True
    allow_likes: bool = True


class AlbumPatch(BaseModel):
    title: RequiredText | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=5000)
    cover_photo_id: int | None = None
    sort_order: int | None = None
    is_public: bool | None = None
    allow_likes: bool | None = None


class PhotoPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    alt_text: RequiredText | None = Field(None, max_length=500)
    caption: str | None = Field(None, max_length=2000)
    credit: str | None = Field(None, max_length=200)
    is_published: bool | None = None
    publish_at: str | None = Field(None, max_length=64)
    expires_at: str | None = Field(None, max_length=32)
    sort_order: int | None = None


# ------------------------------------------------------------------ Staff API
@router.get("/albums", response_model=list[GalleryAlbumOut], response_model_exclude_unset=True)
def list_albums(_: dict = Depends(require_permission("gallery.manage"))):
    with pool.connection() as conn:
        return [album_dict(conn, r) for r in queries.albums(conn)]


@router.post("/albums", status_code=201, response_model=GalleryAlbumOut, response_model_exclude_unset=True)
def create_album(body: AlbumIn, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Creating photo albums")
    title = body.title.strip()
    with pool.connection() as conn:
        row = None
        for attempt in range(5):
            slug = _unique_album_slug(conn, title) if attempt == 0 else f"{_slugify(title)[:56].rstrip('-')}-{uuid.uuid4().hex[:6]}"
            try:
                with conn.transaction():
                    row = queries.insert_album(conn, {
                        "slug": slug,
                        "title": title,
                        "description": body.description.strip(),
                        "sort_order": int(body.sort_order),
                        "is_public": bool(body.is_public),
                        "allow_likes": bool(body.allow_likes),
                        "created_by": user["username"],
                    })
                break
            except UniqueViolation:
                continue
        if row is None:
            raise Conflict("Album slug already exists")
        album = album_dict(conn, row, photo_count=0, first_photo_id=None)
        record_audit(user["username"], "gallery.album_created", "photo_albums", row["id"], f"Created album '{title}'", conn=conn)
    return album


@router.patch("/albums/{album_id}", response_model=GalleryAlbumOut, response_model_exclude_unset=True)
def update_album(album_id: int, body: AlbumPatch, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Updating photo albums")
    with pool.connection() as conn:
        existing = queries.lock_album_to_edit(conn, album_id)
        if not existing:
            raise NotFound("Album not found")
        ask_before_overwriting(conn, "photo_albums", body.model_dump(exclude_none=True), {"id": album_id})
        if body.cover_photo_id is not None and not queries.photo_is_in_album(conn, body.cover_photo_id, album_id):
            raise Refusal("Cover photo must belong to this album")
        row = queries.change_album(
            conn, album_id,
            title=body.title.strip() if body.title is not None else None,
            description=body.description.strip() if body.description is not None else None,
            set_cover="cover_photo_id" in body.model_fields_set,
            cover_photo_id=body.cover_photo_id,
            sort_order=body.sort_order,
            is_public=body.is_public,
            allow_likes=body.allow_likes,
        )
        album = album_dict(conn, row)
        if album["is_public"] and not existing["is_public"]:
            photos = queries.count_photos_on_show(conn, album_id)
            ask_to_show(f"the album “{album['title']}”", photos, "photo")
        record_audit(user["username"], "gallery.album_updated", "photo_albums", album_id, f"Updated album '{album['title']}'", conn=conn)
    return album


@router.delete("/albums/{album_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_album(album_id: int, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Deleting photo albums")
    with pool.connection() as conn, conn.transaction():
        if not queries.lock_album_to_delete(conn, album_id):
            raise NotFound("Album not found")
        keys = queries.photo_keys(conn, album_id)
        row = queries.delete_album(conn, album_id)
        if not row:
            raise NotFound("Album not found")
        record_audit(user["username"], "gallery.album_deleted", "photo_albums", album_id, f"Deleted album '{row['title']}'", conn=conn)
    remove_unused_files(keys)
    return {"deleted": True, "id": album_id}


@router.get("/photos", response_model=list[GalleryPhotoOut], response_model_exclude_unset=True)
def list_photos(
    response: Response,
    album_id: int | None = Query(None),
    q: Search = "",
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: dict = Depends(require_permission("gallery.manage", "blog.manage", "pages.manage", "notices.manage")),
):
    """List gallery photos for management and for picking images inside Blog Posts / City Pages."""
    # A picture residents cannot see would not show in a post.
    public_only = not has_permission(user, "gallery.manage")
    with pool.connection() as conn:
        rows = queries.photos(conn, album_id=album_id, words=q, public_only=public_only, limit=limit + 1, offset=offset)
        rows = cut_page(response, rows, limit, offset)
        return [photo_dict(r, r["album_title"]) for r in rows]


@router.post(
    "/albums/{album_id}/photos", status_code=201, response_model=GalleryPhotoOut, response_model_exclude_unset=True,
)
def upload_photo(
    album_id: int,
    file: UploadFile = File(...),
    title: str = Form("", max_length=200),
    alt_text: RequiredText = Form(..., max_length=500),
    caption: str = Form("", max_length=2000),
    credit: str = Form("", max_length=200),
    is_published: bool = Form(True),
    publish_at: str = Form("", max_length=64),
    expires_at: str = Form("", max_length=32),
    set_as_cover: bool = Form(False),
    user: dict = Depends(require_permission("gallery.manage")),
):
    require_not_demo_mode("Uploading gallery photos")
    raw = read_upload(file, WEB_PICTURE)

    def _store_photo(raw: bytes) -> dict:
        ext, ctype, raw = clean_picture(raw)
        pub_ts = parse_optional_timestamp(publish_at) or datetime.now(UTC)
        exp_dt = parse_optional_date(expires_at, field="expires_at")

        with pool.connection() as conn:
            require_day_on_show(conn, pub_ts, exp_dt)
            alb = queries.album(conn, album_id)
            if not alb:
                raise NotFound("Album not found")

        orig = SAFE_FILE_RE.sub("_", os.path.basename(file.filename or f"photo.{ext}")) or f"photo.{ext}"
        clean_title = title.strip() or os.path.splitext(orig)[0]
        obj_key = tenant_object_key(f"gallery/{album_id}/{uuid.uuid4().hex[:12]}-{orig}")
        with (
            staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype),
            pool.connection() as conn,
            conn.transaction(),
        ):
            locked_alb = queries.lock_album_to_add_photo(conn, album_id)
            if not locked_alb:
                raise NotFound("Album not found")
            row = queries.insert_photo(conn, {
                "album_id": album_id,
                "title": clean_title,
                "alt_text": alt_text,
                "caption": caption.strip(),
                "credit": credit.strip(),
                "object_key": obj_key,
                "filename": orig,
                "content_type": ctype,
                "size_bytes": len(raw),
                "is_published": bool(is_published),
                "publish_at": pub_ts,
                "expires_at": exp_dt,
                "uploaded_by": user["username"],
            })
            if set_as_cover or locked_alb["cover_photo_id"] is None:
                queries.set_cover(conn, album_id, row["id"])

            record_audit(user["username"], "gallery.photo_uploaded", "photo_items", row["id"], f"Uploaded '{clean_title}' to album #{album_id}", conn=conn)
        return photo_dict(row, alb["title"])

    return _store_photo(raw)


@router.patch("/photos/{photo_id}", response_model=GalleryPhotoOut, response_model_exclude_unset=True)
def update_photo(photo_id: int, body: PhotoPatch, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Updating gallery photos")
    pub_ts = parse_optional_timestamp(body.publish_at) if body.publish_at is not None else None
    exp_dt = parse_optional_date(body.expires_at, field="expires_at") if body.expires_at is not None else None
    clear_exp = "expires_at" in body.model_fields_set and exp_dt is None
    # Clearing the start date means "show it now"; a photo already showing keeps its date.
    clear_pub = "publish_at" in body.model_fields_set and pub_ts is None

    with pool.connection() as conn:
        ask_before_overwriting(conn, "photo_items", body.model_dump(exclude_none=True), {"id": photo_id})
        row = queries.change_photo(
            conn, photo_id,
            title=body.title.strip() if body.title is not None else None,
            alt_text=body.alt_text,
            caption=body.caption.strip() if body.caption is not None else None,
            credit=body.credit.strip() if body.credit is not None else None,
            is_published=body.is_published,
            show_now=clear_pub,
            publish_at=pub_ts,
            never_expires=clear_exp,
            expires_at=exp_dt,
            sort_order=body.sort_order,
        )
        if not row:
            raise NotFound("Photo not found")
        if pub_ts or exp_dt:
            require_day_on_show(conn, row["publish_at"], row["expires_at"])
        album_title = queries.album_title(conn, row["album_id"])
        record_audit(user["username"], "gallery.photo_updated", "photo_items", photo_id, f"Updated photo '{row['title']}'", conn=conn)
    return photo_dict(row, album_title)


@router.delete("/photos/{photo_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_photo(photo_id: int, user: dict = Depends(require_permission("gallery.manage"))):
    require_not_demo_mode("Deleting gallery photos")
    with pool.connection() as conn, conn.transaction():
        row = queries.delete_photo(conn, photo_id)
        if not row:
            raise NotFound("Photo not found")
        queries.clear_cover(conn, row["album_id"], photo_id)
        record_audit(user["username"], "gallery.photo_deleted", "photo_items", photo_id, f"Deleted photo '{row['title']}'", conn=conn)
    remove_unused_files([row["object_key"]])
    return {"deleted": True, "id": photo_id}
