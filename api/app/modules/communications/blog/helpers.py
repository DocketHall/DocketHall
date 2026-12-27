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

"""What the blog endpoints accept, and how categories, posts and comments are shown."""
from __future__ import annotations

from datetime import date, datetime, UTC
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ....bounded_types import Email, RequiredText
from .queries import first_category_id as first_category_id  # The assistant imports it from here.
from .rules import compute_post_status, effective_comment_policy, post_included_in_rss
from ....public_names import public_author_name, public_byline

# Up to 50 tags as a list, or one comma-separated string.
TagsInput = (
    Annotated[list[Annotated[str, Field(max_length=64)]], Field(max_length=50)]
    | Annotated[str, Field(max_length=1000)]
)


class CategoryIn(BaseModel):
    name: RequiredText = Field(..., max_length=500)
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
    name: RequiredText | None = Field(default=None, max_length=500)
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
    title: RequiredText = Field(..., max_length=500)
    slug: str = Field(default="", max_length=120)
    lead_in: str = Field(default="", max_length=20000)
    body: str = Field(default="", max_length=200000)
    tags: TagsInput = Field(default_factory=list)
    author_name: str = Field(default="", max_length=500)
    is_featured: bool = False
    is_published: bool = False
    publish_at: str | None = Field(default=None, max_length=64)
    expires_at: str | None = Field(default=None, max_length=64)
    include_in_rss: bool = True
    comment_policy_override: Literal["inherit", "disabled", "moderated", "open"] = "inherit"
    image_alt: str = Field(default="", max_length=500)
    image_decorative: bool = False
    notify_subscribers: bool = True


class PostPatch(BaseModel):
    category_id: int | None = None
    title: RequiredText | None = Field(default=None, max_length=500)
    lead_in: str | None = Field(default=None, max_length=20000)
    body: str | None = Field(default=None, max_length=200000)
    tags: TagsInput | None = None
    author_name: str | None = Field(default=None, max_length=500)
    is_featured: bool | None = None
    is_published: bool | None = None
    publish_at: str | None = Field(default=None, max_length=64)
    expires_at: str | None = Field(default=None, max_length=64)
    include_in_rss: bool | None = None
    comment_policy_override: Literal["inherit", "disabled", "moderated", "open"] | None = None
    image_alt: str | None = Field(default=None, max_length=500)
    image_decorative: bool | None = None
    notify_subscribers: bool = False


class CommentIn(BaseModel):
    author_name: RequiredText = Field(..., max_length=120)
    author_email: Email = ""
    body: RequiredText = Field(..., max_length=4000)
    website: str = Field(default="", max_length=200)


class CommentModerateIn(BaseModel):
    status: Literal["pending", "approved", "rejected"]


def parse_publish_at(raw: str | None) -> datetime | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    if len(s) == 10:
        try:
            d = date.fromisoformat(s)
            return datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=UTC)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid publish date '{s}'; expected ISO date or datetime") from None
    normalized = s[:-1] + "+00:00" if s.endswith("Z") else s
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid publish date '{s}'; expected ISO date or datetime") from None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def parse_expires_at(raw: str | None) -> date | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid stop date '{s}'; expected YYYY-MM-DD") from None


def row_to_category(r, post_count: int = 0, published_count: int = 0) -> dict:
    has_img = bool(r["image_key"])
    return {
        "id": r["id"],
        "slug": r["slug"],
        "name": r["name"],
        "description": r["description"],
        "header_text": r["header_text"],
        "has_image": has_img,
        "image_url": f"/api/blog/public/categories/{r['id']}/image" if has_img else "",
        "image_filename": r["image_filename"],
        "comment_policy": r["comment_policy"],
        "allow_subscriptions": bool(r["allow_subscriptions"]),
        "rss_policy": r["rss_policy"],
        "show_on_home": bool(r["show_on_home"]),
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "post_count": post_count,
        "published_count": published_count,
    }


def row_to_post(r, public: bool = False) -> dict:
    has_img = bool(r["image_key"])
    pub_at = r["publish_at"]
    exp_at = r["expires_at"]
    is_pub = bool(r["is_published"])
    cat_pol = r["comment_policy"]
    cat_rss = r["rss_policy"]
    override = r["comment_policy_override"]
    out = {
        "id": r["id"],
        "category_id": r["category_id"],
        "slug": r["slug"],
        "title": r["title"],
        "lead_in": r["lead_in"],
        "body": r["body"],
        "tags": list(r["tags"]) if isinstance(r["tags"], list) else [],
        "author_name": public_byline(r["author_name"], r["created_by"]) if public else r["author_name"],
        "has_image": has_img,
        "image_url": f"/api/blog/public/posts/{r['id']}/image" if has_img else "",
        "image_filename": r["image_filename"],
        "image_alt": r["image_alt"] if not r["image_decorative"] else "",
        "image_decorative": bool(r["image_decorative"]),
        "is_featured": bool(r["is_featured"]),
        "is_published": is_pub,
        "publish_at": pub_at.isoformat() if pub_at else None,
        "expires_at": exp_at.isoformat() if exp_at else None,
        "include_in_rss": bool(r["include_in_rss"]),
        "in_rss": post_included_in_rss(cat_rss, bool(r["include_in_rss"])),
        "comment_policy_override": override,
        "effective_comment_policy": effective_comment_policy(cat_pol, override),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "category_slug": r["category_slug"],
        "category_name": r["category_name"],
        "category_comment_policy": cat_pol,
        "category_rss_policy": cat_rss,
        "category_allow_subscriptions": bool(r["allow_subscriptions"]),
        "category_is_public": bool(r["is_public"]),
        "computed_status": compute_post_status(is_pub, pub_at, exp_at, today=r["city_today"]),
        "approved_comment_count": int(r["approved_count"] or 0),
    }
    if not public:
        out["created_by"] = r["created_by"]
        out["pending_comment_count"] = int(r["pending_count"] or 0)
        out["notify_on_publish"] = r["pending_announcement"] == "subscribers"
    return out


def row_to_public_comment(r) -> dict:
    return {
        "id": r["id"],
        "post_id": r["post_id"],
        "author_name": public_author_name(r["author_name"]),
        "body": r["body"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }
