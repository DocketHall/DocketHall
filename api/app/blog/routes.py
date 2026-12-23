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

from datetime import datetime, UTC
import io
import os
import re
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, Response
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from psycopg.types.json import Jsonb

from ..audit import record_audit
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..auth.sessions import require_permission
from ..blog_utils import (
    COMMENT_STATUSES,
    detect_safe_image_type,
    normalize_tags,
    post_included_in_rss,
    strip_image_metadata,
)
from ..civic_time import CITY_TODAY_SQL
from ..db import pool
from ..mail import send_notification_email
from ..registry import is_public_card_enabled
from ..storage import document_bucket, document_storage, remove_storage_objects, staged_object
from ..subscriptions import notify_topic_subscribers
from ..tenancy import tenant_object_key

_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")


from .helpers import (
    CategoryIn,
    CategoryPatch,
    CommentModerateIn,
    PostIn,
    PostPatch,
    _CAT_COLS,
    _POST_COMMENT_COUNTS_JOIN,
    _POST_JOIN_COLS,
    parse_expires_at,
    parse_publish_at,
    row_to_category,
    row_to_post,
    unique_slug,
)
from .schema import _MAX_IMAGE_BYTES, _SAFE_FILE_RE
from ..paging import cut_page
from ..rows import Conn, returned_row

router = APIRouter()

@router.get("/categories")
def list_categories(_: dict = Depends(require_permission("blog.manage"))):
    """List all blog categories for staff management."""
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {}, "
                "(SELECT COUNT(*) FROM blog_posts bp WHERE bp.category_id = blog_categories.id) AS post_count, "
                "(SELECT COUNT(*) FROM blog_posts bp WHERE bp.category_id = blog_categories.id AND bp.is_published = TRUE) AS published_count "
                "FROM blog_categories ORDER BY sort_order ASC, name ASC"
            ).format(sql.SQL(_CAT_COLS))
        ).fetchall()
    return [
        row_to_category(r, post_count=int(r["post_count"] or 0), published_count=int(r["published_count"] or 0))
        for r in rows
    ]


@router.post("/categories", status_code=201)
def create_category(body: CategoryIn, user: dict = Depends(require_permission("blog.manage"))):
    """Create a new blog category with custom header text, comment policy, and RSS settings."""
    require_not_demo_mode("Creating blog categories")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Category name is required")
    with pool.connection() as conn:
        slug = unique_slug(conn, "blog_categories", body.slug or name, "category")
        row = returned_row(conn.execute(
            sql.SQL(
                "INSERT INTO blog_categories "
                "(slug, name, description, header_text, comment_policy, allow_subscriptions, "
                " rss_policy, show_on_home, sort_order, is_public) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "RETURNING {}"
            ).format(sql.SQL(_CAT_COLS)),
            (
                slug,
                name,
                body.description.strip(),
                body.header_text.strip(),
                body.comment_policy,
                body.allow_subscriptions,
                body.rss_policy,
                body.show_on_home,
                body.sort_order,
                body.is_public,
            ),
        ))
    record_audit(user["username"], "blog.category_create", "blog_categories", str(row["id"]), f"Created blog category '{name}'")
    return row_to_category(row)


@router.patch("/categories/{category_id}")
def update_category(
    category_id: int,
    body: CategoryPatch,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Update an existing blog category."""
    require_not_demo_mode("Updating blog categories")
    if body.name is not None and not body.name.strip():
        raise HTTPException(status_code=400, detail="Category name cannot be empty")
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL(
                "UPDATE blog_categories SET "
                "name = COALESCE(%s, name), "
                "description = COALESCE(%s, description), "
                "header_text = COALESCE(%s, header_text), "
                "comment_policy = COALESCE(%s, comment_policy), "
                "allow_subscriptions = COALESCE(%s, allow_subscriptions), "
                "rss_policy = COALESCE(%s, rss_policy), "
                "show_on_home = COALESCE(%s, show_on_home), "
                "sort_order = COALESCE(%s, sort_order), "
                "is_public = COALESCE(%s, is_public), "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_CAT_COLS)),
            (
                body.name.strip() if body.name is not None else None,
                body.description.strip() if body.description is not None else None,
                body.header_text.strip() if body.header_text is not None else None,
                body.comment_policy,
                body.allow_subscriptions,
                body.rss_policy,
                body.show_on_home,
                body.sort_order,
                body.is_public,
                category_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Blog category not found")
    record_audit(user["username"], "blog.category_update", "blog_categories", str(category_id), f"Updated blog category #{category_id}")
    return row_to_category(row)


@router.delete("/categories/{category_id}")
def delete_category(category_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Delete a blog category, its posts/comments, and clean up stored images."""
    require_not_demo_mode("Deleting blog categories")
    with pool.connection() as conn, conn.transaction():
        cat_row = conn.execute(
            "SELECT id, name, image_key FROM blog_categories WHERE id = %s FOR UPDATE",
            (category_id,),
        ).fetchone()
        if not cat_row:
            raise HTTPException(status_code=404, detail="Blog category not found")
        post_imgs = conn.execute(
            "SELECT image_key FROM blog_posts WHERE category_id = %s AND image_key <> ''",
            (category_id,),
        ).fetchall()
        conn.execute("DELETE FROM blog_categories WHERE id = %s", (category_id,))
    keys = [k for k in ([cat_row["image_key"]] + [r[0] for r in post_imgs]) if k]
    remove_storage_objects(keys)
    record_audit(user["username"], "blog.category_delete", "blog_categories", str(category_id), f"Deleted blog category #{category_id}: {cat_row['name']}")
    return {"deleted": True, "id": category_id}


async def _upload_validated_image(file: UploadFile, prefix: str) -> tuple[str, str, str, bytes]:
    raw = await file.read(_MAX_IMAGE_BYTES + 1)
    if not raw or len(raw) > _MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Image must be non-empty and under 10 MB")
    detected = detect_safe_image_type(raw)
    if not detected:
        raise HTTPException(status_code=400, detail="Only PNG, JPEG, GIF, or WEBP images are supported")
    ext, ctype = detected
    try:
        raw = await run_in_threadpool(lambda: strip_image_metadata(raw, ext, strict=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    orig = _SAFE_FILE_RE.sub("_", os.path.basename(file.filename or f"image.{ext}")) or f"image.{ext}"
    obj_key = tenant_object_key(f"{prefix}/{uuid.uuid4().hex[:12]}-{orig}")
    return obj_key, orig, ctype, raw


@router.post("/categories/{category_id}/image")
async def upload_category_image(
    category_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("blog.manage")),
):
    """Upload a header image for a blog category."""
    require_not_demo_mode("Uploading blog category images")
    def _preflight_cat() -> None:
        with pool.connection() as conn:
            existing = conn.execute(
                "SELECT image_key FROM blog_categories WHERE id = %s",
                (category_id,),
            ).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="Blog category not found")

    await run_in_threadpool(_preflight_cat)
    obj_key, orig, ctype, raw = await _upload_validated_image(file, f"blog/categories/{category_id}")

    def _store_cat_img() -> dict:
        with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                locked = conn.execute(
                    "SELECT image_key FROM blog_categories WHERE id = %s FOR UPDATE",
                    (category_id,),
                ).fetchone()
                if not locked:
                    raise HTTPException(status_code=404, detail="Blog category not found")
                old_key = locked[0]
                row = conn.execute(
                    sql.SQL(
                        "UPDATE blog_categories SET image_key = %s, image_filename = %s, updated_at = now() "
                        "WHERE id = %s RETURNING {}"
                    ).format(sql.SQL(_CAT_COLS)),
                    (obj_key, orig, category_id),
                ).fetchone()
        if old_key and old_key != obj_key:
            remove_storage_objects([old_key])
        record_audit(user["username"], "blog.category_image", "blog_categories", str(category_id), f"Uploaded {orig} to category #{category_id}")
        return row_to_category(row)

    return await run_in_threadpool(_store_cat_img)


@router.delete("/categories/{category_id}/image")
def delete_category_image(category_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Remove the header image from a blog category."""
    require_not_demo_mode("Deleting blog category images")
    with pool.connection() as conn, conn.transaction():
        existing = conn.execute(
            "SELECT image_key FROM blog_categories WHERE id = %s FOR UPDATE",
            (category_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Blog category not found")
        old_key = existing[0]
        row = conn.execute(
            sql.SQL(
                "UPDATE blog_categories SET image_key = '', image_filename = '', updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_CAT_COLS)),
            (category_id,),
        ).fetchone()
    if old_key:
        remove_storage_objects([old_key])
    record_audit(user["username"], "blog.category_image_delete", "blog_categories", str(category_id), f"Removed image from category #{category_id}")
    return row_to_category(row)


# Same rules as blog_utils.compute_post_status, applied in SQL so paging counts stay right.
_POST_STATUS_SQL = {
    "draft": "p.is_published = FALSE",
    "scheduled": "p.is_published = TRUE AND p.publish_at > now()",
    "expired": f"p.is_published = TRUE AND p.publish_at <= now() AND p.expires_at < {CITY_TODAY_SQL}",
    "published": (
        "p.is_published = TRUE AND p.publish_at <= now() "
        f"AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL})"
    ),
}


@router.get("/posts")
def list_posts(
    response: Response,
    category_id: int | None = None,
    status: str = "",
    q: str = "",
    limit: int = Query(default=300, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("blog.manage")),
):
    """List all blog posts (including drafts, scheduled, and expired) for staff."""
    clauses: list[sql.Composable] = []
    params: list = []
    if category_id is not None:
        clauses.append(sql.SQL("p.category_id = %s"))
        params.append(category_id)
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(sql.SQL("(p.title ILIKE %s OR p.lead_in ILIKE %s OR p.body ILIKE %s OR p.tags::text ILIKE %s)"))
        params.extend([like, like, like, like])
    status_sql = _POST_STATUS_SQL.get(status.strip().lower())
    if status_sql:
        clauses.append(sql.SQL(status_sql))
    where = (sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)) if clauses else sql.SQL("")
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM blog_posts p "
                "JOIN blog_categories c ON c.id = p.category_id "
                "{} "
                "{} "
                "ORDER BY p.is_featured DESC, p.publish_at DESC, p.id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_POST_JOIN_COLS), sql.SQL(_POST_COMMENT_COUNTS_JOIN), where),
            tuple(params + [limit + 1, offset]),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [row_to_post(r) for r in rows]


def _maybe_notify_on_publish(
    post: dict,
    *,
    send_subscribers: bool,
    request: Request | None, conn: Conn | None = None) -> None:
    if post["computed_status"] != "published" or not post["category_is_public"]:
        return
    link_path = f"/#blog/{post['slug']}"
    summary_text = post["lead_in"] or post["title"]
    send_notification_email(
        "blog_published",
        f"[DocketHall] New Blog Post: {post['title']}",
        f"A blog article was published in {post['category_name']}: {post['title']}\n\n{summary_text}",
        link_path=link_path,
        request=request,
        conn=conn,
    )
    if send_subscribers and post["category_allow_subscriptions"]:
        notify_topic_subscribers(
            "blog",
            f"[DocketHall] {post['category_name']}: {post['title']}",
            f"{post['title']}\n\n{summary_text}",
            link_path=link_path,
            request=request,
            conn=conn,
        )


def run_scheduled_publishing(request: Request | None = None) -> int:
    """Announce scheduled posts whose publish time has arrived.

    Each post is claimed (its pending flag cleared) before anything is sent, so overlapping
    or repeated runs never notify twice.
    """
    if is_demo_mode() or not is_public_card_enabled("blog"):
        return 0
    with pool.connection() as conn, conn.transaction():
        claimed = conn.execute(
            "WITH due AS ("
            "  SELECT id, pending_announcement FROM blog_posts "
            "  WHERE pending_announcement <> '' AND is_published = TRUE AND publish_at <= %s "
            "  FOR UPDATE SKIP LOCKED"
            ") UPDATE blog_posts p SET pending_announcement = '' FROM due WHERE p.id = due.id "
            "RETURNING p.id, due.pending_announcement",
            (datetime.now(UTC),),
        ).fetchall()
        posts = [
            (
                row_to_post(
                    conn.execute(
                        sql.SQL(
                            "SELECT {} FROM blog_posts p "
                            "JOIN blog_categories c ON c.id = p.category_id "
                            "{} WHERE p.id = %s"
                        ).format(sql.SQL(_POST_JOIN_COLS), sql.SQL(_POST_COMMENT_COUNTS_JOIN)),
                        (post_id,),
                    ).fetchone()
                ),
                pending,
            )
            for post_id, pending in ((r["id"], r["pending_announcement"]) for r in claimed)
        ]
        for post, pending in posts:
            record_audit("system", "blog.scheduled_publish", "blog_posts", str(post["id"]), f"Scheduled blog post '{post['title']}' went live", conn=conn)
            _maybe_notify_on_publish(post, send_subscribers=pending == "subscribers", request=request, conn=conn)
    return len(posts)


def add_post(body: PostIn, user: dict, *, request: Request | None = None) -> dict:
    """Add a blog post, and announce it if it is out now."""
    require_not_demo_mode("Creating blog posts")
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Post title is required")
    tags = normalize_tags(body.tags)
    pub_dt = parse_publish_at(body.publish_at) or datetime.now(UTC)
    exp_date = parse_expires_at(body.expires_at)
    pending = ""
    if body.is_published and pub_dt > datetime.now(UTC):
        pending = "subscribers" if body.notify_subscribers else "staff"

    with pool.connection() as conn, conn.transaction():
        cat = conn.execute(
            "SELECT id, rss_policy, allow_subscriptions FROM blog_categories WHERE id = %s",
            (body.category_id,),
        ).fetchone()
        if not cat:
            raise HTTPException(status_code=404, detail="Selected blog category not found")
        cat_rss = cat["rss_policy"]
        in_rss = post_included_in_rss(cat_rss, body.include_in_rss)
        slug = unique_slug(conn, "blog_posts", body.slug or title, "post")
        row_id = returned_row(conn.execute(
            "INSERT INTO blog_posts "
            "(category_id, slug, title, lead_in, body, tags, author_name, is_featured, "
            " is_published, publish_at, expires_at, include_in_rss, comment_policy_override, created_by, "
            " pending_announcement, image_alt, image_decorative) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                body.category_id,
                slug,
                title,
                body.lead_in.strip(),
                body.body.strip(),
                Jsonb(tags),
                body.author_name.strip() or user["username"],
                body.is_featured,
                body.is_published,
                pub_dt,
                exp_date,
                in_rss,
                body.comment_policy_override,
                user["username"],
                pending,
                body.image_alt.strip(),
                body.image_decorative,
            ),
        ))[0]
        full_row = conn.execute(
            sql.SQL(
                "SELECT {} FROM blog_posts p "
                "JOIN blog_categories c ON c.id = p.category_id "
                "{} WHERE p.id = %s"
            ).format(sql.SQL(_POST_JOIN_COLS), sql.SQL(_POST_COMMENT_COUNTS_JOIN)),
            (row_id,),
        ).fetchone()
        post = row_to_post(full_row)
        _maybe_notify_on_publish(post, send_subscribers=body.notify_subscribers, request=request, conn=conn)

    record_audit(user["username"], "blog.post_create", "blog_posts", str(row_id), f"Created blog post '{title}' ({post['computed_status']})")
    return post


@router.post("/posts", status_code=201)
def create_post(
    body: PostIn,
    request: Request,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Create a blog post in a category with tags, rich text, scheduling, RSS, and alerts."""
    return add_post(body, user, request=request)


def edit_post(  # noqa: C901, PLR0912
    post_id: int,
    body: PostPatch,
    user: dict,
    *,
    request: Request | None = None,
) -> dict:
    """Change a blog post, and announce it when it first comes out."""
    require_not_demo_mode("Updating blog posts")
    if body.title is not None and not body.title.strip():
        raise HTTPException(status_code=400, detail="Post title cannot be empty")
    # A date that was sent as null or blank is being cleared: no start date means "now",
    # no stop date means "never". A date that was not sent stays as it is.
    pub_dt = None
    if "publish_at" in body.model_fields_set:
        pub_dt = parse_publish_at(body.publish_at) or datetime.now(UTC)
    set_exp = "expires_at" in body.model_fields_set
    exp_date = parse_expires_at(body.expires_at)
    tags_json = Jsonb(normalize_tags(body.tags)) if body.tags is not None else None

    with pool.connection() as conn, conn.transaction():
        prev = conn.execute(
            "SELECT is_published, category_id, pending_announcement FROM blog_posts WHERE id = %s FOR UPDATE",
            (post_id,),
        ).fetchone()
        if not prev:
            raise HTTPException(status_code=404, detail="Blog post not found")
        was_published = bool(prev["is_published"])
        target_cat_id = body.category_id if body.category_id is not None else prev["category_id"]
        cat_row = conn.execute(
            "SELECT rss_policy FROM blog_categories WHERE id = %s",
            (target_cat_id,),
        ).fetchone()
        if not cat_row:
            raise HTTPException(status_code=404, detail="Selected blog category not found")
        rss_val: bool | None = None
        if body.include_in_rss is not None or body.category_id is not None:
            cat_rss = cat_row[0]
            if cat_rss == "exclude":
                rss_val = False
            elif cat_rss == "include":
                rss_val = True
            elif body.include_in_rss is not None:
                rss_val = bool(body.include_in_rss)

        conn.execute(
            "UPDATE blog_posts SET "
            "category_id = COALESCE(%s, category_id), "
            "title = COALESCE(%s, title), "
            "lead_in = COALESCE(%s, lead_in), "
            "body = COALESCE(%s, body), "
            "tags = COALESCE(%s, tags), "
            "author_name = COALESCE(%s, author_name), "
            "is_featured = COALESCE(%s, is_featured), "
            "is_published = COALESCE(%s, is_published), "
            "publish_at = COALESCE(%s, publish_at), "
            "expires_at = CASE WHEN %s THEN %s ELSE expires_at END, "
            "include_in_rss = COALESCE(%s, include_in_rss), "
            "comment_policy_override = COALESCE(%s, comment_policy_override), "
            "image_alt = COALESCE(%s, image_alt), "
            "image_decorative = COALESCE(%s, image_decorative), "
            "updated_at = now() "
            "WHERE id = %s",
            (
                body.category_id,
                body.title.strip() if body.title is not None else None,
                body.lead_in.strip() if body.lead_in is not None else None,
                body.body.strip() if body.body is not None else None,
                tags_json,
                body.author_name.strip() if body.author_name is not None else None,
                body.is_featured,
                body.is_published,
                pub_dt,
                set_exp,
                exp_date,
                rss_val,
                body.comment_policy_override,
                body.image_alt.strip() if body.image_alt is not None else None,
                body.image_decorative,
                post_id,
            ),
        )
        full_row = conn.execute(
            sql.SQL(
                "SELECT {} FROM blog_posts p "
                "JOIN blog_categories c ON c.id = p.category_id "
                "{} WHERE p.id = %s"
            ).format(sql.SQL(_POST_JOIN_COLS), sql.SQL(_POST_COMMENT_COUNTS_JOIN)),
            (post_id,),
        ).fetchone()

        post = row_to_post(full_row)
        was_pending = prev["pending_announcement"] or ""
        if "notify_subscribers" in body.model_fields_set:
            send_subscribers = body.notify_subscribers
        else:
            send_subscribers = was_pending == "subscribers"
        pending = ""
        if post["computed_status"] == "scheduled":
            pending = "subscribers" if send_subscribers else "staff"
        if pending != was_pending:
            conn.execute("UPDATE blog_posts SET pending_announcement = %s WHERE id = %s", (pending, post_id))
            post["notify_on_publish"] = pending == "subscribers"
        if post["is_published"] and (not was_published or was_pending or body.notify_subscribers):
            _maybe_notify_on_publish(post, send_subscribers=send_subscribers, request=request, conn=conn)
    record_audit(user["username"], "blog.post_update", "blog_posts", str(post_id), f"Updated blog post #{post_id}")
    return post


@router.patch("/posts/{post_id}")
def update_post(
    post_id: int,
    body: PostPatch,
    request: Request,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Update a blog post's content, category, schedule, RSS flag, or publish state."""
    return edit_post(post_id, body, user, request=request)


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Delete a blog post and remove its uploaded cover image."""
    require_not_demo_mode("Deleting blog posts")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM blog_posts WHERE id = %s RETURNING id, title, image_key",
            (post_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Blog post not found")
    if row["image_key"]:
        remove_storage_objects([row["image_key"]])
    record_audit(user["username"], "blog.post_delete", "blog_posts", str(post_id), f"Deleted blog post #{post_id}: {row['title']}")
    return {"deleted": True, "id": post_id}


@router.post("/posts/{post_id}/image")
async def upload_post_image(
    post_id: int,
    file: UploadFile = File(...),
    image_alt: str | None = Form(default=None, max_length=500),
    image_decorative: bool | None = Form(default=None),
    user: dict = Depends(require_permission("blog.manage")),
):
    """Upload a featured cover image for a blog post."""
    require_not_demo_mode("Uploading blog post images")
    def _preflight_post() -> None:
        with pool.connection() as conn:
            existing = conn.execute("SELECT image_key FROM blog_posts WHERE id = %s", (post_id,)).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="Blog post not found")

    await run_in_threadpool(_preflight_post)
    obj_key, orig, ctype, raw = await _upload_validated_image(file, f"blog/posts/{post_id}")

    def _store_post_img() -> dict:
        with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                locked = conn.execute(
                    "SELECT image_key FROM blog_posts WHERE id = %s FOR UPDATE",
                    (post_id,),
                ).fetchone()
                if not locked:
                    raise HTTPException(status_code=404, detail="Blog post not found")
                old_key = locked[0]
                conn.execute(
                    "UPDATE blog_posts SET image_key = %s, image_filename = %s, updated_at = now(), "
                    # A replaced picture needs a new description; a first one keeps what was just saved.
                    "image_alt = CASE WHEN image_key = '' THEN image_alt ELSE '' END, "
                    "image_decorative = image_decorative AND image_key = '' WHERE id = %s",
                    (obj_key, orig, post_id),
                )
                if image_alt is not None or image_decorative is not None:
                    conn.execute(
                        "UPDATE blog_posts SET image_alt = %s, image_decorative = %s WHERE id = %s",
                        ((image_alt or "").strip(), bool(image_decorative), post_id),
                    )
                full_row = conn.execute(
                    sql.SQL(
                        "SELECT {} FROM blog_posts p "
                        "JOIN blog_categories c ON c.id = p.category_id "
                        "{} WHERE p.id = %s"
                    ).format(sql.SQL(_POST_JOIN_COLS), sql.SQL(_POST_COMMENT_COUNTS_JOIN)),
                    (post_id,),
                ).fetchone()
        if old_key and old_key != obj_key:
            remove_storage_objects([old_key])
        record_audit(user["username"], "blog.post_image", "blog_posts", str(post_id), f"Uploaded {orig} to blog post #{post_id}")
        return row_to_post(full_row)

    return await run_in_threadpool(_store_post_img)


@router.delete("/posts/{post_id}/image")
def delete_post_image(post_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Remove the featured cover image from a blog post."""
    require_not_demo_mode("Deleting blog post images")
    with pool.connection() as conn, conn.transaction():
        existing = conn.execute("SELECT image_key FROM blog_posts WHERE id = %s FOR UPDATE", (post_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Blog post not found")
        old_key = existing[0]
        conn.execute(
            "UPDATE blog_posts SET image_key = '', image_filename = '', image_alt = '', image_decorative = FALSE, "
            "updated_at = now() WHERE id = %s",
            (post_id,),
        )
        full_row = conn.execute(
            sql.SQL(
                "SELECT {} FROM blog_posts p "
                "JOIN blog_categories c ON c.id = p.category_id "
                "{} WHERE p.id = %s"
            ).format(sql.SQL(_POST_JOIN_COLS), sql.SQL(_POST_COMMENT_COUNTS_JOIN)),
            (post_id,),
        ).fetchone()
    if old_key:
        remove_storage_objects([old_key])
    record_audit(user["username"], "blog.post_image_delete", "blog_posts", str(post_id), f"Removed image from blog post #{post_id}")
    return row_to_post(full_row)


@router.get("/comments")
def list_comments(
    response: Response,
    status: str = "pending",
    post_id: int | None = None,
    limit: int = Query(default=300, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("blog.manage")),
):
    """List blog comments for staff moderation filtered by status or post."""
    clauses: list[str] = []
    params: list = []
    st = status.strip().lower()
    if st in COMMENT_STATUSES:
        clauses.append("cm.status = %s")
        params.append(st)
    if post_id is not None:
        clauses.append("cm.post_id = %s")
        params.append(post_id)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT cm.id, cm.post_id, cm.author_name, cm.author_email, cm.body, cm.status, "
            "       cm.moderated_by, cm.moderated_at, cm.created_at, p.title, p.slug, c.name "
            "FROM blog_comments cm "
            "JOIN blog_posts p ON p.id = cm.post_id "
            "JOIN blog_categories c ON c.id = p.category_id "
            f"{where} ORDER BY cm.created_at DESC, cm.id DESC LIMIT %s OFFSET %s",
            tuple(params + [limit + 1, offset]),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        cnt_rows = conn.execute(
            "SELECT status, COUNT(*) AS total FROM blog_comments GROUP BY status"
        ).fetchall()
    counts = {s: 0 for s in COMMENT_STATUSES}
    for db_row in cnt_rows:
        s, n = db_row["status"], db_row["total"]
        if s in counts:
            counts[s] = int(n)
    return {
        "counts": counts,
        "items": [
            {
                "id": r["id"],
                "post_id": r["post_id"],
                "author_name": r["author_name"],
                "author_email": r["author_email"],
                "body": r["body"],
                "status": r["status"],
                "moderated_by": r["moderated_by"],
                "moderated_at": r["moderated_at"].isoformat() if r["moderated_at"] else None,
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "post_title": r["title"],
                "post_slug": r["slug"],
                "category_name": r["name"],
            }
            for r in rows
        ],
    }


@router.patch("/comments/{comment_id}")
def moderate_comment(
    comment_id: int,
    body: CommentModerateIn,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Approve, reject, or return a blog comment to pending moderation."""
    require_not_demo_mode("Moderating blog comments")
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE blog_comments SET status = %s, moderated_by = %s, moderated_at = now() "
            "WHERE id = %s RETURNING id, post_id, status, moderated_by, moderated_at",
            (body.status, user["username"], comment_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Comment not found")
    record_audit(user["username"], "blog.comment_moderate", "blog_comments", str(comment_id), f"Set comment #{comment_id} -> {body.status}")
    return {
        "id": row["id"],
        "post_id": row["post_id"],
        "status": row["status"],
        "moderated_by": row["moderated_by"],
        "moderated_at": row["moderated_at"].isoformat() if row["moderated_at"] else None,
    }


@router.delete("/comments/{comment_id}")
def delete_comment(comment_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Permanently delete a blog comment."""
    require_not_demo_mode("Deleting blog comments")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM blog_comments WHERE id = %s RETURNING id, author_name",
            (comment_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Comment not found")
    record_audit(user["username"], "blog.comment_delete", "blog_comments", str(comment_id), f"Deleted comment #{comment_id} by {row['author_name']}")
    return {"deleted": True, "id": comment_id}
