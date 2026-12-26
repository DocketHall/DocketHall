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

"""Blog endpoints for staff: categories, posts, their pictures, and comments.

Each checks the request and the permission. The rules are in ``categories``, ``posts``, ``publishing``, ``pictures``
and ``comments``, and the SQL in ``queries``. What the public sees is in ``public``.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from . import categories, comments, pictures, posts, publishing
from .helpers import CategoryIn, CategoryPatch, CommentModerateIn, PostIn, PostPatch
from .posts import add_post, edit_post
from .publishing import run_scheduled_publishing
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission

__all__ = ["add_post", "edit_post", "router", "run_scheduled_publishing"]

router = APIRouter()


@router.get("/recipients")
def count_blog_recipients(_: dict = Depends(require_permission("blog.manage"))):
    """How many subscribers publishing a post would email, to show before staff confirm."""
    return {"recipients": publishing.recipients()}


@router.get("/categories")
def list_categories(_: dict = Depends(require_permission("blog.manage"))):
    """List all blog categories for staff management."""
    return categories.all_categories()


@router.post("/categories", status_code=201)
def create_category(body: CategoryIn, user: dict = Depends(require_permission("blog.manage"))):
    """Create a new blog category with custom header text, comment policy, and RSS settings."""
    require_not_demo_mode("Creating blog categories")
    category = categories.add_category(body)
    record_audit(user["username"], "blog.category_create", "blog_categories", str(category["id"]), f"Created blog category '{category['name']}'")
    return category


@router.patch("/categories/{category_id}")
def update_category(
    category_id: int,
    body: CategoryPatch,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Update an existing blog category."""
    require_not_demo_mode("Updating blog categories")
    category = categories.change_category(category_id, body)
    record_audit(user["username"], "blog.category_update", "blog_categories", str(category_id), f"Updated blog category #{category_id}")
    return category


@router.delete("/categories/{category_id}")
def delete_category(category_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Delete a blog category, its posts/comments, and clean up stored images."""
    require_not_demo_mode("Deleting blog categories")
    name = categories.remove_category(category_id)
    record_audit(user["username"], "blog.category_delete", "blog_categories", str(category_id), f"Deleted blog category #{category_id}: {name}")
    return {"deleted": True, "id": category_id}


@router.post("/categories/{category_id}/image")
async def upload_category_image(
    category_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("blog.manage")),
):
    """Upload a header image for a blog category."""
    require_not_demo_mode("Uploading blog category images")
    await run_in_threadpool(pictures.require_category, category_id)
    picture = await pictures.read_picture(file, f"blog/categories/{category_id}")

    def store() -> dict:
        category = pictures.set_category_picture(category_id, picture)
        record_audit(user["username"], "blog.category_image", "blog_categories", str(category_id), f"Uploaded {picture.filename} to category #{category_id}")
        return category

    return await run_in_threadpool(store)


@router.delete("/categories/{category_id}/image")
def delete_category_image(category_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Remove the header image from a blog category."""
    require_not_demo_mode("Deleting blog category images")
    category = pictures.remove_category_picture(category_id)
    record_audit(user["username"], "blog.category_image_delete", "blog_categories", str(category_id), f"Removed image from category #{category_id}")
    return category


@router.get("/posts")
def list_posts(
    response: Response,
    category_id: int | None = None,
    status: Annotated[str, Query(max_length=64)] = "",
    q: Annotated[str, Query(max_length=200)] = "",
    limit: int = Query(default=300, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("blog.manage")),
):
    """List all blog posts (including drafts, scheduled, and expired) for staff."""
    return posts.page_of(
        response, category_id=category_id, status=status.strip().lower(), search=q.strip(), limit=limit, offset=offset,
    )


@router.post("/posts", status_code=201)
def create_post(
    body: PostIn,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Create a blog post in a category with tags, rich text, scheduling, RSS, and alerts."""
    # audit-exempt: add_post calls record_audit()
    return add_post(body, user)


@router.patch("/posts/{post_id}")
def update_post(
    post_id: int,
    body: PostPatch,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Update a blog post's content, category, schedule, RSS flag, or publish state."""
    # audit-exempt: edit_post calls record_audit()
    return edit_post(post_id, body, user)


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Delete a blog post and remove its uploaded cover image."""
    require_not_demo_mode("Deleting blog posts")
    title = posts.remove_post(post_id)
    record_audit(user["username"], "blog.post_delete", "blog_posts", str(post_id), f"Deleted blog post #{post_id}: {title}")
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
    await run_in_threadpool(pictures.require_post, post_id)
    picture = await pictures.read_picture(file, f"blog/posts/{post_id}")

    def store() -> dict:
        post = pictures.set_post_picture(post_id, picture, image_alt, image_decorative)
        record_audit(user["username"], "blog.post_image", "blog_posts", str(post_id), f"Uploaded {picture.filename} to blog post #{post_id}")
        return post

    return await run_in_threadpool(store)


@router.delete("/posts/{post_id}/image")
def delete_post_image(post_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Remove the featured cover image from a blog post."""
    require_not_demo_mode("Deleting blog post images")
    post = pictures.remove_post_picture(post_id)
    record_audit(user["username"], "blog.post_image_delete", "blog_posts", str(post_id), f"Removed image from blog post #{post_id}")
    return post


@router.get("/comments")
def list_comments(
    response: Response,
    status: Annotated[str, Query(max_length=64)] = "pending",
    post_id: int | None = None,
    limit: int = Query(default=300, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("blog.manage")),
):
    """List blog comments for staff moderation filtered by status or post."""
    return comments.page_of(response, status=status.strip().lower(), post_id=post_id, limit=limit, offset=offset)


@router.patch("/comments/{comment_id}")
def moderate_comment(
    comment_id: int,
    body: CommentModerateIn,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Approve, reject, or return a blog comment to pending moderation."""
    require_not_demo_mode("Moderating blog comments")
    comment = comments.moderate(comment_id, body.status, user["username"])
    record_audit(user["username"], "blog.comment_moderate", "blog_comments", str(comment_id), f"Set comment #{comment_id} -> {body.status}")
    return comment


@router.delete("/comments/{comment_id}")
def delete_comment(comment_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Permanently delete a blog comment."""
    require_not_demo_mode("Deleting blog comments")
    author = comments.remove(comment_id)
    record_audit(user["username"], "blog.comment_delete", "blog_comments", str(comment_id), f"Deleted comment #{comment_id} by {author}")
    return {"deleted": True, "id": comment_id}
