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

"""Quick links: the short list of addresses beside the city's pages."""
from fastapi import HTTPException

from .models import QuickLinkIn, QuickLinkPatch
from .. import page_queries as queries
from ..db import pool
from ..rows import Row


def shown_link(r: Row) -> dict:
    return {
        "id": r["id"],
        "label": r["label"],
        "description": r["description"],
        "url": r["url"],
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }


def _checked_url(raw: str) -> str:
    raw_str = raw or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_str) or "\\" in raw_str or "%5c" in raw_str.lower():
        raise HTTPException(status_code=400, detail="Quick link URL contains invalid characters")
    val = raw_str.strip()
    if not val:
        raise HTTPException(status_code=400, detail="Label and URL are required")
    low = val.lower()
    is_http = low.startswith("http://") or low.startswith("https://")
    is_safe_rel = val.startswith("/") and not val.startswith("//")
    if not (is_http or is_safe_rel):
        raise HTTPException(
            status_code=400,
            detail="Quick link URL must start with http://, https://, or a relative / path",
        )
    return val


def all_links() -> list[dict]:
    with pool.connection() as conn:
        return [shown_link(r) for r in queries.all_links(conn)]


def add_link(body: QuickLinkIn) -> dict:
    label = body.label.strip()
    if not label:
        raise HTTPException(status_code=400, detail="Label and URL are required")
    values = {
        "label": label,
        "description": body.description.strip(),
        "url": _checked_url(body.url),
        "sort_order": body.sort_order,
        "is_public": body.is_public,
    }
    with pool.connection() as conn:
        return shown_link(queries.insert_link(conn, values))


def change_link(link_id: int, body: QuickLinkPatch) -> dict:
    label = body.label.strip() if body.label is not None else None
    if label == "":
        raise HTTPException(status_code=400, detail="Quick link label cannot be empty")
    sent = {
        "label": label,
        "description": body.description.strip() if body.description is not None else None,
        "url": _checked_url(body.url) if body.url is not None else None,
        "sort_order": body.sort_order,
        "is_public": body.is_public,
    }
    with pool.connection() as conn:
        row = queries.update_link(conn, link_id, {field: value for field, value in sent.items() if value is not None})
        if not row:
            raise HTTPException(status_code=404, detail="Quick link not found")
    return shown_link(row)


def remove_link(link_id: int) -> str:
    """Returns the label."""
    with pool.connection() as conn:
        row = queries.delete_link(conn, link_id)
        if not row:
            raise HTTPException(status_code=404, detail="Quick link not found")
    return row["label"]
