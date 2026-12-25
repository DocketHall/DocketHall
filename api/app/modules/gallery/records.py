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

"""How an album and a photo are read from their rows, and the limits on a photo file."""
from __future__ import annotations

import re

from ...civic_time import CITY_TODAY_SQL
from ...rows import Conn

MAX_IMAGE_BYTES = 10 * 1024 * 1024
SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")


def photo_dict(r, album_title: str = "", *, public_only: bool = False) -> dict:
    pid = r["id"]
    out = {
        "id": pid,
        "album_id": r["album_id"],
        "album_title": album_title,
        "title": r["title"],
        "alt_text": r["alt_text"],
        "caption": r["caption"],
        "credit": r["credit"],
        "filename": r["filename"],
        "content_type": r["content_type"],
        "size_bytes": r["size_bytes"],
        "is_published": bool(r["is_published"]),
        "publish_at": r["publish_at"].isoformat() if r["publish_at"] else None,
        "expires_at": r["expires_at"].isoformat() if r["expires_at"] else None,
        "sort_order": r["sort_order"],
        "likes_count": r["likes_count"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "image_url": f"/api/gallery/public/photos/{pid}/image",
    }
    if not public_only:
        out["uploaded_by"] = r["uploaded_by"]
    return out


PHOTO_COLS = (
    "id, album_id, title, alt_text, caption, credit, filename, content_type, "
    "size_bytes, is_published, publish_at, expires_at, sort_order, likes_count, "
    "uploaded_by, created_at, updated_at"
)


def album_dict(conn: Conn, r, *, public_only: bool = False, photo_count: int | None = None, first_photo_id: int | None = None) -> dict:
    aid = r["id"]
    cover_id = r["cover_photo_id"]
    if "photo_count" in r.keys():  # noqa: SIM118 - a Row is a tuple, so `in r` searches the values
        resolved_count = int(r["photo_count"] or 0)
        resolved_first = r["first_photo_id"]
    elif photo_count is not None:
        resolved_count = photo_count
        resolved_first = first_photo_id
    else:
        if public_only:
            count_row = conn.execute(
                "SELECT COUNT(*) AS photo_count, MIN(id) AS first_photo_id FROM photo_items "
                "WHERE album_id = %s AND is_published = TRUE AND publish_at <= now() "
                f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})",
                (aid,),
            ).fetchone()
        else:
            count_row = conn.execute(
                "SELECT COUNT(*) AS photo_count, MIN(id) AS first_photo_id FROM photo_items WHERE album_id = %s",
                (aid,),
            ).fetchone()
        resolved_count = int(count_row["photo_count"] or 0) if count_row else 0
        resolved_first = count_row["first_photo_id"] if count_row else None
    # Public queries already resolve a cover that visitors are allowed to see.
    effective_cover = resolved_first if public_only else (cover_id or resolved_first)
    out = {
        "id": aid,
        "slug": r["slug"],
        "title": r["title"],
        "description": r["description"],
        "cover_photo_id": cover_id,
        "cover_image_url": f"/api/gallery/public/photos/{effective_cover}/image" if effective_cover else "",
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "allow_likes": bool(r["allow_likes"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "photo_count": resolved_count,
    }
    if not public_only:
        out["created_by"] = r["created_by"]
    return out


ALBUM_COLS = (
    "id, slug, title, description, cover_photo_id, sort_order, "
    "is_public, allow_likes, created_by, created_at, updated_at"
)
ALBUM_COLS_A = (
    "a.id, a.slug, a.title, a.description, a.cover_photo_id, a.sort_order, "
    "a.is_public, a.allow_likes, a.created_by, a.created_at, a.updated_at"
)
