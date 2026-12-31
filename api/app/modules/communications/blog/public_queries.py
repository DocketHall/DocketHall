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

"""The SQL behind what everyone can read of the blog, and the comments they send."""
from __future__ import annotations

from psycopg import sql

from ....values.slugs import is_id
from ....db.rows import Conn, Row, returned_row
from ....text.search_words import each_word
from .queries import CATEGORY_COLS, COMMENT_COUNTS_JOIN, POST_COLS, PUBLIC_POSTS


def _choice(home_only: bool, tag: str, text: str) -> tuple[list[sql.Composable], list]:
    """The conditions that pick the public posts somebody asked for in any category, and their values."""
    clauses: list[sql.Composable] = [sql.SQL(PUBLIC_POSTS)]
    params: list = []
    if home_only:
        clauses.append(sql.SQL("c.show_on_home = TRUE"))
    if tag:
        clauses.append(sql.SQL(
            "EXISTS (SELECT 1 FROM jsonb_array_elements_text("
            "CASE WHEN jsonb_typeof(p.tags) = 'array' THEN p.tags ELSE '[]'::jsonb END) t(tag) "
            "WHERE LOWER(t.tag) = %s)"
        ))
        params.append(tag)
    if text:
        clauses.append(sql.SQL("concat_ws(' ', p.title, p.lead_in, p.body, p.tags::text) ILIKE ALL(%s)"))
        params.append(each_word(text))
    return clauses, params


def public_categories(conn: Conn, *, home_only: bool, tag: str, text: str) -> list[Row]:
    """Each with the number of posts that choosing it would list, so the search and the tag count too."""
    clauses, params = _choice(home_only, tag, text)
    return conn.execute(
        sql.SQL(
            "SELECT {}, (SELECT COUNT(*) FROM blog_posts p JOIN blog_categories c ON c.id = p.category_id "
            "WHERE p.category_id = blog_categories.id AND {}) AS found "
            "FROM blog_categories WHERE is_public = TRUE ORDER BY sort_order ASC, name ASC"
        ).format(sql.SQL(CATEGORY_COLS), sql.SQL(" AND ").join(clauses)),
        tuple(params),
    ).fetchall()


def public_posts(conn: Conn, *, category: str, home_only: bool, tag: str, text: str, limit: int, offset: int) -> list[Row]:
    clauses, params = _choice(home_only, tag, text)
    if category:
        clauses.append(sql.SQL("LOWER(c.slug) = %s"))
        params.append(category)
    where = sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)
    # The home page shows the latest posts, so a pinned older one does not come before them there.
    order = sql.SQL("p.publish_at DESC, p.id DESC" if home_only else "p.is_featured DESC, p.publish_at DESC, p.id DESC")
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM blog_posts p "
            "JOIN blog_categories c ON c.id = p.category_id "
            "{} "
            "{} "
            "ORDER BY {} LIMIT %s OFFSET %s"
        ).format(sql.SQL(POST_COLS), sql.SQL(COMMENT_COUNTS_JOIN), where, order),
        (*params, limit, offset),
    ).fetchall()


def tags_of_public_posts(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT p.tags FROM blog_posts p "
        "JOIN blog_categories c ON c.id = p.category_id "
        f"WHERE {PUBLIC_POSTS}"
    ).fetchall()


def post_with_key(conn: Conn, key: str) -> Row | None:
    """The post with this ID or slug, public or not."""
    is_num = is_id(key)
    return conn.execute(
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


def category(conn: Conn, category_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM blog_categories WHERE id = %s").format(sql.SQL(CATEGORY_COLS)),
        (category_id,),
    ).fetchone()


def approved_comments(conn: Conn, post_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, post_id, author_name, body, created_at "
        "FROM blog_comments WHERE post_id = %s AND status = 'approved' "
        "ORDER BY id ASC",
        (post_id,),
    ).fetchall()


def lock_post_to_comment(conn: Conn, post_id: int) -> Row | None:
    return conn.execute(
        f"SELECT p.id, p.title, p.slug, {PUBLIC_POSTS} AS is_public_now, p.comment_policy_override, c.comment_policy "
        "FROM blog_posts p "
        "JOIN blog_categories c ON c.id = p.category_id "
        "WHERE p.id = %s FOR UPDATE OF p",
        (post_id,),
    ).fetchone()


def count_standing_comments(conn: Conn, post_id: int) -> int:
    """Those on a post that were not rejected."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM blog_comments WHERE post_id = %s AND status <> 'rejected'",
        (post_id,),
    ))[0]


def insert_comment(conn: Conn, post_id: int, author_name: str, author_email: str, text: str, status: str) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO blog_comments (post_id, author_name, author_email, body, status) "
        "VALUES (%s, %s, %s, %s, %s) "
        "RETURNING id, post_id, author_name, body, status, created_at",
        (post_id, author_name, author_email, text, status),
    ))


def category_image(conn: Conn, category_id: int) -> Row | None:
    return conn.execute(
        "SELECT image_key, image_filename, is_public FROM blog_categories WHERE id = %s",
        (category_id,),
    ).fetchone()


def post_image(conn: Conn, post_id: int) -> Row | None:
    return conn.execute(
        f"SELECT p.image_key, p.image_filename, {PUBLIC_POSTS} AS is_public_now "
        "FROM blog_posts p JOIN blog_categories c ON c.id = p.category_id WHERE p.id = %s",
        (post_id,),
    ).fetchone()


def public_category_name(conn: Conn, slug: str) -> str | None:
    row = conn.execute(
        "SELECT name FROM blog_categories WHERE LOWER(slug) = %s AND is_public = TRUE",
        (slug,),
    ).fetchone()
    return row["name"] if row else None


def posts_in_feed(conn: Conn, category: str) -> list[Row]:
    """The latest public posts for the RSS feed, of one category or of all."""
    clauses = [
        sql.SQL(PUBLIC_POSTS),
        sql.SQL("c.rss_policy <> 'exclude'"),
        sql.SQL("(c.rss_policy = 'include' OR p.include_in_rss = TRUE)"),
    ]
    params: list = []
    if category:
        clauses.append(sql.SQL("LOWER(c.slug) = %s"))
        params.append(category)
    return conn.execute(
        sql.SQL(
            "SELECT p.slug, p.title, p.lead_in, p.body, p.tags, p.author_name, p.created_by, p.publish_at, c.name "
            "FROM blog_posts p JOIN blog_categories c ON c.id = p.category_id "
            "{} ORDER BY p.publish_at DESC, p.id DESC LIMIT 50"
        ).format(sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)),
        tuple(params),
    ).fetchall()
