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

"""Blog categories: each has its own header, comment policy and place in the RSS feed."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException
from psycopg.errors import UniqueViolation

from ....subscriptions.announcements import ask_to_show, note_public
from ....saving.ask_first import ask_to_delete, goes_too
from ....audit import record_audit
from . import queries
from .helpers import CategoryIn, CategoryPatch, row_to_category
from ....registry.file_use import remove_unused_files
from ....db import pool
from ....db.rows import Conn, Row
from .publishing import TOPIC
from ....text.words import counted


def _typed(body: CategoryIn | CategoryPatch) -> dict:
    """What was sent, without spaces around it. The fields have the names of the columns."""
    return {field: value.strip() if isinstance(value, str) else value for field, value in body if value is not None}


@contextmanager
def _one_of_each_name() -> Iterator[None]:
    try:
        yield
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="A category with that name already exists.") from None


def all_categories() -> list[dict]:
    with pool.connection() as conn:
        rows = queries.all_categories(conn)
    return [row_to_category(r, post_count=int(r["post_count"] or 0), published_count=int(r["published_count"] or 0)) for r in rows]


def add_category(body: CategoryIn, actor: str) -> dict:
    values = _typed(body)
    with pool.connection() as conn:
        values["slug"] = queries.unique_slug(conn, "blog_categories", body.slug or values["name"], "category")
        with _one_of_each_name():
            category = row_to_category(queries.insert_category(conn, values))
        record_audit(actor, "blog.category_create", "blog_categories", category["id"], f"Created blog category '{category['name']}'", conn=conn)
        return category


def change_category(category_id: int, body: CategoryPatch, actor: str) -> dict:
    changes = _typed(body)
    with pool.connection() as conn, conn.transaction():
        before = queries.lock_category(conn, category_id)
        with _one_of_each_name():
            row = queries.update_category(conn, category_id, changes)
        if not before or not row:
            raise HTTPException(status_code=404, detail="Blog category not found")
        if row["is_public"] and not before["is_public"]:
            _show_posts(conn, row)
        record_audit(actor, "blog.category_update", "blog_categories", category_id, f"Updated blog category #{category_id}", conn=conn)
    return row_to_category(row)


def _show_posts(conn: Conn, category: Row) -> None:
    """Ask before the posts of a hidden category become public. Nobody is emailed about them, now or later."""
    published = queries.posts_by_status(conn, category["id"], "published")
    scheduled = len(queries.posts_by_status(conn, category["id"], "scheduled"))
    ask_to_show(f"the category “{category['name']}”", len(published), "post", because=[
        "Subscribers are not emailed about what becomes public." if published else "",
        f"{counted(scheduled, 'scheduled post')} will come out as planned, with any email that was chosen." if scheduled else "",
    ])
    note_public(conn, TOPIC, published)


def remove_category(category_id: int, actor: str) -> str:
    """Remove a category with its posts, their comments and all their pictures. Returns its name."""
    with pool.connection() as conn, conn.transaction():
        category = queries.lock_category(conn, category_id)
        if not category:
            raise HTTPException(status_code=404, detail="Blog category not found")
        posts, comments = queries.contents(conn, category_id)
        ask_to_delete(f"the category “{category['name']}”", because=[goes_too((posts, "post"), (comments, "comment"))])
        pictures = [category["image_key"], *queries.post_image_keys(conn, category_id)]
        queries.delete_category(conn, category_id)
        record_audit(actor, "blog.category_delete", "blog_categories", category_id, f"Deleted blog category #{category_id}: {category['name']}", conn=conn)
    remove_unused_files([key for key in pictures if key])
    return category["name"]
