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

from . import categories, comments, pictures, posts
from .helpers import CategoryIn, CategoryPatch, CommentModerateIn, PostIn, PostPatch
from ....answers.paging import Search
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....answers import DeletedOut
from .answers import PublicBlogCategoryOut
from .staff_answers import BlogCommentQueueOut, BlogPostOut, BlogCommentModeratedOut

router = APIRouter()


@router.get("/categories", response_model=list[PublicBlogCategoryOut], response_model_exclude_unset=True)
def list_categories(_: dict = Depends(require_permission("blog.manage"))):
    """List all blog categories for staff management."""
    return categories.all_categories()


@router.post("/categories", status_code=201, response_model=PublicBlogCategoryOut, response_model_exclude_unset=True)
def create_category(body: CategoryIn, user: dict = Depends(require_permission("blog.manage"))):
    """Create a new blog category with custom header text, comment policy, and RSS settings."""
    require_not_demo_mode("Creating blog categories")
    # audit-exempt: add_category calls record_audit()
    return categories.add_category(body, user["username"])


@router.patch("/categories/{category_id}", response_model=PublicBlogCategoryOut, response_model_exclude_unset=True)
def update_category(
    category_id: int,
    body: CategoryPatch,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Update an existing blog category."""
    require_not_demo_mode("Updating blog categories")
    # audit-exempt: change_category calls record_audit()
    return categories.change_category(category_id, body, user["username"])


@router.delete("/categories/{category_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_category(category_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Delete a blog category, its posts/comments, and clean up stored images."""
    require_not_demo_mode("Deleting blog categories")
    # audit-exempt: remove_category calls record_audit()
    categories.remove_category(category_id, user["username"])
    return {"deleted": True, "id": category_id}


@router.post("/categories/{category_id}/image", response_model=PublicBlogCategoryOut, response_model_exclude_unset=True)
async def upload_category_image(
    category_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("blog.manage")),
):
    """Upload a header image for a blog category."""
    require_not_demo_mode("Uploading blog category images")
    await run_in_threadpool(pictures.require_category, category_id)
    picture = await pictures.read_picture(file, f"blog/categories/{category_id}")

    # audit-exempt: set_category_picture calls record_audit()
    return await run_in_threadpool(pictures.set_category_picture, category_id, picture, user["username"])


@router.delete(
    "/categories/{category_id}/image", response_model=PublicBlogCategoryOut, response_model_exclude_unset=True,
)
def delete_category_image(category_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Remove the header image from a blog category."""
    require_not_demo_mode("Deleting blog category images")
    # audit-exempt: remove_category_picture calls record_audit()
    return pictures.remove_category_picture(category_id, user["username"])


@router.get("/posts", response_model=list[BlogPostOut], response_model_exclude_unset=True)
def list_posts(
    response: Response,
    category_id: int | None = None,
    status: Annotated[str, Query(max_length=64)] = "",
    q: Search = "",
    limit: int = Query(default=300, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("blog.manage")),
):
    """List all blog posts (including drafts, scheduled, and expired) for staff."""
    return posts.page_of(
        response, category_id=category_id, status=status.strip().lower(), search=q.strip(), limit=limit, offset=offset,
    )


@router.post("/posts", status_code=201, response_model=BlogPostOut, response_model_exclude_unset=True)
def create_post(
    body: PostIn,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Create a blog post in a category with tags, rich text, scheduling, RSS, and alerts."""
    # audit-exempt: add_post calls record_audit()
    return posts.add_post(body, user)


@router.patch("/posts/{post_id}", response_model=BlogPostOut, response_model_exclude_unset=True)
def update_post(
    post_id: int,
    body: PostPatch,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Update a blog post's content, category, schedule, RSS flag, or publish state."""
    # audit-exempt: edit_post calls record_audit()
    return posts.edit_post(post_id, body, user)


@router.delete("/posts/{post_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_post(post_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Delete a blog post and remove its uploaded cover image."""
    require_not_demo_mode("Deleting blog posts")
    # audit-exempt: remove_post calls record_audit()
    posts.remove_post(post_id, user["username"])
    return {"deleted": True, "id": post_id}


@router.post("/posts/{post_id}/image", response_model=BlogPostOut, response_model_exclude_unset=True)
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

    # audit-exempt: set_post_picture calls record_audit()
    return await run_in_threadpool(pictures.set_post_picture, post_id, picture, image_alt, image_decorative, user["username"])


@router.delete("/posts/{post_id}/image", response_model=BlogPostOut, response_model_exclude_unset=True)
def delete_post_image(post_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Remove the featured cover image from a blog post."""
    require_not_demo_mode("Deleting blog post images")
    # audit-exempt: remove_post_picture calls record_audit()
    return pictures.remove_post_picture(post_id, user["username"])


@router.get("/comments", response_model=BlogCommentQueueOut, response_model_exclude_unset=True)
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


@router.patch("/comments/{comment_id}", response_model=BlogCommentModeratedOut, response_model_exclude_unset=True)
def moderate_comment(
    comment_id: int,
    body: CommentModerateIn,
    user: dict = Depends(require_permission("blog.manage")),
):
    """Approve, reject, or return a blog comment to pending moderation."""
    require_not_demo_mode("Moderating blog comments")
    # audit-exempt: moderate calls record_audit()
    return comments.moderate(comment_id, body.status, user["username"])


@router.delete("/comments/{comment_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_comment(comment_id: int, user: dict = Depends(require_permission("blog.manage"))):
    """Permanently delete a blog comment."""
    require_not_demo_mode("Deleting blog comments")
    # audit-exempt: remove calls record_audit()
    comments.remove(comment_id, user["username"])
    return {"deleted": True, "id": comment_id}
