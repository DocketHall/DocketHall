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

"""Municipal Blog categories, rich-text posts, custom header text, RSS feeds, and resident comment moderation."""
from __future__ import annotations

from datetime import date, datetime, timezone
import re
from typing import Annotated, Literal

from fastapi import HTTPException
from psycopg import sql
from pydantic import BaseModel, Field, field_validator

from ..blog_utils import (
    compute_post_status,
    effective_comment_policy,
    post_included_in_rss,
    slugify,
)

_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")



class CategoryIn(BaseModel):
    name: str = Field(..., max_length=500)
    slug: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=20000)
    header_text: str = Field(default="", max_length=20000)
    comment_policy: Literal["disabled", "moderated", "open"] = "moderated"
    allow_subscriptions: bool = True
    rss_policy: Literal["always_ask", "include", "exclude"] = "always_ask"
    show_on_home: bool = True
    sort_order: int = 0
    is_public: bool = True


class CategoryPatch(BaseModel):
    name: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    header_text: str | None = Field(default=None, max_length=20000)
    comment_policy: Literal["disabled", "moderated", "open"] | None = None
    allow_subscriptions: bool | None = None
    rss_policy: Literal["always_ask", "include", "exclude"] | None = None
    show_on_home: bool | None = None
    sort_order: int | None = None
    is_public: bool | None = None


class PostIn(BaseModel):
    category_id: int
    title: str = Field(..., max_length=500)
    slug: str = Field(default="", max_length=120)
    lead_in: str = Field(default="", max_length=20000)
    body: str = Field(default="", max_length=200000)
    tags: list[Annotated[str, Field(max_length=64)]] | Annotated[str, Field(max_length=1000)] = Field(default_factory=list, max_length=50)
    author_name: str = Field(default="", max_length=500)
    is_featured: bool = False
    is_published: bool = False
    publish_at: str | None = Field(default=None, max_length=64)
    expires_at: str | None = Field(default=None, max_length=64)
    include_in_rss: bool = True
    comment_policy_override: Literal["inherit", "disabled", "moderated", "open"] = "inherit"
    notify_subscribers: bool = False

    @field_validator("tags")
    @classmethod
    def _bound_tags(cls, v: list[str] | str) -> list[str] | str:
        if isinstance(v, list) and len(v) > 50:
            raise ValueError("At most 50 tags are allowed")
        if isinstance(v, str) and len(v) > 1000:
            raise ValueError("Tags string exceeds maximum length")
        return v


class PostPatch(BaseModel):
    category_id: int | None = None
    title: str | None = Field(default=None, max_length=500)
    lead_in: str | None = Field(default=None, max_length=20000)
    body: str | None = Field(default=None, max_length=200000)
    tags: list[Annotated[str, Field(max_length=64)]] | Annotated[str, Field(max_length=1000)] | None = Field(default=None, max_length=50)
    author_name: str | None = Field(default=None, max_length=500)
    is_featured: bool | None = None
    is_published: bool | None = None
    publish_at: str | None = Field(default=None, max_length=64)
    expires_at: str | None = Field(default=None, max_length=64)
    include_in_rss: bool | None = None
    comment_policy_override: Literal["inherit", "disabled", "moderated", "open"] | None = None
    notify_subscribers: bool = False

    @field_validator("tags")
    @classmethod
    def _bound_tags(cls, v: list[str] | str | None) -> list[str] | str | None:
        if isinstance(v, list) and len(v) > 50:
            raise ValueError("At most 50 tags are allowed")
        if isinstance(v, str) and len(v) > 1000:
            raise ValueError("Tags string exceeds maximum length")
        return v


class CommentIn(BaseModel):
    author_name: str = Field(..., max_length=120)
    author_email: str = Field(default="", max_length=254)
    body: str = Field(..., max_length=4000)
    website: str = Field(default="", max_length=200)


class CommentModerateIn(BaseModel):
    status: Literal["pending", "approved", "rejected"]


def _unique_slug(conn, table: str, raw: str, fallback: str, exclude_id: int | None = None) -> str:
    base = slugify(raw, fallback=fallback, max_len=64)
    candidate = base
    n = 2
    while True:
        if exclude_id is not None:
            hit = conn.execute(
                sql.SQL("SELECT 1 FROM {} WHERE slug = %s AND id <> %s").format(sql.Identifier(table)),
                (candidate, exclude_id),
            ).fetchone()
        else:
            hit = conn.execute(
                sql.SQL("SELECT 1 FROM {} WHERE slug = %s").format(sql.Identifier(table)),
                (candidate,),
            ).fetchone()
        if not hit:
            return candidate
        suffix = f"-{n}"
        candidate = f"{base[: max(1, 64 - len(suffix))]}{suffix}"
        n += 1


def _parse_publish_at(raw: str | None) -> datetime | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    if len(s) == 10:
        try:
            d = date.fromisoformat(s)
            return datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid publish date '{s}'; expected ISO date or datetime")
    normalized = s[:-1] + "+00:00" if s.endswith("Z") else s
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid publish date '{s}'; expected ISO date or datetime")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _parse_expires_at(raw: str | None) -> date | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid stop date '{s}'; expected YYYY-MM-DD")


def _row_to_category(r, post_count: int = 0, published_count: int = 0) -> dict:
    has_img = bool(r[5])
    return {
        "id": r[0],
        "slug": r[1],
        "name": r[2],
        "description": r[3],
        "header_text": r[4],
        "has_image": has_img,
        "image_url": f"/api/blog/public/categories/{r[0]}/image" if has_img else "",
        "image_filename": r[6],
        "comment_policy": r[7],
        "allow_subscriptions": bool(r[8]),
        "rss_policy": r[9],
        "show_on_home": bool(r[10]),
        "sort_order": r[11],
        "is_public": bool(r[12]),
        "created_at": r[13].isoformat() if r[13] else None,
        "updated_at": r[14].isoformat() if r[14] else None,
        "post_count": post_count,
        "published_count": published_count,
    }


_CAT_COLS = (
    "id, slug, name, description, header_text, image_key, image_filename, "
    "comment_policy, allow_subscriptions, rss_policy, show_on_home, sort_order, "
    "is_public, created_at, updated_at"
)

_POST_JOIN_COLS = (
    "p.id, p.category_id, p.slug, p.title, p.lead_in, p.body, p.tags, p.author_name, "
    "p.image_key, p.image_filename, p.is_featured, p.is_published, p.publish_at, p.expires_at, "
    "p.include_in_rss, p.comment_policy_override, p.created_by, p.created_at, p.updated_at, "
    "c.slug, c.name, c.comment_policy, c.rss_policy, c.allow_subscriptions, c.is_public, "
    "COALESCE(cm.approved_cnt, 0), COALESCE(cm.pending_cnt, 0)"
)

_POST_COMMENT_COUNTS_JOIN = (
    "LEFT JOIN ("
    "  SELECT post_id, "
    "         COUNT(*) FILTER (WHERE status = 'approved') AS approved_cnt, "
    "         COUNT(*) FILTER (WHERE status = 'pending') AS pending_cnt "
    "  FROM blog_comments GROUP BY post_id"
    ") cm ON cm.post_id = p.id"
)


def _row_to_post(r, public: bool = False) -> dict:
    has_img = bool(r[8])
    pub_at = r[12]
    exp_at = r[13]
    is_pub = bool(r[11])
    cat_pol = r[21]
    cat_rss = r[22]
    override = r[15]
    out = {
        "id": r[0],
        "category_id": r[1],
        "slug": r[2],
        "title": r[3],
        "lead_in": r[4],
        "body": r[5],
        "tags": list(r[6]) if isinstance(r[6], list) else [],
        "author_name": r[7],
        "has_image": has_img,
        "image_url": f"/api/blog/public/posts/{r[0]}/image" if has_img else "",
        "image_filename": r[9],
        "is_featured": bool(r[10]),
        "is_published": is_pub,
        "publish_at": pub_at.isoformat() if pub_at else None,
        "expires_at": exp_at.isoformat() if exp_at else None,
        "include_in_rss": bool(r[14]),
        "in_rss": post_included_in_rss(cat_rss, bool(r[14])),
        "comment_policy_override": override,
        "effective_comment_policy": effective_comment_policy(cat_pol, override),
        "created_at": r[17].isoformat() if r[17] else None,
        "updated_at": r[18].isoformat() if r[18] else None,
        "category_slug": r[19],
        "category_name": r[20],
        "category_comment_policy": cat_pol,
        "category_rss_policy": cat_rss,
        "category_allow_subscriptions": bool(r[23]),
        "category_is_public": bool(r[24]),
        "computed_status": compute_post_status(is_pub, pub_at, exp_at),
        "approved_comment_count": int(r[25] or 0),
    }
    if not public:
        out["created_by"] = r[16]
        out["pending_comment_count"] = int(r[26] or 0)
    return out


def _row_to_public_comment(r) -> dict:
    return {
        "id": r[0],
        "post_id": r[1],
        "author_name": r[2],
        "body": r[3],
        "created_at": r[4].isoformat() if r[4] else None,
    }


