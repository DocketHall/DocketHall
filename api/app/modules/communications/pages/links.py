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

from ....values.web_addresses import web_address
from ....saving.ask_first import ask_to_delete
from .models import QuickLinkIn, QuickLinkPatch
from . import queries
from ....audit import record_audit
from ....db import pool
from ....db.rows import Row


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


def all_links() -> list[dict]:
    with pool.connection() as conn:
        return [shown_link(r) for r in queries.all_links(conn)]


def add_link(body: QuickLinkIn, actor: str) -> dict:
    label = body.label
    values = {
        "label": label,
        "description": body.description.strip(),
        "url": web_address(body.url, "url", or_page=True),
        "sort_order": body.sort_order,
        "is_public": body.is_public,
    }
    with pool.connection() as conn:
        result = shown_link(queries.insert_link(conn, values))
        record_audit(actor, "pages.quick_link_create", "city_quick_links", result["id"], f"Created quick link '{result['label']}'", conn=conn)
        return result


def change_link(link_id: int, body: QuickLinkPatch, actor: str) -> dict:
    label = body.label
    sent = {
        "label": label,
        "description": body.description.strip() if body.description is not None else None,
        "url": web_address(body.url, "url", or_page=True) if body.url is not None else None,
        "sort_order": body.sort_order,
        "is_public": body.is_public,
    }
    with pool.connection() as conn:
        row = queries.update_link(conn, link_id, {field: value for field, value in sent.items() if value is not None})
        if not row:
            raise HTTPException(status_code=404, detail="Quick link not found")
        record_audit(actor, "pages.quick_link_update", "city_quick_links", link_id, f"Updated quick link #{link_id}: {row['label']}", conn=conn)
    return shown_link(row)


def remove_link(link_id: int, actor: str) -> str:
    """Returns the label."""
    with pool.connection() as conn:
        row = queries.delete_link(conn, link_id)
        if not row:
            raise HTTPException(status_code=404, detail="Quick link not found")
        ask_to_delete(f"the quick link “{row['label']}”")
        record_audit(actor, "pages.quick_link_delete", "city_quick_links", link_id, f"Deleted quick link #{link_id}: {row['label']}", conn=conn)
    return row["label"]
