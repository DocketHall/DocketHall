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

"""City pages: what the public sees, and adding, changing and removing them."""
from fastapi import HTTPException, Response
from psycopg.errors import UniqueViolation

from ....subscriptions.announcements import STILL_PUBLIC, ask_to_make_public
from ....saving.ask_first import ask_to_delete
from .links import shown_link
from .models import PageIn, PagePatch
from .statement import fill_statement_tokens
from . import queries
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....values.civic_time import city_today
from ....db import pool
from ....values.field_errors import field_error
from ....answers.paging import cut_pages
from ....db.rows import Conn, Row
from ....values.slugs import slugify


def shown_page(r: Row, public_only: bool = False) -> dict:
    out = {
        "id": r["id"],
        "slug": r["slug"],
        "title": r["title"],
        "summary": r["summary"],
        "body": r["body"],
        "category": r["category"],
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }
    if not public_only:
        out["updated_by"] = r["updated_by"]
    return out


def public_content(response: Response, search: str, limit: int, offset: int) -> dict:
    """The public pages and quick links. Only the pages are searched."""
    with pool.connection() as conn:
        found = {
            "pages": queries.public_pages(conn, search, limit + 1, offset),
            "quick_links": queries.public_links(conn, limit + 1, offset),
        }
        cut = cut_pages(response, found, limit, offset)
        pages = [shown_page(r, public_only=True) for r in cut["pages"]]
        fill_statement_tokens(conn, pages)
    return {"pages": pages, "quick_links": [shown_link(r) for r in cut["quick_links"]]}


def all_pages() -> list[dict]:
    with pool.connection() as conn:
        return [shown_page(r) for r in queries.all_pages(conn)]


def _free_slug(conn: Conn, base: str) -> str:
    """The slug itself, or with today's date and then a number when it is taken."""
    if not queries.slug_is_taken(conn, base):
        return base
    dated = slug = f"{base}-{int(city_today(conn).strftime('%m%d'))}"
    n = 2
    while queries.slug_is_taken(conn, slug):
        slug = f"{dated}-{n}"
        n += 1
    return slug


def _empty_page() -> HTTPException:
    return field_error("Write the page's content before you publish it, or save it unpublished.", "body")


def add_page(body: PageIn, user: dict) -> dict:
    require_not_demo_mode("Creating city pages")
    title = body.title
    if body.is_public and not body.body.strip():
        raise _empty_page()
    base_slug = slugify(body.slug or title, "page", 60)
    values = {
        "title": title,
        "summary": body.summary.strip(),
        "body": body.body.strip(),
        "category": body.category.strip() or "City Services",
        "sort_order": body.sort_order,
        "is_public": body.is_public,
        "updated_by": user["username"],
    }
    with pool.connection() as conn:
        for _ in range(5):
            try:
                with conn.transaction():
                    row = queries.insert_page(conn, {"slug": _free_slug(conn, base_slug), **values}, queries.PAGE_COLS)
                    if body.is_public:  # asked last, about what can be saved
                        ask_to_make_public(f"the page “{title}”")
                record_audit(user["username"], "pages.create", "city_pages", str(row["id"]), f"Created page '{row['title']}'", conn=conn)
                return shown_page(row)
            except UniqueViolation:  # someone took it meanwhile
                continue
        raise HTTPException(status_code=409, detail="Page slug already exists")


def change_page(page_id: int, body: PagePatch, user: dict) -> dict:
    require_not_demo_mode("Updating city pages")
    changes = {field: value.strip() if isinstance(value, str) else value for field, value in body if value is not None}
    with pool.connection() as conn:
        stored = queries.lock_page(conn, page_id)
        row = queries.update_page(conn, page_id, changes, user["username"], queries.PAGE_COLS)
        if not row:
            raise HTTPException(status_code=404, detail="Page not found")
        if row["is_public"] and not row["body"] and {"is_public", "body"} & changes.keys():
            raise _empty_page()  # rolls the change back
        if row["is_public"] and stored and not stored["is_public"]:
            ask_to_make_public(f"the page “{row['title']}”")
        record_audit(user["username"], "pages.update", "city_pages", str(page_id), f"Updated page #{page_id}", conn=conn)
    return shown_page(row)


def remove_page(page_id: int, actor: str) -> str:
    """Returns the title."""
    with pool.connection() as conn:
        row = queries.delete_page(conn, page_id)
        if not row:
            raise HTTPException(status_code=404, detail="Page not found")
        ask_to_delete(f"the page “{row['title']}”", because=[STILL_PUBLIC if row["is_public"] else ""])
        record_audit(actor, "pages.delete", "city_pages", page_id, f"Deleted page #{page_id}: {row['title']}", conn=conn)
    return row["title"]
