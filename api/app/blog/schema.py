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

"""Blog tables, and an example blog for a demo."""
from __future__ import annotations

from psycopg.types.json import Jsonb

from ..db import pool
from ..auth.config import is_demo_mode
from ..locks import AdvisoryLock
from .. import migrations
from ..rows import returned_row


SCHEMA = """
CREATE TABLE IF NOT EXISTS blog_categories (
    id                  BIGSERIAL PRIMARY KEY,
    slug                TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL,
    description         TEXT NOT NULL DEFAULT '',
    header_text         TEXT NOT NULL DEFAULT '',
    image_key           TEXT NOT NULL DEFAULT '',
    image_filename      TEXT NOT NULL DEFAULT '',
    comment_policy      TEXT NOT NULL DEFAULT 'moderated',
    allow_subscriptions BOOLEAN NOT NULL DEFAULT TRUE,
    rss_policy          TEXT NOT NULL DEFAULT 'always_ask',
    show_on_home        BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order          INTEGER NOT NULL DEFAULT 0,
    is_public           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS blog_posts (
    id                      BIGSERIAL PRIMARY KEY,
    category_id             BIGINT NOT NULL REFERENCES blog_categories(id) ON DELETE CASCADE,
    slug                    TEXT NOT NULL UNIQUE,
    title                   TEXT NOT NULL,
    lead_in                 TEXT NOT NULL DEFAULT '',
    body                    TEXT NOT NULL DEFAULT '',
    tags                    JSONB NOT NULL DEFAULT '[]'::jsonb,
    author_name             TEXT NOT NULL DEFAULT '',
    image_key               TEXT NOT NULL DEFAULT '',
    image_filename          TEXT NOT NULL DEFAULT '',
    is_featured             BOOLEAN NOT NULL DEFAULT FALSE,
    is_published            BOOLEAN NOT NULL DEFAULT FALSE,
    publish_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at              DATE,
    include_in_rss          BOOLEAN NOT NULL DEFAULT TRUE,
    comment_policy_override TEXT NOT NULL DEFAULT 'inherit',
    created_by              TEXT NOT NULL DEFAULT '',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Announcement owed when a scheduled post goes live: '' (none), 'staff', or 'subscribers' (staff too).
ALTER TABLE blog_posts ADD COLUMN IF NOT EXISTS pending_announcement TEXT NOT NULL DEFAULT '';
-- Cover image text alternative. An empty image_alt with image_decorative FALSE means "not yet described".
ALTER TABLE blog_posts ADD COLUMN IF NOT EXISTS image_alt TEXT NOT NULL DEFAULT '';
ALTER TABLE blog_posts ADD COLUMN IF NOT EXISTS image_decorative BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS blog_posts_pub_idx ON blog_posts(category_id, is_published, publish_at DESC);
CREATE TABLE IF NOT EXISTS blog_comments (
    id           BIGSERIAL PRIMARY KEY,
    post_id      BIGINT NOT NULL REFERENCES blog_posts(id) ON DELETE CASCADE,
    author_name  TEXT NOT NULL,
    author_email TEXT NOT NULL DEFAULT '',
    body         TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    moderated_by TEXT NOT NULL DEFAULT '',
    moderated_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS blog_comments_post_status_idx ON blog_comments(post_id, status, id DESC);
"""

TABLES = """
CREATE TABLE blog_categories (
    id                  BIGSERIAL PRIMARY KEY,
    slug                TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL,
    description         TEXT NOT NULL DEFAULT '',
    header_text         TEXT NOT NULL DEFAULT '',
    image_key           TEXT NOT NULL DEFAULT '',
    image_filename      TEXT NOT NULL DEFAULT '',
    comment_policy      TEXT NOT NULL DEFAULT 'moderated'
        CONSTRAINT blog_categories_comment_policy_allowed CHECK (comment_policy IN ('disabled', 'moderated', 'open')),
    allow_subscriptions BOOLEAN NOT NULL DEFAULT TRUE,
    rss_policy          TEXT NOT NULL DEFAULT 'always_ask'
        CONSTRAINT blog_categories_rss_policy_allowed CHECK (rss_policy IN ('always_ask', 'include', 'exclude')),
    show_on_home        BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order          INTEGER NOT NULL DEFAULT 0,
    is_public           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE blog_posts (
    id                      BIGSERIAL PRIMARY KEY,
    category_id             BIGINT NOT NULL REFERENCES blog_categories(id) ON DELETE CASCADE,
    slug                    TEXT NOT NULL UNIQUE,
    title                   TEXT NOT NULL,
    lead_in                 TEXT NOT NULL DEFAULT '',
    body                    TEXT NOT NULL DEFAULT '',
    tags                    JSONB NOT NULL DEFAULT '[]'::jsonb,
    author_name             TEXT NOT NULL DEFAULT '',
    image_key               TEXT NOT NULL DEFAULT '',
    image_filename          TEXT NOT NULL DEFAULT '',
    is_featured             BOOLEAN NOT NULL DEFAULT FALSE,
    is_published            BOOLEAN NOT NULL DEFAULT FALSE,
    publish_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at              DATE,
    include_in_rss          BOOLEAN NOT NULL DEFAULT TRUE,
    comment_policy_override TEXT NOT NULL DEFAULT 'inherit'
        CONSTRAINT blog_posts_comment_policy_override_allowed CHECK (comment_policy_override IN (
            'inherit', 'disabled', 'moderated', 'open'
        )),
    created_by              TEXT NOT NULL DEFAULT '',
    -- Announcement owed when a scheduled post goes live: '' (none), 'staff', or 'subscribers' (staff too).
    pending_announcement    TEXT NOT NULL DEFAULT '',
    -- Cover image text alternative. An empty image_alt with image_decorative FALSE means "not yet described".
    image_alt               TEXT NOT NULL DEFAULT '',
    image_decorative        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX blog_posts_pub_idx ON blog_posts (category_id, is_published, publish_at DESC);

CREATE TABLE blog_comments (
    id           BIGSERIAL PRIMARY KEY,
    post_id      BIGINT NOT NULL REFERENCES blog_posts(id) ON DELETE CASCADE,
    author_name  TEXT NOT NULL,
    author_email TEXT NOT NULL DEFAULT '',
    body         TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending'
        CONSTRAINT blog_comments_status_allowed CHECK (status IN ('pending', 'approved', 'rejected')),
    moderated_by TEXT NOT NULL DEFAULT '',
    moderated_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX blog_comments_post_status_idx ON blog_comments (post_id, status, id DESC);
"""

_SEED_CATEGORIES = [
    {
        "slug": "city-updates",
        "name": "City Updates",
        "description": "Official updates from City Hall, department projects, and seasonal service reminders.",
        "header_text": (
            "## Welcome to City Updates\n\n"
            "Stay informed on public works projects, council initiatives, seasonal service schedules, "
            "and municipal programs affecting our community."
        ),
        "comment_policy": "moderated",
        "allow_subscriptions": True,
        "rss_policy": "always_ask",
        "show_on_home": True,
        "sort_order": 1,
    },
    {
        "slug": "community-spotlight",
        "name": "Community Spotlight",
        "description": "Local highlights, volunteer recognition, parks programs, and neighborhood stories.",
        "header_text": (
            "## Community Spotlight\n\n"
            "Celebrating local initiatives, seasonal events, and civic partnerships across town."
        ),
        "comment_policy": "moderated",
        "allow_subscriptions": True,
        "rss_policy": "include",
        "show_on_home": True,
        "sort_order": 2,
    },
]

_SEED_POST = {
    "category_slug": "city-updates",
    "slug": "welcome-to-our-community-blog",
    "title": "Welcome to Our Community Blog",
    "lead_in": (
        "Follow city updates, project milestones, and seasonal reminders — subscribe by email or RSS "
        "and share your feedback."
    ),
    "body": (
        "Welcome to the municipal blog! Here city departments and leadership can publish detailed updates, "
        "explain upcoming capital improvements, and highlight community programs.\n\n"
        "### Ways to Stay Connected\n\n"
        "- **Email Subscriptions:** Sign up on the Public Portal to receive automatic alerts when new posts go live.\n"
        "- **RSS Feeds:** Subscribe to the full blog feed or individual categories in your preferred reader.\n"
        "- **Resident Comments:** Share questions or feedback below on articles where commenting is enabled.\n\n"
        "> Tip for Staff: Sign in with Blog permissions to edit this welcome post, customize category header text, "
        "or create new articles using Live Edit."
    ),
    "tags": ["City Hall", "Announcements"],
    "author_name": "City Communications",
    "is_featured": True,
    "is_published": True,
    "include_in_rss": True,
}


def bootstrap() -> None:
    """Create blog tables. Demo sites also get sample categories and a starter post."""
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.BLOG_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
        if is_demo_mode() and returned_row(conn.execute("SELECT COUNT(*) FROM blog_categories"))[0] == 0:
            cat_ids: dict[str, int] = {}
            for cat in _SEED_CATEGORIES:
                row = conn.execute(
                    "INSERT INTO blog_categories "
                    "(slug, name, description, header_text, comment_policy, allow_subscriptions, "
                    " rss_policy, show_on_home, sort_order, is_public) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE) "
                    "ON CONFLICT (slug) DO NOTHING RETURNING id",
                    (
                        cat["slug"],
                        cat["name"],
                        cat["description"],
                        cat["header_text"],
                        cat["comment_policy"],
                        cat["allow_subscriptions"],
                        cat["rss_policy"],
                        cat["show_on_home"],
                        cat["sort_order"],
                    ),
                ).fetchone()
                if row:
                    cat_ids[str(cat["slug"])] = row[0]
            cid = cat_ids.get(str(_SEED_POST["category_slug"]))
            if cid:
                conn.execute(
                    "INSERT INTO blog_posts "
                    "(category_id, slug, title, lead_in, body, tags, author_name, is_featured, "
                    " is_published, include_in_rss, created_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'system') "
                    "ON CONFLICT (slug) DO NOTHING",
                    (
                        cid,
                        _SEED_POST["slug"],
                        _SEED_POST["title"],
                        _SEED_POST["lead_in"],
                        _SEED_POST["body"],
                        Jsonb(_SEED_POST["tags"]),
                        _SEED_POST["author_name"],
                        _SEED_POST["is_featured"],
                        _SEED_POST["is_published"],
                        _SEED_POST["include_in_rss"],
                    ),
                )
