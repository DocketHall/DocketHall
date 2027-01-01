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

import re

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from ....answers.paging import Search
from ....refusals import NotAllowed, NotFound, Refusal, TooMany
from ....storage import WEB_PICTURE, open_stored_file, StoredFileResponse
from ....auth.sessions import current_user, in_person
from ....auth.roles import has_permission
from ....storage.images import detect_safe_image_type
from .rules import build_rss_xml, effective_comment_policy, validate_comment_input
from ....db import pool
from ....site_settings.queries import load_city_title
from ....limits.public_limits import enforce_visitor_limit, may_add_when_full, may_email_staff
from ....people.public_names import comment_display_name, public_author_name, public_byline
from ....registry import require_public_card_enabled
from ....messages.mail import get_app_base_url, send_notification_email
from . import public_queries as queries
from .answers import PublicBlogOut, PublicBlogPostPageOut, SubmittedBlogCommentOut

_SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_MAX_COMMENTS_PER_POST = 500
_MAX_COMMENTS_PER_VISITOR_AN_HOUR = 30  # people at a library or City Hall share one address

from .helpers import (
    CommentIn,
    row_to_category,
    row_to_post,
    row_to_public_comment,
)

router = APIRouter()


@router.get(
    "/public", dependencies=[Depends(require_public_card_enabled("blog"))],
    response_model=PublicBlogOut,
    response_model_exclude_unset=True,
)
def list_public_blog(
    category: str = Query("", max_length=64),
    tag: str = Query("", max_length=64),
    q: Search = "",
    home_only: bool = False,
    limit: int = 50,
    offset: int = Query(0, ge=0),
):
    """Return public blog categories, published in-schedule posts, and available tags."""
    safe_limit = max(1, min(int(limit or 50), 100))
    cat_filter = category.strip().lower()
    tag_filter = tag.strip().lower()
    q_clean = q.strip()

    with pool.connection() as conn:
        cat_rows = queries.public_categories(conn, home_only=home_only, tag=tag_filter, text=q_clean)
        categories = [row_to_category(r, post_count=r["found"], published_count=r["found"]) for r in cat_rows]

        post_rows = queries.public_posts(
            conn, category=cat_filter, home_only=home_only, tag=tag_filter, text=q_clean, limit=safe_limit + 1, offset=offset,
        )
        tag_rows = queries.tags_of_public_posts(conn)

    posts = [row_to_post(r, public=True) for r in post_rows[:safe_limit]]

    all_tags_map: dict[str, str] = {}
    for (tlist,) in tag_rows:
        if isinstance(tlist, list):
            for t in tlist:
                s = str(t or "").strip()
                if s and s.lower() not in all_tags_map:
                    all_tags_map[s.lower()] = s

    return {
        "categories": categories,
        "posts": posts,
        "has_more": len(post_rows) > safe_limit,
        "tags": sorted(all_tags_map.values(), key=lambda s: s.lower()),
    }


@router.get(
    "/public/posts/{slug_or_id}", dependencies=[Depends(require_public_card_enabled("blog"))],
    response_model=PublicBlogPostPageOut,
    response_model_exclude_unset=True,
)
def get_public_blog_post(slug_or_id: str, request: Request, preview: int = 0):
    """Fetch a single published blog post and its approved comments (or preview for staff)."""
    can_preview = False
    if preview:
        user = current_user(request)
        can_preview = bool(user and has_permission(user, "blog.manage"))

    with pool.connection() as conn:
        post_row = queries.post_with_key(conn, slug_or_id.strip())
        if not post_row:
            raise NotFound("Blog post not found")
        if not can_preview and not post_row["is_public_now"]:
            raise NotFound("Blog post not found")

        cat_row = queries.category(conn, post_row["category_id"])
        comment_rows = queries.approved_comments(conn, post_row["id"])

    return {
        "post": row_to_post(post_row, public=not can_preview),
        "category": row_to_category(cat_row) if cat_row else None,
        "comments": [row_to_public_comment(c) for c in comment_rows],
    }


@router.post(
    "/public/posts/{post_id}/comments", status_code=201, dependencies=[Depends(require_public_card_enabled("blog"))],
    response_model=SubmittedBlogCommentOut,
    response_model_exclude_unset=True,
)
def submit_public_comment(post_id: int, body: CommentIn, request: Request):
    """Submit a resident comment on a published blog post respecting its moderation policy."""
    if body.website.strip():
        return {
            "id": 0,
            "post_id": post_id,
            "author_name": public_author_name(body.author_name)[:80],
            "status": "pending",
            "message": "Thank you for your comment. It is awaiting moderator approval.",
        }

    try:
        author_name, text = validate_comment_input(body.author_name, body.body)
    except ValueError as exc:
        raise Refusal(str(exc)) from exc

    author_email = body.author_email.lower()
    user = in_person(current_user(request)) or {}
    # By itself, so that a refused comment counts too: nobody can try name after name to find the city's accounts.
    enforce_visitor_limit(request, f"blog_comments:{post_id}", _MAX_COMMENTS_PER_VISITOR_AN_HOUR, 3600)
    with pool.connection() as conn, conn.transaction():
        row = queries.lock_post_to_comment(conn, post_id)
        if not row or not row["is_public_now"]:
            raise NotFound("Blog post not found")

        policy = effective_comment_policy(row["comment_policy"], row["comment_policy_override"])
        if policy == "disabled":
            raise NotAllowed("Comments are disabled for this post.")

        author_name = comment_display_name(conn, user, author_name, "author_name")

        if queries.count_standing_comments(conn, post_id) >= _MAX_COMMENTS_PER_POST and not may_add_when_full(conn, request, f"blog_comments:{post_id}"):
            raise TooMany("Comment limit reached for this post.")

        status = "pending" if policy == "moderated" else "approved"
        inserted = queries.insert_comment(conn, post_id, author_name, author_email, text, status)
        if status == "pending":
            if may_email_staff(conn, request, "blog_comment_pending"):
                send_notification_email(
                    "blog_comment_pending",
                    f"Blog Comment Awaiting Moderation: {row['title']}",
                    f"A new resident comment was submitted by {author_name} on \"{row['title']}\":\n\n{text}",
                    link_path="/app#blog-manage/comments",
                    conn=conn,
                    actor=(user or {}).get("username", ""),
                )
            msg = "Thank you! Your comment has been submitted and is awaiting staff approval."
        else:
            msg = "Your comment has been published."

    return {
        "id": inserted["id"],
        "post_id": inserted["post_id"],
        "author_name": public_author_name(inserted["author_name"]),
        "body": inserted["body"],
        "status": inserted["status"],
        "created_at": inserted["created_at"].isoformat() if inserted["created_at"] else None,
        "message": msg,
    }


def _serve_blog_image(key: str, filename: str, is_visible: bool, request: Request) -> Response:
    if not key:
        raise NotFound("Image not found")
    if not is_visible:
        user = current_user(request)
        if not user or not has_permission(user, "blog.manage"):
            raise NotFound("Image not found")
    stored = open_stored_file(
        key, WEB_PICTURE.max_bytes, missing="Image not found in storage", too_large="Image exceeds size limit"
    )
    detected = detect_safe_image_type(stored.head)
    media = detected[1] if detected else "application/octet-stream"
    disp = "inline" if detected else "attachment"
    fname = _SAFE_FILE_RE.sub("_", filename or "image")
    return StoredFileResponse(
        stored,
        media_type=media,
        headers={
            "Content-Disposition": f'{disp}; filename="{fname}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=300" if is_visible else "private, no-store",
        },
    )


@router.get("/public/categories/{category_id}/image", dependencies=[Depends(require_public_card_enabled("blog"))], response_class=Response)
def get_category_image(category_id: int, request: Request):
    """Serve the header image for a blog category."""
    with pool.connection() as conn:
        row = queries.category_image(conn, category_id)
    if not row:
        raise NotFound("Category not found")
    return _serve_blog_image(row["image_key"], row["image_filename"], bool(row["is_public"]), request)


@router.get("/public/posts/{post_id}/image", dependencies=[Depends(require_public_card_enabled("blog"))], response_class=Response)
def get_post_image(post_id: int, request: Request):
    """Serve the featured cover image for a blog post."""
    with pool.connection() as conn:
        row = queries.post_image(conn, post_id)
    if not row:
        raise NotFound("Post not found")
    return _serve_blog_image(row["image_key"], row["image_filename"], row["is_public_now"], request)


@router.get("/rss.xml", dependencies=[Depends(require_public_card_enabled("blog"))], response_class=Response)
def get_blog_rss(request: Request, category: str = Query("", max_length=64)):
    """Serve an RSS 2.0 XML syndication feed for published municipal blog posts."""
    base = get_app_base_url(request).rstrip("/")
    cat_filter = category.strip().lower()
    with pool.connection() as conn:
        city_title = load_city_title(conn)
        cat_label = (queries.public_category_name(conn, cat_filter) or "") if cat_filter else ""
        rows = queries.posts_in_feed(conn, cat_filter)

    prefix = f"{city_title} " if city_title else ""
    channel_title = f"{prefix}Blog — {cat_label}" if cat_label else f"{prefix}Community Blog"
    channel_link = f"{base}/#blog" if base else "/#blog"
    items = [
        {
            "title": r["title"],
            "link": f"{base}/#blog/{r['slug']}" if base else f"/#blog/{r['slug']}",
            "guid": f"{base}/#blog/{r['slug']}" if base else f"/#blog/{r['slug']}",
            "lead_in": r["lead_in"],
            "body": r["body"],
            "tags": r["tags"] if isinstance(r["tags"], list) else [],
            "author": public_byline(r["author_name"], r["created_by"]),
            "pub_date": r["publish_at"],
            "category": r["name"],
        }
        for r in rows
    ]
    xml_str = build_rss_xml(
        channel_title,
        channel_link,
        f"Latest updates and community articles from {city_title or 'City Hall'}.",
        items,
    )
    return Response(
        content=xml_str,
        media_type="application/rss+xml; charset=utf-8",
        headers={"X-Content-Type-Options": "nosniff"},
    )
