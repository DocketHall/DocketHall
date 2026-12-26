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
from urllib.parse import urlparse

from fastapi import HTTPException, Response
from pydantic import BaseModel

from . import shown
from .models import (
    BoardMemberIn, BoardMemberPatch, ContactIn, ContactPatch, FaqIn, FaqPatch, LocationIn, LocationPatch,
    ResourceIn, ResourcePatch,
)
from . import queries
from ....db import pool
from ....field_errors import field_error
from ....paging import cut_pages
from ....registry import is_feature_enabled
from ....rows import Row


def clean_optional_url(raw: str) -> str:
    raw_str = raw or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_str) or "\\" in raw_str or "%5c" in raw_str.lower():
        raise HTTPException(status_code=400, detail="Website URL contains invalid characters")
    val = raw_str.strip()
    if not val:
        return ""
    if len(val) > 2048 or any(c.isspace() for c in val):
        raise HTTPException(status_code=400, detail="Website URL is invalid or exceeds 2048 characters")
    parsed = urlparse(val)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Website URL must be a valid http:// or https:// URL")
    return val


def _typed(body: BaseModel, required: str, missing: str) -> dict:
    """What was sent, without spaces around it. The required name may be left out of a change but not emptied."""
    values = {field: value.strip() if isinstance(value, str) else value for field, value in body if value is not None}
    if values.get(required) == "":
        raise HTTPException(status_code=400, detail=missing)
    return values


def _found(row: Row | None, missing: str) -> Row:
    if not row:
        raise HTTPException(status_code=404, detail=missing)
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


def add_contact(body: ContactIn) -> dict:
    values = _typed(body, "name", "Name is required")
    with pool.connection() as conn:
        return shown.contact(queries.insert_contact(conn, values))


def change_contact(contact_id: int, body: ContactPatch) -> dict:
    changes = _typed(body, "name", "Name is required")
    with pool.connection() as conn:
        return shown.contact(_found(queries.update_contact(conn, contact_id, changes), "Directory contact not found"))


def remove_contact(contact_id: int) -> str:
    """Returns the name."""
    with pool.connection() as conn:
        return _found(queries.delete_contact(conn, contact_id), "Directory contact not found")["name"]


# ------------------------------------------------------------------ FAQs


def _require_answer(is_public: bool, answer: str) -> None:
    """Refuse to show residents a question with nothing under it."""
    if is_public and not answer.strip():
        raise HTTPException(status_code=400, detail="Write an answer, or uncheck Visible on Public Portal")


def faqs() -> list[dict]:
    with pool.connection() as conn:
        return [shown.faq(r) for r in queries.all_faqs(conn)]


def add_faq(body: FaqIn) -> dict:
    values = _typed(body, "question", "Question is required")
    values["category"] = values["category"] or "General"
    _require_answer(values["is_public"], values["answer"])
    with pool.connection() as conn:
        return shown.faq(queries.insert_faq(conn, values))


def change_faq(faq_id: int, body: FaqPatch) -> dict:
    changes = _typed(body, "question", "Question is required")
    with pool.connection() as conn:
        row = _found(queries.update_faq(conn, faq_id, changes), "FAQ not found")
        # Checked as it would be saved; refusing here undoes the change.
        _require_answer(row["is_public"], row["answer"])
        return shown.faq(row)


def remove_faq(faq_id: int) -> None:
    with pool.connection() as conn:
        _found(queries.delete_faq(conn, faq_id), "FAQ not found")


# ------------------------------------------------------------------ community resources


def resources() -> list[dict]:
    with pool.connection() as conn:
        return [shown.resource(r) for r in queries.all_resources(conn)]


def add_resource(body: ResourceIn) -> dict:
    values = _typed(body, "name", "Resource name is required")
    values["category"] = values["category"] or "Local Business"
    values["website_url"] = clean_optional_url(body.website_url)
    with pool.connection() as conn:
        return shown.resource(queries.insert_resource(conn, values))


def change_resource(resource_id: int, body: ResourcePatch) -> dict:
    website = {} if body.website_url is None else {"website_url": clean_optional_url(body.website_url)}
    changes = {**_typed(body, "name", "Resource name is required"), **website}
    with pool.connection() as conn:
        return shown.resource(_found(queries.update_resource(conn, resource_id, changes), "Community resource not found"))


def remove_resource(resource_id: int) -> str:
    """Returns the name."""
    with pool.connection() as conn:
        return _found(queries.delete_resource(conn, resource_id), "Community resource not found")["name"]


# ------------------------------------------------------------------ board and commission seats


def _check_term(start: str, end: str) -> None:
    if start and end and end < start:  # the form sends both as YYYY-MM-DD, which sorts by date
        raise field_error("The term ends before it starts.", "term_end")


def seats() -> list[dict]:
    with pool.connection() as conn:
        return [shown.seat(r) for r in queries.all_seats(conn)]


def _check_holder(seat: dict | Row) -> None:
    """A seat says who holds it, or which seat is vacant."""
    if seat["is_vacant"] and not seat["seat_name"] and not seat["member_name"]:
        raise field_error("Enter which seat is vacant", "seat_name")
    if not seat["is_vacant"] and not seat["member_name"]:
        raise field_error("Enter the member's name, or mark the seat as vacant", "member_name")


def add_seat(body: BoardMemberIn) -> dict:
    values = _typed(body, "board_name", "Board / Commission name is required")
    _check_holder(values)
    _check_term(values["term_start"], values["term_end"])
    with pool.connection() as conn:
        return shown.seat(queries.insert_seat(conn, values))


def change_seat(seat_id: int, body: BoardMemberPatch) -> dict:
    changes = _typed(body, "board_name", "Board / Commission name is required")
    with pool.connection() as conn:
        row = _found(queries.update_seat(conn, seat_id, changes), "Board member not found")
        # Raising rolls the change back.
        if {"seat_name", "member_name", "is_vacant"} & changes.keys():
            _check_holder(row)
        if {"term_start", "term_end"} & changes.keys():
            _check_term(row["term_start"], row["term_end"])
        return shown.seat(row)


def remove_seat(seat_id: int) -> None:
    with pool.connection() as conn:
        _found(queries.delete_seat(conn, seat_id), "Board member not found")


# ------------------------------------------------------------------ parks, buildings and other places


def locations() -> list[dict]:
    with pool.connection() as conn:
        return [shown.location(r) for r in queries.all_locations(conn)]


def add_location(body: LocationIn) -> dict:
    values = _typed(body, "name", "Location name is required")
    values["category"] = values["category"] or "Park & Trail"
    values["website_url"] = clean_optional_url(body.website_url)
    with pool.connection() as conn:
        return shown.location(queries.insert_location(conn, values))


def change_location(location_id: int, body: LocationPatch) -> dict:
    """Coordinates sent as null are cleared; other nulls leave a field as it is."""
    website = {} if body.website_url is None else {"website_url": clean_optional_url(body.website_url)}
    coordinates = {field: getattr(body, field) for field in ("latitude", "longitude") if field in body.model_fields_set}
    changes = {**_typed(body, "name", "Location name is required"), **website, **coordinates}
    with pool.connection() as conn:
        return shown.location(_found(queries.update_location(conn, location_id, changes), "Location not found"))


def remove_location(location_id: int) -> str:
    """Returns the name."""
    with pool.connection() as conn:
        return _found(queries.delete_location(conn, location_id), "Location not found")["name"]
