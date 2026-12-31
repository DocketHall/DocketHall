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

"""The SQL behind blog categories, posts and comments, for the staff screens and the assistant."""
from __future__ import annotations

from datetime import datetime

from psycopg import sql

from ....text.search_words import containing, each_word
from ....values.civic_time import CITY_TODAY_SQL, on_show
from ....db.rows import Conn, Row, returned_row
from ....values.slugs import slugify
from ....saving.writes import NOW, insert_row, update_row

CATEGORY_COLS = (
    "id, slug, name, description, header_text, image_key, image_filename, "
    "comment_policy, allow_subscriptions, rss_policy, show_on_home, sort_order, "
    "is_public, created_at, updated_at"
)
# The posts anyone can read now.
PUBLIC_POSTS = f"(c.is_public AND {on_show('p.')})"
# A post with its category (c) and the number of its comments (cm).
POST_COLS = (
    "p.id, p.category_id, p.slug, p.title, p.lead_in, p.body, p.tags, p.author_name, "
    "p.image_key, p.image_filename, p.is_featured, p.is_published, p.publish_at, p.expires_at, "
    "p.include_in_rss, p.comment_policy_override, p.created_by, p.created_at, p.updated_at, "
    "c.slug AS category_slug, c.name AS category_name, c.comment_policy, c.rss_policy, c.allow_subscriptions, "
    "c.is_public, "
    "COALESCE(cm.approved_cnt, 0) AS approved_count, COALESCE(cm.pending_cnt, 0) AS pending_count, "
    f"p.pending_announcement, {PUBLIC_POSTS} AS is_public_now, {CITY_TODAY_SQL} AS city_today, p.image_alt, p.image_decorative"
)
COMMENT_COUNTS_JOIN = (
    "LEFT JOIN ("
    "  SELECT post_id, "
    "         COUNT(*) FILTER (WHERE status = 'approved') AS approved_cnt, "
    "         COUNT(*) FILTER (WHERE status = 'pending') AS pending_cnt "
    "  FROM blog_comments GROUP BY post_id"
    ") cm ON cm.post_id = p.id"
)
# Same rules as rules.compute_post_status, applied in SQL so paging counts stay right.
_POST_STATUS_SQL = {
    "draft": "p.is_published = FALSE",
    "scheduled": "p.is_published = TRUE AND p.publish_at > now()",
    "expired": f"p.is_published = TRUE AND p.publish_at <= now() AND p.expires_at < {CITY_TODAY_SQL}",
    "published": on_show("p."),
}


def unique_slug(conn: Conn, table: str, raw: str, fallback: str) -> str:
    base = slugify(raw, fallback=fallback, max_len=64)
    taken = sql.SQL("SELECT 1 FROM {} WHERE slug = %s").format(sql.Identifier(table))
    candidate = base
    n = 2
    while conn.execute(taken, (candidate,)).fetchone():
        suffix = f"-{n}"
        candidate = f"{base[: max(1, 64 - len(suffix))].rstrip('-')}{suffix}"
        n += 1
    return candidate


# ------------------------------------------------------------------ categories


def all_categories(conn: Conn) -> list[Row]:
    """Each with the number of its posts, and of those that are up now."""
    return conn.execute(
        f"SELECT {CATEGORY_COLS}, "
        "(SELECT COUNT(*) FROM blog_posts bp WHERE bp.category_id = blog_categories.id) AS post_count, "
        f"(SELECT COUNT(*) FROM blog_posts p WHERE p.category_id = blog_categories.id AND {_POST_STATUS_SQL['published']}) AS published_count "
        "FROM blog_categories ORDER BY sort_order ASC, name ASC"
    ).fetchall()


def first_category_id(conn: Conn) -> int:
    """The category for a post whose author did not choose one. Makes "City News" when there are none."""
    row = conn.execute("SELECT id FROM blog_categories ORDER BY id ASC LIMIT 1").fetchone()
    return (row or insert_row(conn, "blog_categories", {"name": "City News", "slug": "city-news"}))["id"]


def category_rss_policy(conn: Conn, category_id: int) -> str | None:
    """None when there is no such category."""
    row = conn.execute("SELECT rss_policy FROM blog_categories WHERE id = %s", (category_id,)).fetchone()
    return row["rss_policy"] if row else None


def category_exists(conn: Conn, category_id: int) -> bool:
    return conn.execute("SELECT 1 FROM blog_categories WHERE id = %s", (category_id,)).fetchone() is not None


def lock_category(conn: Conn, category_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, name, is_public, image_key, image_filename FROM blog_categories WHERE id = %s FOR UPDATE", (category_id,)
    ).fetchone()


def posts_by_status(conn: Conn, category_id: int, status: str) -> list[int]:
    """The IDs of its posts that are "draft", "scheduled", "expired" or "published", whether or not it is hidden."""
    rows = conn.execute(
        f"SELECT p.id FROM blog_posts p WHERE p.category_id = %s AND ({_POST_STATUS_SQL[status]})", (category_id,)
    ).fetchall()
    return [r["id"] for r in rows]


def insert_category(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "blog_categories", values, CATEGORY_COLS)


def update_category(conn: Conn, category_id: int, changes: dict) -> Row | None:
    return update_row(conn, "blog_categories", {**changes, "updated_at": NOW}, {"id": category_id}, CATEGORY_COLS)


def contents(conn: Conn, category_id: int) -> tuple[int, int]:
    """How many posts a category has, and how many comments they have."""
    row = returned_row(conn.execute(
        "SELECT count(DISTINCT p.id) AS posts, count(c.id) AS comments FROM blog_posts p "
        "LEFT JOIN blog_comments c ON c.post_id = p.id WHERE p.category_id = %s", (category_id,)
    ))
    return row["posts"], row["comments"]


def count_comments(conn: Conn, post_id: int) -> int:
    return returned_row(conn.execute("SELECT count(*) AS n FROM blog_comments WHERE post_id = %s", (post_id,)))["n"]


def delete_category(conn: Conn, category_id: int) -> None:
    """Deletes its posts and their comments too."""
    conn.execute("DELETE FROM blog_categories WHERE id = %s", (category_id,))


def post_image_keys(conn: Conn, category_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT image_key FROM blog_posts WHERE category_id = %s AND image_key <> ''", (category_id,)
    ).fetchall()
    return [r["image_key"] for r in rows]


# ------------------------------------------------------------------ posts


def posts_page(conn: Conn, *, category_id: int | None, search: str, status: str, limit: int, offset: int) -> list[Row]:
    """Every post for staff, drafts too. An unknown status is ignored."""
    clauses: list[sql.Composable] = []
    params: list = []
    if category_id is not None:
        clauses.append(sql.SQL("p.category_id = %s"))
        params.append(category_id)
    if search:
        clauses.append(sql.SQL("concat_ws(' ', p.title, p.lead_in, p.body, p.tags::text) ILIKE ALL(%s)"))
        params.append(each_word(search))
    if status in _POST_STATUS_SQL:
        clauses.append(sql.SQL(_POST_STATUS_SQL[status]))
    where = (sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)) if clauses else sql.SQL("")
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM blog_posts p "
            "JOIN blog_categories c ON c.id = p.category_id "
            "{} "
            "{} "
            "ORDER BY p.is_featured DESC, p.publish_at DESC, p.id DESC LIMIT %s OFFSET %s"
        ).format(sql.SQL(POST_COLS), sql.SQL(COMMENT_COUNTS_JOIN), where),
        (*params, limit, offset),
    ).fetchall()


def latest_posts(conn: Conn, *, public_only: bool, published: bool | None = None, search: str = "", limit: int) -> list[Row]:
    """The last ones added, for the assistant. `published` picks drafts or published posts; None is both."""
    return conn.execute(
        "SELECT p.id, p.slug, p.title, p.lead_in, p.is_published, p.publish_at "
        "FROM blog_posts p JOIN blog_categories c ON c.id = p.category_id "
        f"WHERE {PUBLIC_POSTS if public_only else 'TRUE'} "
        "AND (%(published)s::boolean IS NULL OR p.is_published = %(published)s) "
        "AND concat_ws(' ', p.title, p.lead_in, p.slug) ILIKE ALL(%(q)s) "
        "ORDER BY p.id DESC LIMIT %(limit)s",
        {"published": published, "q": each_word(search), "limit": limit},
    ).fetchall()


def posts_mentioning(conn: Conn, words: list[str], *, public_only: bool, limit: int) -> list[Row]:
    """The last posts added with any of these words in them, for the assistant."""
    return conn.execute(
        "SELECT p.slug, p.title, p.lead_in, p.body FROM blog_posts p JOIN blog_categories c ON c.id = p.category_id "
        f"WHERE {PUBLIC_POSTS if public_only else 'TRUE'} "
        "AND concat_ws(' ', p.title, p.lead_in, p.body) ILIKE ANY(%(words)s) "
        "ORDER BY p.id DESC LIMIT %(limit)s",
        {"words": [containing(word) for word in words], "limit": limit},
    ).fetchall()


def post(conn: Conn, post_id: int) -> Row:
    """A post that is known to exist."""
    return returned_row(conn.execute(
        f"SELECT {POST_COLS} FROM blog_posts p "
        "JOIN blog_categories c ON c.id = p.category_id "
        f"{COMMENT_COUNTS_JOIN} WHERE p.id = %s",
        (post_id,),
    ))


def post_exists(conn: Conn, post_id: int) -> bool:
    return conn.execute("SELECT 1 FROM blog_posts WHERE id = %s", (post_id,)).fetchone() is not None


def lock_post(conn: Conn, post_id: int) -> Row | None:
    return conn.execute(
        "SELECT p.is_published, p.category_id, c.is_public AS category_is_public, p.pending_announcement, p.image_key, "
        "       p.image_filename FROM blog_posts p JOIN blog_categories c ON c.id = p.category_id "
        "WHERE p.id = %s FOR UPDATE OF p",
        (post_id,),
    ).fetchone()


def insert_post(conn: Conn, values: dict) -> int:
    return insert_row(conn, "blog_posts", values)["id"]


def update_post(conn: Conn, post_id: int, changes: dict) -> None:
    update_row(conn, "blog_posts", {**changes, "updated_at": NOW}, {"id": post_id})


def set_pending_announcement(conn: Conn, post_id: int, pending: str) -> None:
    conn.execute("UPDATE blog_posts SET pending_announcement = %s WHERE id = %s", (pending, post_id))


def claim_due_announcements(conn: Conn, now: datetime) -> list[Row]:
    """Posts that have gone live and were not announced, without those another process is announcing.

    Each is marked as announced; `pending_announcement` says who is to be told.
    """
    return conn.execute(
        "WITH due AS ("
        "  SELECT id, pending_announcement FROM blog_posts "
        "  WHERE pending_announcement <> '' AND is_published = TRUE AND publish_at <= %s "
        "  FOR UPDATE SKIP LOCKED"
        ") UPDATE blog_posts p SET pending_announcement = '' FROM due WHERE p.id = due.id "
        "RETURNING p.id, due.pending_announcement",
        (now,),
    ).fetchall()


def delete_post(conn: Conn, post_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM blog_posts p USING blog_categories c WHERE c.id = p.category_id AND p.id = %s "
        f"RETURNING p.id, p.title, {PUBLIC_POSTS} AS is_public_now, p.image_key",
        (post_id,),
    ).fetchone()


# ------------------------------------------------------------------ comments


def comments_page(conn: Conn, *, status: str | None, post_id: int | None, limit: int, offset: int) -> list[Row]:
    """The newest comments, with the post and category each is on."""
    return conn.execute(
        "SELECT cm.id, cm.post_id, cm.author_name, cm.author_email, cm.body, cm.status, "
        "       cm.moderated_by, cm.moderated_at, cm.created_at, p.title, p.slug, c.name "
        "FROM blog_comments cm "
        "JOIN blog_posts p ON p.id = cm.post_id "
        "JOIN blog_categories c ON c.id = p.category_id "
        "WHERE (%(status)s::text IS NULL OR cm.status = %(status)s) "
        "AND (%(post_id)s::bigint IS NULL OR cm.post_id = %(post_id)s) "
        "ORDER BY cm.created_at DESC, cm.id DESC LIMIT %(limit)s OFFSET %(offset)s",
        {"status": status, "post_id": post_id, "limit": limit, "offset": offset},
    ).fetchall()


def comments_by_status(conn: Conn, post_id: int | None) -> dict[str, int]:
    rows = conn.execute(
        "SELECT status, COUNT(*) AS total FROM blog_comments WHERE %s::bigint IS NULL OR post_id = %s GROUP BY status",
        (post_id, post_id),
    ).fetchall()
    return {r["status"]: r["total"] for r in rows}


def moderate_comment(conn: Conn, comment_id: int, status: str, username: str) -> Row | None:
    return conn.execute(
        "UPDATE blog_comments SET status = %s, moderated_by = %s, moderated_at = now() "
        "WHERE id = %s RETURNING id, post_id, status, moderated_by, moderated_at",
        (status, username, comment_id),
    ).fetchone()


def delete_comment(conn: Conn, comment_id: int) -> Row | None:
    return conn.execute("DELETE FROM blog_comments WHERE id = %s RETURNING id, author_name", (comment_id,)).fetchone()
