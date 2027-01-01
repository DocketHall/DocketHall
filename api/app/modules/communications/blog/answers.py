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

"""What the public blog endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ....answers import PublicAnswer
from .values import CommentPolicy, PostCommentPolicy, PostState, RssPolicy


class PublicBlogCategoryOut(PublicAnswer):
    id: int
    slug: str
    name: str
    description: str
    header_text: str
    has_image: bool
    image_url: str
    image_filename: str
    comment_policy: CommentPolicy
    allow_subscriptions: bool
    rss_policy: RssPolicy
    show_on_home: bool
    sort_order: int
    is_public: bool
    created_at: str
    updated_at: str
    post_count: int
    published_count: int


class PublicBlogPostOut(PublicAnswer):
    """A post. The last three fields are only in a staff preview."""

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
    notify_on_publish: bool | None = None


class PublicBlogOut(PublicAnswer):
    categories: list[PublicBlogCategoryOut]
    posts: list[PublicBlogPostOut]
    has_more: bool
    tags: list[str]


class PublicBlogCommentOut(PublicAnswer):
    id: int
    post_id: int
    author_name: str
    body: str
    created_at: str | None


class PublicBlogPostPageOut(PublicAnswer):
    post: PublicBlogPostOut
    category: PublicBlogCategoryOut | None
    comments: list[PublicBlogCommentOut]


class SubmittedBlogCommentOut(PublicAnswer):
    """A comment caught as spam answers without ``body`` and ``created_at``."""

    id: int
    post_id: int
    author_name: str
    status: str
    message: str
    body: str | None = None
    created_at: str | None = None
