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

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from typing import Any

from ..answers import Answer


class PublicBlogCategoryOut(Answer):
    id: int
    slug: str
    name: str
    description: str
    header_text: str
    has_image: bool
    image_url: str
    image_filename: str
    comment_policy: str
    allow_subscriptions: bool
    rss_policy: str
    show_on_home: bool
    sort_order: int
    is_public: bool
    created_at: str | None
    updated_at: str | None
    post_count: int
    published_count: int


class PublicBlogPostOut(Answer):
    """A post. The last three fields are only in a staff preview."""

    id: int
    category_id: int
    slug: str
    title: str
    lead_in: str
    body: str
    tags: list[Any]
    author_name: str
    has_image: bool
    image_url: str
    image_filename: str
    image_alt: str
    image_decorative: bool
    is_featured: bool
    is_published: bool
    publish_at: str | None
    expires_at: str | None
    include_in_rss: bool
    in_rss: bool
    comment_policy_override: str
    effective_comment_policy: str
    created_at: str | None
    updated_at: str | None
    category_slug: str
    category_name: str
    category_comment_policy: str
    category_rss_policy: str
    category_allow_subscriptions: bool
    category_is_public: bool
    computed_status: str
    approved_comment_count: int
    created_by: str | None = None
    pending_comment_count: int | None = None
    notify_on_publish: bool | None = None


class PublicBlogOut(Answer):
    categories: list[PublicBlogCategoryOut]
    posts: list[PublicBlogPostOut]
    has_more: bool
    tags: list[str]


class PublicBlogCommentOut(Answer):
    id: int
    post_id: int
    author_name: str
    body: str
    created_at: str | None


class PublicBlogPostPageOut(Answer):
    post: PublicBlogPostOut
    category: PublicBlogCategoryOut | None
    comments: list[PublicBlogCommentOut]


class SubmittedBlogCommentOut(Answer):
    """A comment caught as spam answers without ``body`` and ``created_at``."""

    id: int
    post_id: int
    author_name: str
    status: str
    message: str
    body: str | None = None
    created_at: str | None = None
