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

from fastapi import APIRouter, Depends, Query, Request, Response

from ...auth.sessions import current_user, in_person, db_user_id
from ...auth.roles import has_permission
from ...refusals import NotFound
from ...storage.images import detect_safe_image_type
from ...db import pool
from ...limits.public_limits import within_limit
from ...limits.rate_limit import get_client_ip
from ...registry import is_public_card_enabled, require_public_card_enabled
from ...storage import WEB_PICTURE, open_stored_file, StoredFileResponse
from . import queries
from .answers import PhotoLikesOut, PublicAlbumOut, PublicAlbumPageOut
from .records import SAFE_FILE_RE, album_dict, photo_dict

router = APIRouter(prefix="/api/gallery", tags=["gallery"])


@router.get(
    "/public/albums", dependencies=[Depends(require_public_card_enabled("gallery"))],
    response_model=list[PublicAlbumOut],
    response_model_exclude_unset=True,
)
def list_public_albums():
    with pool.connection() as conn:
        rows = queries.public_albums(conn)
        return [album_dict(conn, r, public_only=True) for r in rows]


@router.get(
    "/public/albums/{album_ref}", dependencies=[Depends(require_public_card_enabled("gallery"))],
    response_model=PublicAlbumPageOut,
    response_model_exclude_unset=True,
)
def get_public_album(album_ref: str, offset: int = Query(0, ge=0)):
    ref = album_ref.strip()
    with pool.connection() as conn:
        row = queries.public_album(conn, ref)
        if not row:
            raise NotFound("Photo album not found")
        album = album_dict(conn, row, public_only=True)
        photos = queries.photos_on_show(conn, row["id"], offset)
        album["photos"] = [photo_dict(p, album["title"], public_only=True) for p in photos]
        return album


@router.get("/public/photos/{photo_id}/image", response_class=Response)
def get_photo_image(photo_id: int, request: Request):
    user = current_user(request)
    is_mgr = bool(user and has_permission(user, "gallery.manage"))
    card_public = any(is_public_card_enabled(card) for card in ("gallery", "blog", "pages"))
    if not is_mgr and not card_public:
        raise NotFound("Photo not found")
    with pool.connection() as conn:
        row = queries.photo_file(conn, photo_id)
    if row and not (is_mgr or row["is_public_now"]):
        raise NotFound("Photo not found")
    if not row or not row["object_key"]:
        raise NotFound("Photo not found")
    stored = open_stored_file(
        row["object_key"], WEB_PICTURE.max_bytes,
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
    uid = db_user_id(in_person(current_user(request)))
    who = f"user:{uid}" if uid else get_client_ip(request)
    # A repeat like from the same person gets the current count back and is not added to it.
    counted = within_limit(f"gallery_like:{photo_id}", who, 1, 3600)
    with pool.connection() as conn:
        row = queries.add_likes(conn, photo_id, 1 if counted else 0)
    if not row:
        raise NotFound("Photo not found or likes disabled")
    return {"id": row["id"], "likes_count": row["likes_count"]}
