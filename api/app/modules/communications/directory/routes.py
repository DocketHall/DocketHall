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

Each checks the request and the permission, and records the change. The rules are in ``entries``, and the SQL in
``queries``.
"""
from fastapi import APIRouter, Depends, Query, Response

from . import entries
from .models import (
    BoardMemberIn, BoardMemberPatch, ContactIn, ContactPatch, FaqIn, FaqPatch, LocationIn, LocationPatch,
    ResourceIn, ResourcePatch,
)
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from .answers import PublicDirectoryOut
from ....paging import Limit, Offset
from ....registry import require_public_card_enabled

router = APIRouter(prefix="/api/directory", tags=["directory"])


@router.get("/public", dependencies=[Depends(require_public_card_enabled("directory"))], response_model=PublicDirectoryOut, response_model_exclude_unset=True)
def get_public_directory(
    response: Response, q: str = Query("", max_length=200), resource_category: str = Query("", max_length=100),
    limit: Limit = 200, offset: Offset = 0,
):
    return entries.public_directory(response, q.strip(), resource_category.strip(), limit, offset)


@router.get("/contacts")
def list_contacts(_: dict = Depends(require_permission("directory.manage"))):
    return entries.contacts()


@router.post("/contacts", status_code=201)
def create_contact(body: ContactIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating directory contacts")
    contact = entries.add_contact(body)
    record_audit(user["username"], "directory.contact_create", "city_directory_entries", contact["id"], contact["name"])
    return contact


@router.patch("/contacts/{contact_id}")
def update_contact(contact_id: int, body: ContactPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating directory contacts")
    contact = entries.change_contact(contact_id, body)
    record_audit(user["username"], "directory.contact_update", "city_directory_entries", contact_id, f"Updated contact #{contact_id}")
    return contact


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting directory contacts")
    name = entries.remove_contact(contact_id)
    record_audit(user["username"], "directory.contact_delete", "city_directory_entries", contact_id, f"Deleted contact #{contact_id}: {name}")
    return {"deleted": True, "id": contact_id}


@router.get("/faqs")
def list_faqs(_: dict = Depends(require_permission("directory.manage"))):
    return entries.faqs()


@router.post("/faqs", status_code=201)
def create_faq(body: FaqIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating FAQs")
    faq = entries.add_faq(body)
    record_audit(user["username"], "directory.faq_create", "city_faqs", faq["id"], faq["question"][:80])
    return faq


@router.patch("/faqs/{faq_id}")
def update_faq(faq_id: int, body: FaqPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating FAQs")
    faq = entries.change_faq(faq_id, body)
    record_audit(user["username"], "directory.faq_update", "city_faqs", faq_id, f"Updated FAQ #{faq_id}")
    return faq


@router.delete("/faqs/{faq_id}")
def delete_faq(faq_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting FAQs")
    entries.remove_faq(faq_id)
    record_audit(user["username"], "directory.faq_delete", "city_faqs", faq_id, f"Deleted FAQ #{faq_id}")
    return {"deleted": True, "id": faq_id}


@router.get("/resources")
def list_resources(_: dict = Depends(require_permission("directory.manage"))):
    return entries.resources()


@router.post("/resources", status_code=201)
def create_resource(body: ResourceIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating community resources")
    resource = entries.add_resource(body)
    record_audit(user["username"], "directory.resource_create", "city_community_resources", resource["id"], resource["name"])
    return resource


@router.patch("/resources/{resource_id}")
def update_resource(resource_id: int, body: ResourcePatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating community resources")
    resource = entries.change_resource(resource_id, body)
    record_audit(user["username"], "directory.resource_update", "city_community_resources", resource_id, f"Updated resource #{resource_id}")
    return resource


@router.delete("/resources/{resource_id}")
def delete_resource(resource_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting community resources")
    name = entries.remove_resource(resource_id)
    record_audit(user["username"], "directory.resource_delete", "city_community_resources", resource_id, f"Deleted resource #{resource_id}: {name}")
    return {"deleted": True, "id": resource_id}


@router.get("/boards")
def list_boards(_: dict = Depends(require_permission("directory.manage"))):
    return entries.seats()


@router.post("/boards", status_code=201)
def create_board_member(body: BoardMemberIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating board members")
    seat = entries.add_seat(body)
    record_audit(user["username"], "directory.board_create", "city_board_members", seat["id"], f"{seat['board_name']}: {seat['seat_name'] or seat['member_name']}")
    return seat


@router.patch("/boards/{board_id}")
def update_board_member(board_id: int, body: BoardMemberPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating board members")
    seat = entries.change_seat(board_id, body)
    record_audit(user["username"], "directory.board_update", "city_board_members", board_id, f"Updated board seat #{board_id}")
    return seat


@router.delete("/boards/{board_id}")
def delete_board_member(board_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting board members")
    entries.remove_seat(board_id)
    record_audit(user["username"], "directory.board_delete", "city_board_members", board_id, f"Deleted board seat #{board_id}")
    return {"deleted": True, "id": board_id}


@router.get("/locations")
def list_locations(_: dict = Depends(require_permission("directory.manage"))):
    return entries.locations()


@router.post("/locations", status_code=201)
def create_location(body: LocationIn, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Creating city locations")
    location = entries.add_location(body)
    record_audit(user["username"], "directory.location_create", "city_locations", location["id"], f"Added location: {location['name']}")
    return location


@router.patch("/locations/{loc_id}")
def update_location(loc_id: int, body: LocationPatch, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Updating city locations")
    location = entries.change_location(loc_id, body)
    record_audit(user["username"], "directory.location_update", "city_locations", loc_id, f"Updated location #{loc_id}")
    return location


@router.delete("/locations/{loc_id}")
def delete_location(loc_id: int, user: dict = Depends(require_permission("directory.manage"))):
    require_not_demo_mode("Deleting city locations")
    name = entries.remove_location(loc_id)
    record_audit(user["username"], "directory.location_delete", "city_locations", loc_id, f"Deleted location #{loc_id}: {name}")
    return {"deleted": True, "id": loc_id}
