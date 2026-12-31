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

"""Moderating the comments residents leave on blog posts."""
from __future__ import annotations

from fastapi import HTTPException, Response

from ....saving.ask_first import ask_to_delete
from ....audit import record_audit
from . import queries
from .rules import COMMENT_STATUSES
from ....db import pool
from ....answers.paging import cut_page


def page_of(response: Response, *, status: str, post_id: int | None, limit: int, offset: int) -> dict:
    """One page of comments, and how many there are of each status. An unknown status lists them all."""
    with pool.connection() as conn:
        rows = queries.comments_page(
            conn, status=status if status in COMMENT_STATUSES else None, post_id=post_id, limit=limit + 1, offset=offset,
        )
        totals = queries.comments_by_status(conn, post_id)
    return {
        "counts": {s: totals.get(s, 0) for s in COMMENT_STATUSES},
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
            for r in cut_page(response, rows, limit, offset)
        ],
    }


def moderate(comment_id: int, status: str, username: str) -> dict:
    with pool.connection() as conn:
        row = queries.moderate_comment(conn, comment_id, status, username)
        if not row:
            raise HTTPException(status_code=404, detail="Comment not found")
        record_audit(username, "blog.comment_moderate", "blog_comments", comment_id, f"Set comment #{comment_id} -> {status}", conn=conn)
    return {
        "id": row["id"],
        "post_id": row["post_id"],
        "status": row["status"],
        "moderated_by": row["moderated_by"],
        "moderated_at": row["moderated_at"].isoformat() if row["moderated_at"] else None,
    }


def remove(comment_id: int, actor: str) -> str:
    """Returns the name its author gave."""
    with pool.connection() as conn:
        row = queries.delete_comment(conn, comment_id)
        if not row:
            raise HTTPException(status_code=404, detail="Comment not found")
        ask_to_delete(f"the comment by {row['author_name'] or 'this resident'}")
        record_audit(actor, "blog.comment_delete", "blog_comments", comment_id, f"Deleted comment #{comment_id} by {row['author_name']}", conn=conn)
    return row["author_name"]
