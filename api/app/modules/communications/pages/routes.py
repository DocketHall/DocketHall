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

Each checks the request and the permission. The rules and the audit entries are in ``content``, ``links`` and
``statement``, and the SQL in ``queries``.
"""
from fastapi import APIRouter, Depends, Response

from . import accessibility_results, content, links, statement
from .models import PageIn, PagePatch, QuickLinkIn, QuickLinkPatch
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from .answers import AccessibilityResultsOut, PublicPagesOut
from ....answers.paging import Limit, Offset, Search
from ....registry import require_public_card_enabled
from ....answers import DeletedOut
from .answers import QuickLinkOut
from .staff_answers import StaffPageOut, SeededPagesOut, UpdatedPageOut

router = APIRouter(prefix="/api/pages", tags=["pages"])


@router.get("/public", dependencies=[Depends(require_public_card_enabled("pages"))], response_model=PublicPagesOut, response_model_exclude_unset=True)
def get_public_pages(
    response: Response, q: Search = "", limit: Limit = 200, offset: Offset = 0,
):
    return content.public_content(response, q.strip(), limit, offset)


@router.get("/public/accessibility-results", dependencies=[Depends(require_public_card_enabled("pages"))], response_model=AccessibilityResultsOut)
def get_accessibility_results():
    """How each WCAG criterion did in DocketHall's own tests."""
    with pool.connection() as conn:
        return accessibility_results.public_results(conn)


@router.get("", response_model=list[StaffPageOut], response_model_exclude_unset=True)
def list_pages(_: dict = Depends(require_permission("pages.manage"))):
    return content.all_pages()


@router.post("", status_code=201, response_model=StaffPageOut, response_model_exclude_unset=True)
def create_page(body: PageIn, user: dict = Depends(require_permission("pages.manage"))):
    # audit-exempt: add_page calls record_audit()
    return content.add_page(body, user)


@router.patch("/{page_id}", response_model=StaffPageOut, response_model_exclude_unset=True)
def update_page(page_id: int, body: PagePatch, user: dict = Depends(require_permission("pages.manage"))):
    # audit-exempt: change_page calls record_audit()
    return content.change_page(page_id, body, user)


@router.delete("/{page_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_page(page_id: int, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Deleting city pages")
    # audit-exempt: remove_page calls record_audit()
    content.remove_page(page_id, user["username"])
    return {"deleted": True, "id": page_id}


@router.post("/seed-legal-templates", response_model=SeededPagesOut, response_model_exclude_unset=True)
def seed_legal_templates(user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Seeding legal template pages")
    # audit-exempt: add_legal_pages calls record_audit()
    created, skipped = statement.add_legal_pages(user["username"])
    return {"created": created, "skipped": skipped}


@router.post(
    "/accessibility-statement/use-current-template", response_model=UpdatedPageOut, response_model_exclude_unset=True,
)
def use_current_accessibility_statement(user: dict = Depends(require_permission("pages.manage"))):
    """Replace the statement's text with the current template, at a person's explicit request."""
    require_not_demo_mode("Updating the accessibility statement")
    # audit-exempt: use_current_template calls record_audit()
    return {"updated": True, "id": statement.use_current_template(user["username"])}


@router.get("/quick-links", response_model=list[QuickLinkOut], response_model_exclude_unset=True)
def list_quick_links(_: dict = Depends(require_permission("pages.manage"))):
    return links.all_links()


@router.post("/quick-links", status_code=201, response_model=QuickLinkOut, response_model_exclude_unset=True)
def create_quick_link(body: QuickLinkIn, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Creating quick links")
    # audit-exempt: add_link calls record_audit()
    return links.add_link(body, user["username"])


@router.patch("/quick-links/{link_id}", response_model=QuickLinkOut, response_model_exclude_unset=True)
def update_quick_link(link_id: int, body: QuickLinkPatch, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Updating quick links")
    # audit-exempt: change_link calls record_audit()
    return links.change_link(link_id, body, user["username"])


@router.delete("/quick-links/{link_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_quick_link(link_id: int, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Deleting quick links")
    # audit-exempt: remove_link calls record_audit()
    links.remove_link(link_id, user["username"])
    return {"deleted": True, "id": link_id}
