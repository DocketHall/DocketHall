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
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from psycopg import sql

from ....storage import StoredFileResponse, open_stored_file
from ....auth.sessions import current_user
from ....auth.roles import has_permission
from ....images import detect_safe_image_type
from .rules import build_rss_xml, effective_comment_policy, is_post_publicly_visible, validate_comment_input
from ....civic_time import CITY_TODAY_SQL
from ....db import pool
from ....site_settings.queries import load_city_title
from ....field_errors import field_error
from ....public_limits import enforce_visitor_limit, may_add_when_full
from ....public_names import comment_display_name, public_author_name, public_byline
from ....registry import require_public_card_enabled
from ....mail import get_app_base_url, send_notification_email
from ....tenancy import get_current_tenant_slug
from .answers import PublicBlogOut, PublicBlogPostPageOut, SubmittedBlogCommentOut

_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_MAX_COMMENTS_PER_POST = 500
_MAX_COMMENTS_PER_VISITOR_AN_HOUR = 30  # people at a library or City Hall share one address
_BLOG_COMMENT_NOTIFY_COOLDOWN_SECONDS = 300.0
_BLOG_COMMENT_NOTIFY_LAST: dict[tuple[str, int], float] = {}
_BLOG_COMMENT_NOTIFY_LOCK = threading.Lock()


def _should_send_blog_comment_notification(post_id: int) -> bool:
    now = time.monotonic()
    key = (get_current_tenant_slug() or "default", post_id)
    with _BLOG_COMMENT_NOTIFY_LOCK:
        last = _BLOG_COMMENT_NOTIFY_LAST.get(key)
        if last is not None and now - last < _BLOG_COMMENT_NOTIFY_COOLDOWN_SECONDS:
            return False
        _BLOG_COMMENT_NOTIFY_LAST[key] = now
        return True


from .helpers import (
    CommentIn,
    row_to_category,
    row_to_post,
    row_to_public_comment,
)
from .queries import CATEGORY_COLS, COMMENT_COUNTS_JOIN, POST_COLS, PUBLIC_POSTS
from ....rows import returned_row

router = APIRouter()

@router.get(
    "/public", dependencies=[Depends(require_public_card_enabled("blog"))],
    response_model=PublicBlogOut,
    response_model_exclude_unset=True,
)
def list_public_blog(
    category: str = Query("", max_length=64),
    tag: str = Query("", max_length=64),
    q: str = Query("", max_length=120),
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
        cat_rows = conn.execute(
            sql.SQL(
                "SELECT {}, "
                "(SELECT COUNT(*) FROM blog_posts bp "
                " WHERE bp.category_id = blog_categories.id AND bp.is_published = TRUE "
                f" AND bp.publish_at <= now() AND (bp.expires_at IS NULL OR bp.expires_at >= {CITY_TODAY_SQL})) AS post_count "
                "FROM blog_categories WHERE is_public = TRUE "
                "ORDER BY sort_order ASC, name ASC"
            ).format(sql.SQL(CATEGORY_COLS))
        ).fetchall()
        categories = [row_to_category(r, post_count=int(r["post_count"] or 0), published_count=int(r["post_count"] or 0)) for r in cat_rows]

        clauses = [
            sql.SQL(PUBLIC_POSTS),
        ]
        params: list = []
        if home_only:
            clauses.append(sql.SQL("c.show_on_home = TRUE"))
        if cat_filter:
            clauses.append(sql.SQL("LOWER(c.slug) = %s"))
            params.append(cat_filter)
        if tag_filter:
            clauses.append(sql.SQL(
                "EXISTS (SELECT 1 FROM jsonb_array_elements_text("
                "CASE WHEN jsonb_typeof(p.tags) = 'array' THEN p.tags ELSE '[]'::jsonb END) t(tag) "
                "WHERE LOWER(t.tag) = %s)"
            ))
            params.append(tag_filter)
        if q_clean:
            like = f"%{q_clean}%"
            clauses.append(sql.SQL("(p.title ILIKE %s OR p.lead_in ILIKE %s OR p.body ILIKE %s OR p.tags::text ILIKE %s)"))
            params.extend([like, like, like, like])

        where = sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)
        # The home page shows the latest posts, so a pinned older one does not come before them there.
        order = sql.SQL("p.publish_at DESC, p.id DESC" if home_only else "p.is_featured DESC, p.publish_at DESC, p.id DESC")
        post_rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM blog_posts p "
                "JOIN blog_categories c ON c.id = p.category_id "
                "{} "
                "{} "
                "ORDER BY {} LIMIT %s OFFSET %s"
            ).format(sql.SQL(POST_COLS), sql.SQL(COMMENT_COUNTS_JOIN), where, order),
            tuple(params + [safe_limit + 1, offset]),
        ).fetchall()

        tag_rows = conn.execute(
            "SELECT p.tags FROM blog_posts p "
            "JOIN blog_categories c ON c.id = p.category_id "
            f"WHERE {PUBLIC_POSTS}"
        ).fetchall()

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

    key = slug_or_id.strip()
    is_num = key.isdigit()
    with pool.connection() as conn:
        post_row = conn.execute(
            sql.SQL(
                "SELECT {} FROM blog_posts p "
                "JOIN blog_categories c ON c.id = p.category_id "
                "{} "
                "WHERE {}"
            ).format(
                sql.SQL(POST_COLS),
                sql.SQL(COMMENT_COUNTS_JOIN),
                sql.SQL("p.id = %s") if is_num else sql.SQL("p.slug = %s"),
            ),
            (int(key) if is_num else key,),
        ).fetchone()
        if not post_row:
            raise HTTPException(status_code=404, detail="Blog post not found")
        if not can_preview and not is_post_publicly_visible(
            bool(post_row["is_published"]), bool(post_row["is_public"]), post_row["publish_at"], post_row["expires_at"], today=post_row["city_today"]
        ):
            raise HTTPException(status_code=404, detail="Blog post not found")

        cat_row = conn.execute(
            sql.SQL("SELECT {} FROM blog_categories WHERE id = %s").format(sql.SQL(CATEGORY_COLS)),
            (post_row["category_id"],),
        ).fetchone()
        comment_rows = conn.execute(
            "SELECT id, post_id, author_name, body, created_at "
            "FROM blog_comments WHERE post_id = %s AND status = 'approved' "
            "ORDER BY id ASC",
            (post_row["id"],),
        ).fetchall()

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
        author_name, author_email, text = validate_comment_input(
            body.author_name, body.author_email, body.body
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = current_user(request) or {}
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT p.id, p.title, p.slug, p.is_published, p.publish_at, p.expires_at, "
            "       p.comment_policy_override, c.comment_policy, c.is_public, "
            + CITY_TODAY_SQL +
            " AS city_today FROM blog_posts p "
            "JOIN blog_categories c ON c.id = p.category_id "
            "WHERE p.id = %s FOR UPDATE OF p",
            (post_id,),
        ).fetchone()
        if not row or not is_post_publicly_visible(bool(row["is_published"]), bool(row["is_public"]), row["publish_at"], row["expires_at"], today=row["city_today"]):
            raise HTTPException(status_code=404, detail="Blog post not found")

        policy = effective_comment_policy(row["comment_policy"], row["comment_policy_override"])
        if policy == "disabled":
            raise HTTPException(status_code=403, detail="Comments are disabled for this post.")

        # Before the name is checked, so that nobody can try name after name to find the city's accounts.
        enforce_visitor_limit(request, f"blog_comments:{post_id}", _MAX_COMMENTS_PER_VISITOR_AN_HOUR, 3600)
        try:
            author_name = comment_display_name(conn, user, author_name)
        except ValueError as exc:
            raise field_error(str(exc), "author_name") from exc

        comment_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM blog_comments WHERE post_id = %s AND status <> 'rejected'",
            (post_id,),
        ))[0]
        if int(comment_cnt or 0) >= _MAX_COMMENTS_PER_POST and not may_add_when_full(request, f"blog_comments:{post_id}"):
            raise HTTPException(status_code=429, detail="Comment limit reached for this post.")

        status = "pending" if policy == "moderated" else "approved"
        inserted = returned_row(conn.execute(
            "INSERT INTO blog_comments (post_id, author_name, author_email, body, status) "
            "VALUES (%s, %s, %s, %s, %s) "
            "RETURNING id, post_id, author_name, body, status, created_at",
            (post_id, author_name, author_email, text, status),
        ))
        if status == "pending":
            if _should_send_blog_comment_notification(post_id):
                send_notification_email(
                    "blog_comment_pending",
                    f"[DocketHall] Blog Comment Awaiting Moderation: {row['title']}",
                    f"A new resident comment was submitted by {author_name} on \"{row['title']}\":\n\n{text}",
                    link_path="/app#blog-manage",
                    request=request,
                    conn=conn,
                    not_to=(user or {}).get("email", ""),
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
        raise HTTPException(status_code=404, detail="Image not found")
    if not is_visible:
        user = current_user(request)
        if not user or not has_permission(user, "blog.manage"):
            raise HTTPException(status_code=404, detail="Image not found")
    stored = open_stored_file(
        key, _MAX_IMAGE_BYTES, missing="Image not found in storage", too_large="Image exceeds size limit"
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


@router.get("/public/categories/{category_id}/image", dependencies=[Depends(require_public_card_enabled("blog"))])
def get_category_image(category_id: int, request: Request):
    """Serve the header image for a blog category."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT image_key, image_filename, is_public FROM blog_categories WHERE id = %s",
            (category_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Category not found")
    return _serve_blog_image(row["image_key"], row["image_filename"], bool(row["is_public"]), request)


@router.get("/public/posts/{post_id}/image", dependencies=[Depends(require_public_card_enabled("blog"))])
def get_post_image(post_id: int, request: Request):
    """Serve the featured cover image for a blog post."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT p.image_key, p.image_filename, p.is_published, c.is_public, p.publish_at, p.expires_at, "
            + CITY_TODAY_SQL +
            " AS city_today FROM blog_posts p JOIN blog_categories c ON c.id = p.category_id WHERE p.id = %s",
            (post_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Post not found")
    visible = is_post_publicly_visible(bool(row["is_published"]), bool(row["is_public"]), row["publish_at"], row["expires_at"], today=row["city_today"])
    return _serve_blog_image(row["image_key"], row["image_filename"], visible, request)


@router.get("/rss.xml", dependencies=[Depends(require_public_card_enabled("blog"))])
def get_blog_rss(request: Request, category: str = Query("", max_length=64)):
    """Serve an RSS 2.0 XML syndication feed for published municipal blog posts."""
    base = get_app_base_url(request).rstrip("/")
    cat_filter = category.strip().lower()
    with pool.connection() as conn:
        city_title = load_city_title(conn)

        clauses = [
            sql.SQL(PUBLIC_POSTS),
            sql.SQL("c.rss_policy <> 'exclude'"),
            sql.SQL("(c.rss_policy = 'include' OR p.include_in_rss = TRUE)"),
        ]
        params: list = []
        cat_label = ""
        if cat_filter:
            clauses.append(sql.SQL("LOWER(c.slug) = %s"))
            params.append(cat_filter)
            c_row = conn.execute(
                "SELECT name FROM blog_categories WHERE LOWER(slug) = %s AND is_public = TRUE",
                (cat_filter,),
            ).fetchone()
            if c_row:
                cat_label = c_row[0]

        where = sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)
        rows = conn.execute(
            sql.SQL(
                "SELECT p.slug, p.title, p.lead_in, p.body, p.tags, p.author_name, p.created_by, p.publish_at, c.name "
                "FROM blog_posts p JOIN blog_categories c ON c.id = p.category_id "
                "{} ORDER BY p.publish_at DESC, p.id DESC LIMIT 50"
            ).format(where),
            tuple(params),
        ).fetchall()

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
