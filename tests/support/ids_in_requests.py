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

"""Which record each id in a request's body or query names, and a request that gets as far as looking for it."""

import copy
import re

from tests.support.one_of_each import requests_that_say_enough

NAMES_AN_ID = re.compile(r"(^|_)ids?$")

# The first line whose address begins the route's address and that has the field says which record it names, as in one_of_each.py.
NAMED = [
    ("/api/agendas", {"agenda_id": "agendas", "agenda_ids": "waiting_meeting", "agenda_item_id": "agenda_items", "item_ids": "agenda_items", "live_item_id": "agenda_items",
                      "source_agenda_id": "agendas", "source_item_id": "agenda_items", "target_agenda_id": "other_agenda",
                      "target_item_id": "agenda_items", "template_id": "agenda_templates", "chapter_id": "code_chapters"}),
    ("/api/blog", {"category_id": "blog_categories", "post_id": "blog_posts"}),
    ("/api/calendar/public/ics", {"item_id": "agendas"}),
    ("/api/calendar/reservations", {"facility_id": "reservable_facilities"}),
    ("/api/calendar/spots/orders", {"spot_ids": "other_spot"}),
    ("/api/calendar/spots/public/orders", {"spot_ids": "third_spot"}),
    ("/api/calendar/spots", {"map_ids": "spot_maps", "period_id": "spot_periods", "renewals_from_id": "spot_periods", "spot_id": "spots", "permit_type_id": "permit_types"}),
    ("/api/codification", {"chapter_id": "code_chapters", "parent_id": "other_section", "section_ids": "code_sections", "target_chapter_id": "code_chapters"}),
    ("/api/complaints", {"asset_record_id": "municipal_assets", "code_section_id": "code_sections", "source_complaint_id": "complaints"}),
    ("/api/gallery", {"album_id": "photo_albums", "cover_photo_id": "photo_items"}),
    ("/api/payments/checkout", {"item_id": "permits"}),
    ("/api/pdf", {"source_id": "meeting_papers"}),
    ("/api/permits/surveys/lookup", {"parcel_id": "permit_parcels.parcel_id"}),
    ("/api/permits/parcels/profile", {"parcel_id": "permit_parcels.parcel_id"}),
    ("/api/permits", {"contractor_id": "contractor_licenses", "inspection_id": "permit_inspections", "permit_type_id": "permit_types",
                      "permit_use_id": "permit_uses", "prerequisite_permit_id": "other_permit", "related_permit_id": "other_permit",
                      "step_id": "permit_workflow_steps", "user_id": "staff", "user_ids": "staff"}),
    ("/api/spending", {"approval_id": "spending_approvals"}),
    ("/api/utilities", {"account_id": "utility_accounts"}),
]

# Fields that name no record of the city, and why.
NOT_RECORDS = {
    "asset_id": "the tag on the asset, as written on the work order",
    "before_id": "where the next page of the audit log starts",
    "client_id": "the city's own account at another service",
    "meter_id": "the number on the meter, as written on the account",
    "module_id": "the name of a part of the software, such as permits",
    "parcel_id": "the county's number, as written on the record",  # but not where NAMED has it: there it finds a parcel
    "project_id": "the city's own account at another service",
    "session_id": "a payment session at the card service",
    "tenant_id": "the city's own account at another service",
}


def ids_in(op) -> dict[str, str]:
    """What each id in the body or query names. One that is not known raises, so that a new one cannot be missed."""
    fields = {p["name"] for p in op.parameters if p["in"] == "query"} | {[n for n in path if n != "[]"][-1] for path, _ in op.fields() if path}
    found = {}
    for name in sorted(filter(NAMES_AN_ID.search, fields)):
        kinds = [kinds[name] for start, kinds in NAMED if op.template.startswith(start) and name in kinds]
        if kinds:
            found[name] = kinds[0]
        elif name not in NOT_RECORDS:
            raise LookupError(f"{op.name}: add what {name} in its body or query names to NAMED in {__name__}, or why it names no record to NOT_RECORDS")
    return found


def with_ids(op, made, ids) -> dict:
    """What to send with the request: enough for the route to look for the records, and these ids."""
    said = copy.deepcopy(requests_that_say_enough(made).get(op.name) or op.body())
    said.setdefault("params", op.query())
    query = {p["name"] for p in op.parameters if p["in"] == "query"}
    lists = {path[0] for path, _ in op.fields() if path[1:] == ("[]",)}
    for part, more in ENOUGH.get(op.name, {}).items():
        said[part] = {**(said.get(part) or {}), **more}
    needed = {name: made[kind] for name, kind in ids_in(op).items() if name in _required(op) | set(ALSO.get(op.name, ()))}
    for name, number in {**needed, **ids}.items():
        part = "params" if name in query else "json" if op.is_json else "data"
        said[part] = {**(said.get(part) or {}), name: [number] if name in lists else number}
    return said


def _required(op) -> set[str]:
    return set(op.query()) | set(op.body().get("json") or ()) | set(op.body().get("data") or ())


PERSON = {"email": "pat@example.com"}
APPLICATION = {"save_as_draft": True}
SEASON = {"starts_at": "2041-06-01T00:00", "ends_at": "2041-07-01T00:00", "sales_open_at": "2041-01-01T00:00"}

# What else these need before they look for the record.
ENOUGH = {
    "GET /api/calendar/public/ics": {"params": {"kind": "meeting"}},
    "POST /api/agendas": {"json": {"body": "City Council"}},
    "POST /api/agendas/next-meeting": {"json": {"body": "City Council"}},
    "POST /api/agendas/{agenda_id}/items/{item_id}/adopt-to-code": {"json": {"ordinance_number": "12", "section_number": "12.01"}},
    "POST /api/calendar/reservations/public": {"json": {"requester_email": PERSON["email"]}},
    "POST /api/calendar/spots/orders": {"json": {**PERSON, "application_received": True, "payment_ref": "100"}},
    "POST /api/calendar/spots/periods": {"json": SEASON},
    "POST /api/calendar/spots/public/orders": {"json": PERSON},
    "POST /api/codification/sections/bulk-action": {"json": {"action": "move_chapter"}},
    "POST /api/payments/checkout": {"json": {"item_type": "permit"}},
    "POST /api/pdf/audit/remediate": {"json": {"source_type": "agenda_document"}},
    "POST /api/pdf/public/remediation-requests": {"json": {"source_type": "agenda_document", "requester_email": PERSON["email"]}},
    "POST /api/permits": {"json": APPLICATION},
    "PUT /api/calendar/spots/periods/{period_id}": {"json": SEASON},
}

# Other ids that these need, though their schema does not say so.
ALSO = {
    "POST /api/codification/sections/bulk-action": {"target_chapter_id"},
}

# Records that anyone who may send the request can choose, and why.
ANYONE_MAY_NAME = {
    "contractor_licenses": "applicants choose from the list of registered contractors",
    "other_agenda": "council members choose the meeting for a proposal",
    "reservable_facilities": "the city offers all of them to everyone",
    "spot_periods": "one that is not public answers only that nothing is on sale now",
    "permit_types": "applicants choose what to apply for",
    "permit_uses": "applicants choose what to apply for",
}

# The answer is the same whatever record these name, and why that is right.
SAME_ANSWER = {
    "PUT /api/calendar/spots/periods/{period_id} renewals_from_id": "the one season made here is the one that is changed, and it cannot follow itself",
    "POST /api/pdf/public/remediation-requests source_id": "it is kept with the request for staff, and nothing of the record is looked up or shown",
}
