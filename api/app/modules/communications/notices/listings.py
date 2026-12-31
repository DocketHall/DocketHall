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

"""Reading notices: what the public can see, and what staff see."""
from typing import get_args
from datetime import date

from fastapi import HTTPException, Response

from . import queries
from ....values.civic_time import city_today
from ....db import pool
from ....answers.paging import cut_page
from ....db.rows import Conn, Row
from .values import NoticeCategory

NOTICE_CATEGORIES = get_args(NoticeCategory)


def shown_notice(r: Row, public_only: bool = False, today: date | None = None) -> dict:
    out = {
        "id": r["id"],
        "title": r["title"],
        "category": r["category"],
        "summary": r["summary"],
        "body": r["body"],
        "department": r["department"],
        "contact_info": r["contact_info"],
        "attachment_url": r["attachment_url"],
        "publish_at": r["publish_at"].isoformat() if r["publish_at"] else None,
        "expires_at": r["expires_at"].isoformat() if r["expires_at"] else None,
        "deadline_at": r["deadline_at"].isoformat() if r["deadline_at"] else None,
        "is_pinned": bool(r["is_pinned"]),
        "is_published": bool(r["is_published"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "attachment_alt": r["attachment_alt"],
        "attachment_filename": r["attachment_filename"],
        "attachment_size_bytes": r["attachment_size_bytes"],
    }
    if today:  # so the public page can leave out the form that would be refused
        out["deadline_passed"] = r["deadline_at"] is not None and r["deadline_at"] < today
    if not public_only:
        out["created_by"] = r["created_by"]
        out["notify_subscribers"] = bool(r["notify_subscribers"])
    return out


def page_of(response: Response, category: str | None, search: str, limit: int, offset: int, *, public_only: bool) -> list[dict]:
    """One page of notices. An unknown category is ignored."""
    with pool.connection() as conn:
        rows = queries.notices_page(
            conn, public_only=public_only, category=category if category in NOTICE_CATEGORIES else None,
            search=search, limit=limit + 1, offset=offset,
        )
        today = city_today(conn)
    shown = [shown_notice(r, public_only, today if public_only else None) for r in cut_page(response, rows, limit, offset)]
    if not public_only:
        # A published notice stops showing after its hide date, so staff are told.
        for notice in shown:
            notice["past_hide_date"] = bool(notice["expires_at"]) and notice["expires_at"] < today.isoformat()
    return shown


def one_notice(notice_id: int) -> dict:
    with pool.connection() as conn:
        row = queries.notice(conn, notice_id)
    if not row:
        raise HTTPException(status_code=404, detail="Notice not found")
    return shown_notice(row)


def is_notice_public(conn: Conn, notice_id: int) -> bool:
    """Whether residents can see this notice now."""
    return queries.public_attachment(conn, notice_id) is not None
