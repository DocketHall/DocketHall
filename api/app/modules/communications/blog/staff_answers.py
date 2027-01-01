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

"""What the endpoints for signed-in people answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ....answers import Answer
from .values import CommentPolicy, CommentStatus, PostCommentPolicy, PostState, RssPolicy


class BlogPostOut(Answer):
    id: int
    category_id: int
    slug: str
    title: str
    lead_in: str
    body: str
    tags: list[str]
    author_name: str
    has_image: bool
    image_url: str
    image_filename: str
    image_alt: str
    image_decorative: bool
    is_featured: bool
    is_published: bool
    publish_at: str
    expires_at: str | None
    include_in_rss: bool
    in_rss: bool
    comment_policy_override: PostCommentPolicy
    effective_comment_policy: CommentPolicy
    created_at: str
    updated_at: str
    category_slug: str
    category_name: str
    category_comment_policy: CommentPolicy
    category_rss_policy: RssPolicy
    category_allow_subscriptions: bool
    category_is_public: bool
    computed_status: PostState
    approved_comment_count: int
    created_by: str
    pending_comment_count: int
    notify_on_publish: bool


class QueuedBlogCommentOut(Answer):
    id: int
    post_id: int
    author_name: str
    author_email: str
    body: str
    status: CommentStatus
    moderated_by: str
    moderated_at: str | None
    created_at: str
    post_title: str
    post_slug: str
    category_name: str


class BlogCommentCountsOut(Answer):
    pending: int
    approved: int
    rejected: int


class BlogCommentQueueOut(Answer):
    counts: BlogCommentCountsOut
    items: list[QueuedBlogCommentOut]


class BlogCommentModeratedOut(Answer):
    id: int
    post_id: int
    status: str
    moderated_by: str
    moderated_at: str | None
