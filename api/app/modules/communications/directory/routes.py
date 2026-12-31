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

"""Directory endpoints: the public directory, and the staff screens for what is in it.

Each checks the request and the permission. The rules and the audit entries are in ``entries``, and the SQL in
``queries``.
"""
from fastapi import APIRouter, Depends, Query, Response

from . import entries
from .models import (
    BoardMemberIn, BoardMemberPatch, ContactIn, ContactPatch, FaqIn, FaqPatch, LocationIn, LocationPatch,
    ResourceIn, ResourcePatch,
)
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from .answers import PublicDirectoryOut
from ....answers.paging import Limit, Offset, Search
from ....registry import require_public_card_enabled
from ....answers import DeletedOut
from .answers import FaqOut, LocationOut, ResourceOut
from .staff_answers import DirectoryContactOut, StaffBoardMemberOut

router = APIRouter(prefix="/api/directory", tags=["directory"])


@router.get("/public", dependencies=[Depends(require_public_card_enabled("directory"))], response_model=PublicDirectoryOut, response_model_exclude_unset=True)
def get_public_directory(
    response: Response, q: Search = "",
    resource_category: str = Query("", max_length=100),
    limit: Limit = 200, offset: Offset = 0,
):
    return entries.public_directory(response, q.strip(), resource_category.strip(), limit, offset)


@router.get("/contacts", response_model=list[DirectoryContactOut], response_model_exclude_unset=True)
def list_contacts(_: dict = Depends(require_permission("directory.manage"))):
    return entries.contacts()


@router.post("/contacts", status_code=201, response_model=DirectoryContactOut, response_model_exclude_unset=True)
def create_contact(body: ContactIn, user: dict = Depends(require_permission("directory.manage"))):
    # audit-exempt: add_contact calls record_audit()
    return entries.add_contact(body, user)


@router.patch("/contacts/{contact_id}", response_model=DirectoryContactOut, response_model_exclude_unset=True)
def update_contact(contact_id: int, body: ContactPatch, user: dict = Depends(require_permission("directory.manage"))):
    # audit-exempt: change_contact calls record_audit()
    return entries.change_contact(contact_id, body, user)


@router.delete("/contacts/{contact_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_contact(contact_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting directory contacts")
    # audit-exempt: remove_contact calls record_audit()
    entries.remove_contact(contact_id, user["username"])
    return {"deleted": True, "id": contact_id}


@router.get("/faqs", response_model=list[FaqOut], response_model_exclude_unset=True)
def list_faqs(_: dict = Depends(require_permission("directory.manage"))):
    return entries.faqs()


@router.post("/faqs", status_code=201, response_model=FaqOut, response_model_exclude_unset=True)
def create_faq(body: FaqIn, user: dict = Depends(require_permission("directory.manage"))):
    # audit-exempt: add_faq calls record_audit()
    return entries.add_faq(body, user)


@router.patch("/faqs/{faq_id}", response_model=FaqOut, response_model_exclude_unset=True)
def update_faq(faq_id: int, body: FaqPatch, user: dict = Depends(require_permission("directory.manage"))):
    # audit-exempt: change_faq calls record_audit()
    return entries.change_faq(faq_id, body, user)


@router.delete("/faqs/{faq_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_faq(faq_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting FAQs")
    # audit-exempt: remove_faq calls record_audit()
    entries.remove_faq(faq_id, user["username"])
    return {"deleted": True, "id": faq_id}


@router.get("/resources", response_model=list[ResourceOut], response_model_exclude_unset=True)
def list_resources(_: dict = Depends(require_permission("directory.manage"))):
    return entries.resources()


@router.post("/resources", status_code=201, response_model=ResourceOut, response_model_exclude_unset=True)
def create_resource(body: ResourceIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating community resources")
    # audit-exempt: add_resource calls record_audit()
    return entries.add_resource(body, user["username"])


@router.patch("/resources/{resource_id}", response_model=ResourceOut, response_model_exclude_unset=True)
def update_resource(resource_id: int, body: ResourcePatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating community resources")
    # audit-exempt: change_resource calls record_audit()
    return entries.change_resource(resource_id, body, user["username"])


@router.delete("/resources/{resource_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_resource(resource_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting community resources")
    # audit-exempt: remove_resource calls record_audit()
    entries.remove_resource(resource_id, user["username"])
    return {"deleted": True, "id": resource_id}


@router.get("/boards", response_model=list[StaffBoardMemberOut], response_model_exclude_unset=True)
def list_boards(_: dict = Depends(require_permission("directory.manage"))):
    return entries.seats()


@router.post("/boards", status_code=201, response_model=StaffBoardMemberOut, response_model_exclude_unset=True)
def create_board_member(body: BoardMemberIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating board members")
    # audit-exempt: add_seat calls record_audit()
    return entries.add_seat(body, user["username"])


@router.patch("/boards/{board_id}", response_model=StaffBoardMemberOut, response_model_exclude_unset=True)
def update_board_member(board_id: int, body: BoardMemberPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating board members")
    # audit-exempt: change_seat calls record_audit()
    return entries.change_seat(board_id, body, user["username"])


@router.delete("/boards/{board_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_board_member(board_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting board members")
    # audit-exempt: remove_seat calls record_audit()
    entries.remove_seat(board_id, user["username"])
    return {"deleted": True, "id": board_id}


@router.get("/locations", response_model=list[LocationOut], response_model_exclude_unset=True)
def list_locations(_: dict = Depends(require_permission("directory.manage"))):
    return entries.locations()


@router.post("/locations", status_code=201, response_model=LocationOut, response_model_exclude_unset=True)
def create_location(body: LocationIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating city locations")
    # audit-exempt: add_location calls record_audit()
    return entries.add_location(body, user["username"])


@router.patch("/locations/{loc_id}", response_model=LocationOut, response_model_exclude_unset=True)
def update_location(loc_id: int, body: LocationPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating city locations")
    # audit-exempt: change_location calls record_audit()
    return entries.change_location(loc_id, body, user["username"])


@router.delete("/locations/{loc_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_location(loc_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting city locations")
    # audit-exempt: remove_location calls record_audit()
    entries.remove_location(loc_id, user["username"])
    return {"deleted": True, "id": loc_id}
