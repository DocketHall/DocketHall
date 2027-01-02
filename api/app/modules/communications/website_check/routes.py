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
"""The endpoints of the website check."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from . import report
from .answers import CheckedLinkOut, ReviewedOut, WebsiteCheckOut
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....values.bounded_types import RequiredText

router = APIRouter(prefix="/api/website-check", tags=["website check"])


class LinkIn(BaseModel):
    url: RequiredText = Field(..., max_length=2048)


class ReviewIn(BaseModel):
    content: RequiredText = Field(..., max_length=100)


@router.get("", response_model=WebsiteCheckOut)
def website_check(_: dict = Depends(require_permission("pages.manage"))):
    """Broken links, and what nobody has changed or looked at for a year."""
    return report.report()


@router.post("/links", response_model=CheckedLinkOut)
def check_link_again(body: LinkIn, _: dict = Depends(require_permission("pages.manage"))):
    # audit-exempt: it only looks whether an address answers
    require_not_demo_mode("Checking links")
    return report.check_again(body.url)


@router.post("/reviews", response_model=ReviewedOut)
def mark_still_right(body: ReviewIn, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Reviewing content")
    # audit-exempt: still_right calls record_audit()
    return report.still_right(body.content, user["username"])
