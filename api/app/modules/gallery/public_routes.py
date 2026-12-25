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

"""What visitors may see of the gallery: public albums, their photos, and likes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg import sql

from ...auth.sessions import current_user, db_user_id
from ...auth.roles import has_permission
from ...images import detect_safe_image_type
from ...civic_time import CITY_TODAY_SQL
from ...db import pool
from ...public_limits import within_limit
from ...rate_limit import get_client_ip
from ...registry import is_public_card_enabled, require_public_card_enabled
from ...storage import StoredFileResponse, open_stored_file
from .answers import PhotoLikesOut, PublicAlbumOut, PublicAlbumPageOut
from .records import ALBUM_COLS_A, MAX_IMAGE_BYTES, PHOTO_COLS, SAFE_FILE_RE, album_dict, photo_dict

router = APIRouter(prefix="/api/gallery", tags=["gallery"])


@router.get(
    "/public/albums", dependencies=[Depends(require_public_card_enabled("gallery"))],
    response_model=list[PublicAlbumOut],
    response_model_exclude_unset=True,
)
def list_public_albums():
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {}, COUNT(p.id) AS photo_count, COALESCE(MAX(p.id) FILTER (WHERE p.id = a.cover_photo_id), MIN(p.id)) AS first_photo_id "
                "FROM photo_albums a "
                "LEFT JOIN photo_items p ON p.album_id = a.id "
                "AND p.is_published = TRUE AND p.publish_at <= now() "
                f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
                "WHERE a.is_public = TRUE "
                "GROUP BY a.id "
                "ORDER BY a.sort_order ASC, a.id DESC"
            ).format(sql.SQL(ALBUM_COLS_A))
        ).fetchall()
        return [album_dict(conn, r, public_only=True) for r in rows]


@router.get(
    "/public/albums/{album_ref}", dependencies=[Depends(require_public_card_enabled("gallery"))],
    response_model=PublicAlbumPageOut,
    response_model_exclude_unset=True,
)
def get_public_album(album_ref: str, offset: int = Query(0, ge=0)):
    ref = album_ref.strip()
    with pool.connection() as conn:
        if ref.isdigit():
            row = conn.execute(
                sql.SQL(
                    "SELECT {}, COUNT(p.id) AS photo_count, COALESCE(MAX(p.id) FILTER (WHERE p.id = a.cover_photo_id), MIN(p.id)) AS first_photo_id "
                    "FROM photo_albums a "
                    "LEFT JOIN photo_items p ON p.album_id = a.id "
                    "AND p.is_published = TRUE AND p.publish_at <= now() "
                    f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
                    "WHERE a.id = %s AND a.is_public = TRUE GROUP BY a.id"
                ).format(sql.SQL(ALBUM_COLS_A)),
                (int(ref),),
            ).fetchone()
        else:
            row = conn.execute(
                sql.SQL(
                    "SELECT {}, COUNT(p.id) AS photo_count, COALESCE(MAX(p.id) FILTER (WHERE p.id = a.cover_photo_id), MIN(p.id)) AS first_photo_id "
                    "FROM photo_albums a "
                    "LEFT JOIN photo_items p ON p.album_id = a.id "
                    "AND p.is_published = TRUE AND p.publish_at <= now() "
                    f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
                    "WHERE a.slug = %s AND a.is_public = TRUE GROUP BY a.id"
                ).format(sql.SQL(ALBUM_COLS_A)),
                (ref,),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Photo album not found")
        album = album_dict(conn, row, public_only=True)
        photos = conn.execute(
            sql.SQL(
                "SELECT {} FROM photo_items "
                "WHERE album_id = %s AND is_published = TRUE AND publish_at <= now() "
                f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) "
                "ORDER BY sort_order ASC, id ASC LIMIT 500 OFFSET %s"
            ).format(sql.SQL(PHOTO_COLS)),
            (row["id"], offset),
        ).fetchall()
        album["photos"] = [photo_dict(p, album["title"], public_only=True) for p in photos]
        return album


@router.get("/public/photos/{photo_id}/image")
def get_photo_image(photo_id: int, request: Request):
    user = current_user(request)
    is_mgr = bool(user and has_permission(user, "gallery.manage"))
    card_public = any(is_public_card_enabled(card) for card in ("gallery", "blog", "pages"))
    if not is_mgr and not card_public:
        raise HTTPException(status_code=404, detail="Photo not found")
    with pool.connection() as conn:
        if is_mgr:
            row = conn.execute(
                "SELECT p.object_key, p.content_type, p.filename, "
                "       (a.is_public AND p.is_published "
                "        AND (p.publish_at IS NULL OR p.publish_at <= now()) "
                f"        AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL})) AS is_public_now "
                "FROM photo_items p JOIN photo_albums a ON a.id = p.album_id "
                "WHERE p.id = %s",
                (photo_id,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT p.object_key, p.content_type, p.filename, TRUE AS is_public_now "
                "FROM photo_items p JOIN photo_albums a ON a.id = p.album_id "
                "WHERE p.id = %s AND a.is_public = TRUE AND p.is_published = TRUE "
                "  AND (p.publish_at IS NULL OR p.publish_at <= now()) "
                f"  AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL})",
                (photo_id,),
            ).fetchone()
    if not row or not row["object_key"]:
        raise HTTPException(status_code=404, detail="Photo not found")
    stored = open_stored_file(
        row["object_key"], MAX_IMAGE_BYTES,
        missing="Photo file not found in storage", too_large="Photo exceeds size limit",
    )
    safe_fn = SAFE_FILE_RE.sub("_", row["filename"] or f"photo-{photo_id}.jpg").strip("._") or f"photo-{photo_id}.jpg"
    detected = detect_safe_image_type(stored.head)
    media_type = detected[1] if detected else "application/octet-stream"
    disp = "inline" if detected else "attachment"
    is_public_visible = bool(card_public and row["is_public_now"])
    cache_hdr = "public, max-age=300, stale-while-revalidate=600" if is_public_visible else "private, no-store"
    return StoredFileResponse(
        stored,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": cache_hdr,
            "Vary": "Host, Cookie",
        },
    )


@router.post(
    "/public/photos/{photo_id}/like", dependencies=[Depends(require_public_card_enabled("gallery"))],
    response_model=PhotoLikesOut,
    response_model_exclude_unset=True,
)
def like_public_photo(photo_id: int, request: Request):
    uid = db_user_id(current_user(request))
    who = f"user:{uid}" if uid else get_client_ip(request)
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
    return {"id": row["id"], "likes_count": row["likes_count"]}
