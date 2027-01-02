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

"""What the directory holds: listing it for the public and staff, and adding, changing and removing entries.

An entry's request has the same field names as its table has columns.
"""

from datetime import date
from fastapi import Response
from pydantic import BaseModel

from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....refusals import NotFound, Refusal
from ....values.web_addresses import web_address
from ....values.civic_time import city_today
from ....values.dates import parse_optional_date, require_order
from ....subscriptions.announcements import ask_to_make_public
from ....saving.ask_first import ask_to_delete
from . import shown
from .models import (
    BoardMemberIn, BoardMemberPatch, ContactIn, ContactPatch, FaqIn, FaqPatch, LocationIn, LocationPatch,
    ResourceIn, ResourcePatch,
)
from . import queries
from .terms import term_state
from ....db import pool
from ....values.field_errors import field_error
from ....answers.paging import cut_pages
from ....registry import is_feature_enabled
from ....db.rows import Row


def _typed(body: BaseModel) -> dict:
    """What was sent, without spaces around it."""
    return {field: value.strip() if isinstance(value, str) else value for field, value in body if value is not None}


def _found(row: Row | None, missing: str) -> Row:
    if not row:
        raise NotFound(missing)
    return row


def public_directory(response: Response, search: str, resource_category: str, limit: int, offset: int) -> dict:
    page = (limit + 1, offset)
    with pool.connection() as conn:
        found = {
            "contacts": queries.public_contacts(conn, search, *page),
            "faqs": queries.public_faqs(conn, search, *page),
            "resources": queries.public_resources(conn, search, resource_category, *page),
            "boards": queries.public_seats(conn, search, *page),
            "locations": queries.public_locations(conn, search, *page),
        }
    cut = cut_pages(response, found, limit, offset)
    return {
        "contacts": [shown.contact(r) for r in cut["contacts"]],
        "faqs": [shown.faq(r) for r in cut["faqs"]],
        "resources": [shown.resource(r) for r in cut["resources"]] if is_feature_enabled("communications", "resources") else [],
        "boards": [shown.seat(r) for r in cut["boards"]],
        "locations": [shown.location(r) for r in cut["locations"]],
    }


# ------------------------------------------------------------------ contacts


def contacts() -> list[dict]:
    with pool.connection() as conn:
        return [shown.contact(r) for r in queries.all_contacts(conn)]


def add_contact(body: ContactIn, user: dict) -> dict:
    require_not_demo_mode("Creating directory contacts")
    values = _typed(body)
    with pool.connection() as conn:
        contact = shown.contact(queries.insert_contact(conn, values))
        record_audit(user["username"], "directory.contact_create", "city_directory_entries", contact["id"], contact["name"], conn=conn)
    return contact


def change_contact(contact_id: int, body: ContactPatch, user: dict) -> dict:
    require_not_demo_mode("Updating directory contacts")
    changes = _typed(body)
    with pool.connection() as conn:
        contact = shown.contact(_found(queries.update_contact(conn, contact_id, changes), "Directory contact not found"))
        record_audit(user["username"], "directory.contact_update", "city_directory_entries", contact_id, f"Updated contact #{contact_id}", conn=conn)
    return contact


def remove_contact(contact_id: int, actor: str) -> str:
    """Returns the name."""
    with pool.connection() as conn:
        name = _found(queries.delete_contact(conn, contact_id), "Directory contact not found")["name"]
        ask_to_delete(f"the contact “{name}”")
        record_audit(actor, "directory.contact_delete", "city_directory_entries", contact_id, f"Deleted contact #{contact_id}: {name}", conn=conn)
    return name


# ------------------------------------------------------------------ FAQs


def _require_answer(is_public: bool, answer: str) -> None:
    """Refuse to show residents a question with nothing under it."""
    if is_public and not answer.strip():
        raise Refusal("Write an answer, or uncheck Visible on Public Portal")


def faqs() -> list[dict]:
    with pool.connection() as conn:
        return [shown.faq(r) for r in queries.all_faqs(conn)]


def add_faq(body: FaqIn, user: dict) -> dict:
    require_not_demo_mode("Creating FAQs")
    values = _typed(body)
    values["category"] = values["category"] or "General"
    _require_answer(values["is_public"], values["answer"])
    with pool.connection() as conn:
        added = queries.insert_faq(conn, values)
        if added["is_public"]:  # asked last, about what can be saved
            ask_to_make_public(f"the question “{added['question']}”")
        faq = shown.faq(added)
        record_audit(user["username"], "directory.faq_create", "city_faqs", faq["id"], faq["question"][:80], conn=conn)
    return faq


def change_faq(faq_id: int, body: FaqPatch, user: dict) -> dict:
    require_not_demo_mode("Updating FAQs")
    changes = _typed(body)
    with pool.connection() as conn:
        stored = queries.lock_faq(conn, faq_id)
        row = _found(queries.update_faq(conn, faq_id, changes), "FAQ not found")
        # Checked as it would be saved; refusing here undoes the change.
        _require_answer(row["is_public"], row["answer"])
        if row["is_public"] and stored and not stored["is_public"]:
            ask_to_make_public(f"the question “{row['question']}”")
        faq = shown.faq(row)
        record_audit(user["username"], "directory.faq_update", "city_faqs", faq_id, f"Updated FAQ #{faq_id}", conn=conn)
    return faq


def remove_faq(faq_id: int, actor: str) -> None:
    with pool.connection() as conn:
        faq = _found(queries.delete_faq(conn, faq_id), "FAQ not found")
        ask_to_delete(f"the question “{faq['question']}”")
        record_audit(actor, "directory.faq_delete", "city_faqs", faq_id, f"Deleted FAQ #{faq_id}: {faq['question']}", conn=conn)


# ------------------------------------------------------------------ community resources


def resources() -> list[dict]:
    with pool.connection() as conn:
        return [shown.resource(r) for r in queries.all_resources(conn)]


def add_resource(body: ResourceIn, actor: str) -> dict:
    values = _typed(body)
    values["category"] = values["category"] or "Local Business"
    values["website_url"] = web_address(body.website_url, "website_url")
    with pool.connection() as conn:
        result = shown.resource(queries.insert_resource(conn, values))
        record_audit(actor, "directory.resource_create", "city_community_resources", result["id"], result["name"], conn=conn)
        return result


def change_resource(resource_id: int, body: ResourcePatch, actor: str) -> dict:
    website = {} if body.website_url is None else {"website_url": web_address(body.website_url, "website_url")}
    changes = {**_typed(body), **website}
    with pool.connection() as conn:
        result = shown.resource(_found(queries.update_resource(conn, resource_id, changes), "Community resource not found"))
        record_audit(actor, "directory.resource_update", "city_community_resources", resource_id, f"Updated resource #{resource_id}", conn=conn)
        return result


def remove_resource(resource_id: int, actor: str) -> str:
    """Returns the name."""
    with pool.connection() as conn:
        name = _found(queries.delete_resource(conn, resource_id), "Community resource not found")["name"]
        ask_to_delete(f"the resource “{name}”")
        record_audit(actor, "directory.resource_delete", "city_community_resources", resource_id, f"Deleted resource #{resource_id}: {name}", conn=conn)
    return name


# ------------------------------------------------------------------ board and commission seats


def _check_term(start: date | None, end: date | None) -> None:
    require_order(start, end, "The term ends before it starts.", "term_end")


def _term(body: BoardMemberIn | BoardMemberPatch) -> dict[str, date | None]:
    """The dates that were sent. An empty one takes the date away."""
    return {
        name: parse_optional_date(getattr(body, name), field=name)
        for name in ("term_start", "term_end") if getattr(body, name) is not None
    }


def _for_staff(r: Row, today: date) -> dict:
    return {**shown.seat(r), "term_state": term_state(r, today)}


def seats() -> list[dict]:
    with pool.connection() as conn:
        today = city_today(conn)
        return [_for_staff(r, today) for r in queries.all_seats(conn)]


def _check_holder(seat: dict | Row) -> None:
    """A seat says who holds it, or which seat is vacant."""
    if seat["is_vacant"] and not seat["seat_name"] and not seat["member_name"]:
        raise field_error("Enter which seat is vacant", "seat_name")
    if not seat["is_vacant"] and not seat["member_name"]:
        raise field_error("Enter the member's name, or mark the seat as vacant", "member_name")


def add_seat(body: BoardMemberIn, actor: str) -> dict:
    values = {**_typed(body), **_term(body)}
    _check_holder(values)
    _check_term(values["term_start"], values["term_end"])
    with pool.connection() as conn:
        result = _for_staff(queries.insert_seat(conn, values), city_today(conn))
        record_audit(actor, "directory.board_create", "city_board_members", result["id"], f"{result['board_name']}: {result['seat_name'] or result['member_name']}", conn=conn)
        return result


def change_seat(seat_id: int, body: BoardMemberPatch, actor: str) -> dict:
    changes = {**_typed(body), **_term(body)}
    with pool.connection() as conn:
        row = _found(queries.update_seat(conn, seat_id, changes), "Board member not found")
        # Raising rolls the change back.
        if {"seat_name", "member_name", "is_vacant"} & changes.keys():
            _check_holder(row)
        if {"term_start", "term_end"} & changes.keys():
            _check_term(row["term_start"], row["term_end"])
        result = _for_staff(row, city_today(conn))
        record_audit(actor, "directory.board_update", "city_board_members", seat_id, f"Updated board seat #{seat_id}", conn=conn)
        return result


def remove_seat(seat_id: int, actor: str) -> None:
    with pool.connection() as conn:
        seat = _found(queries.delete_seat(conn, seat_id), "Board member not found")
        ask_to_delete(f"{seat['member_name'] or seat['seat_name'] or 'a seat'} from {seat['board_name']}")
        record_audit(actor, "directory.board_delete", "city_board_members", seat_id, f"Deleted board seat #{seat_id}", conn=conn)


# ------------------------------------------------------------------ parks, buildings and other places


def locations() -> list[dict]:
    with pool.connection() as conn:
        return [shown.location(r) for r in queries.all_locations(conn)]


def add_location(body: LocationIn, actor: str) -> dict:
    values = _typed(body)
    values["category"] = values["category"] or "Park & Trail"
    values["website_url"] = web_address(body.website_url, "website_url")
    with pool.connection() as conn:
        result = shown.location(queries.insert_location(conn, values))
        record_audit(actor, "directory.location_create", "city_locations", result["id"], f"Added location: {result['name']}", conn=conn)
        return result


def change_location(location_id: int, body: LocationPatch, actor: str) -> dict:
    """Coordinates sent as null are cleared; other nulls leave a field as it is."""
    website = {} if body.website_url is None else {"website_url": web_address(body.website_url, "website_url")}
    coordinates = {field: getattr(body, field) for field in ("latitude", "longitude") if field in body.model_fields_set}
    changes = {**_typed(body), **website, **coordinates}
    with pool.connection() as conn:
        result = shown.location(_found(queries.update_location(conn, location_id, changes), "Location not found"))
        record_audit(actor, "directory.location_update", "city_locations", location_id, f"Updated location #{location_id}", conn=conn)
        return result


def remove_location(location_id: int, actor: str) -> str:
    """Returns the name."""
    with pool.connection() as conn:
        name = _found(queries.delete_location(conn, location_id), "Location not found")["name"]
        ask_to_delete(f"the location “{name}”")
        record_audit(actor, "directory.location_delete", "city_locations", location_id, f"Deleted location #{location_id}: {name}", conn=conn)
    return name
