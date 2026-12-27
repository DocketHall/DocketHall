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

"""City page and quick link endpoints: the public pages, and the staff screens for them.

Each checks the request and the permission, and records the change. The rules are in ``content``, ``links`` and
``statement``, and the SQL in ``queries``.
"""
from fastapi import APIRouter, Depends, Query, Response

from . import accessibility_results, content, links, statement
from .models import PageIn, PagePatch, QuickLinkIn, QuickLinkPatch
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from .answers import AccessibilityResultsOut, PublicPagesOut
from ....paging import Limit, Offset
from ....registry import require_public_card_enabled

router = APIRouter(prefix="/api/pages", tags=["pages"])


@router.get("/public", dependencies=[Depends(require_public_card_enabled("pages"))], response_model=PublicPagesOut, response_model_exclude_unset=True)
def get_public_pages(
    response: Response, q: str = Query("", max_length=200), limit: Limit = 200, offset: Offset = 0,
):
    return content.public_content(response, q.strip(), limit, offset)


@router.get("/public/accessibility-results", dependencies=[Depends(require_public_card_enabled("pages"))], response_model=AccessibilityResultsOut)
def get_accessibility_results():
    """How each WCAG criterion did in DocketHall's own tests."""
    with pool.connection() as conn:
        return accessibility_results.public_results(conn)


@router.get("")
def list_pages(_: dict = Depends(require_permission("pages.manage"))):
    return content.all_pages()


@router.post("", status_code=201)
def create_page(body: PageIn, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Creating city pages")
    page = content.add_page(body, user["username"])
    record_audit(user["username"], "pages.create", "city_pages", str(page["id"]), f"Created page '{page['title']}'")
    return page


@router.patch("/{page_id}")
def update_page(page_id: int, body: PagePatch, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Updating city pages")
    page = content.change_page(page_id, body, user["username"])
    record_audit(user["username"], "pages.update", "city_pages", str(page_id), f"Updated page #{page_id}")
    return page


@router.delete("/{page_id}")
def delete_page(page_id: int, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Deleting city pages")
    title = content.remove_page(page_id)
    record_audit(user["username"], "pages.delete", "city_pages", str(page_id), f"Deleted page #{page_id}: {title}")
    return {"deleted": True, "id": page_id}


@router.post("/seed-legal-templates")
def seed_legal_templates(user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Seeding legal template pages")
    created, skipped = statement.add_legal_pages(user["username"])
    if created:
        record_audit(user["username"], "pages.seed_legal_templates", "city_pages", "legal_templates", f"Created {', '.join(created)}")
    return {"created": created, "skipped": skipped}


@router.post("/accessibility-statement/use-current-template")
def use_current_accessibility_statement(user: dict = Depends(require_permission("pages.manage"))):
    """Replace the statement's text with the current template, at a person's explicit request."""
    require_not_demo_mode("Updating the accessibility statement")
    # audit-exempt: use_current_template calls record_audit()
    return {"updated": True, "id": statement.use_current_template(user["username"])}


@router.get("/quick-links")
def list_quick_links(_: dict = Depends(require_permission("pages.manage"))):
    return links.all_links()


@router.post("/quick-links", status_code=201)
def create_quick_link(body: QuickLinkIn, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Creating quick links")
    link = links.add_link(body)
    record_audit(user["username"], "pages.quick_link_create", "city_quick_links", str(link["id"]), f"Created quick link '{link['label']}'")
    return link


@router.patch("/quick-links/{link_id}")
def update_quick_link(link_id: int, body: QuickLinkPatch, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Updating quick links")
    link = links.change_link(link_id, body)
    record_audit(user["username"], "pages.quick_link_update", "city_quick_links", str(link_id), f"Updated quick link #{link_id}: {link['label']}")
    return link


@router.delete("/quick-links/{link_id}")
def delete_quick_link(link_id: int, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Deleting quick links")
    label = links.remove_link(link_id)
    record_audit(user["username"], "pages.quick_link_delete", "city_quick_links", str(link_id), f"Deleted quick link #{link_id}: {label}")
    return {"deleted": True, "id": link_id}
