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

"""Every form that two people can have open at once: where it is read, where it is saved, and the texts it holds."""

import re
import typing
from dataclasses import dataclass, field

from pydantic import BaseModel

THEIRS, MINE = "What the other person wrote", "What this person wrote"


@dataclass(frozen=True)
class Editor:
    """`read` and `save` are addresses, with {id} for the record and the names of `one_of_each()` for others."""

    table: str
    read: str
    save: str
    fields: tuple[str, ...]
    method: str = "PATCH"
    also: dict = field(default_factory=dict)  # what the server wants beside the changed text; a list of tables stands for those records
    key: str = "id"  # what the server knows the record by


def _website() -> dict[str, Editor]:
    listed = {
        "page": ("city_pages", "/api/pages", "title summary body"),
        "quick link": ("city_quick_links", "/api/pages/quick-links", "label description"),
        "fee of the city": ("city_fees", "/api/fees", "name fee note"),
        "contact": ("city_directory_entries", "/api/directory/contacts", "name notes"),
        "question and answer": ("city_faqs", "/api/directory/faqs", "answer question"),
        "community resource": ("city_community_resources", "/api/directory/resources", "name description"),
        "board member": ("city_board_members", "/api/directory/boards", "member_name notes"),
        "location": ("city_locations", "/api/directory/locations", "name description amenities"),
        "notice": ("city_notices", "/api/notices", "title summary body expires_at publish_at"),
        "form": ("city_forms", "/api/forms", "title description"),
        "blog category": ("blog_categories", "/api/blog/categories", "name description header_text"),
        "blog post": ("blog_posts", "/api/blog/posts", "title lead_in body publish_at"),
        "photo album": ("photo_albums", "/api/gallery/albums", "title description"),
        "photo": ("photo_items", "/api/gallery/photos", "title alt_text caption"),
    }
    editors = {name: Editor(table, url, f"{url}/{{id}}", tuple(texts.split())) for name, (table, url, texts) in listed.items()}
    return editors | {
        "form answer": Editor("city_form_submissions", "/api/forms/{city_forms}/submissions", "/api/forms/submissions/{id}", ("staff_notes",)),
        "home page": Editor("site_settings", "/api/branding", "/api/branding/home-text", ("home_heading", "home_intro_body"), "PUT"),
        "city settings": Editor("site_settings", "/api/branding", "/api/branding", ("city_title", "alert_message", "footer_text"), "PUT"),
        "help guide": Editor("core_help_guides", "/api/docs", "/api/docs/{core_help_guides.slug}", ("title", "body"), "PUT", {"title": "Guide", "body": "Text", "audience": "staff"}, "slug"),
        "web version of a file": Editor(
            "accessible_html_companions", "/api/pdf/companions/record/{repository_files}", "/api/pdf/companions/record/{repository_files}",
            ("html_content",), "PUT", {"title": "Plan", "language": "en"}),
        "request for a readable file": Editor("pdf_remediation_requests", "/api/pdf/remediation-requests", "/api/pdf/remediation-requests/{id}", ("resolution_note",), also={"status": "in_progress"}),
        "accessibility settings": Editor("pdf_accessibility_settings", "/api/pdf/settings", "/api/pdf/settings", ("compliance_date", "contact_name"), "PUT", {"publish_policy": "strict"}),
        "deadline": Editor("core_sla_rules", "/api/sla/rules", "/api/sla/rules/{core_sla_rules.rule_key}", ("escalation_email", "target_days"), key="rule_key"),
        "bill": Editor("municipal_bills", "/api/payments/bills", "/api/payments/bills/{id}", ("notes", "amount_due", "due_date")),
        "late fees": Editor("billing_automation_settings", "/api/payments/automation-settings", "/api/payments/automation-settings", ("flat_fee", "grace_days"), "PUT", {
            "auto_late_fees_enabled": False, "grace_days": 10, "flat_fee": "$5.00", "percent_fee": 0, "delinquency_notice_days": 30, "send_emails": False}),
    }


def _meetings() -> dict[str, Editor]:
    url = "/api/agendas"
    item = ("title", "description", "presenter", "recommended_motion", "fiscal_impact", "minutes_action", "minutes_motion_by", "minutes_notes", "minutes_roll_call")
    return {
        "meeting and minutes": Editor("agendas", f"{url}/{{id}}", f"{url}/{{id}}", ("title", "minutes_attendance", "minutes_notes", "media_transcript", "scheduled_publish_at")),
        "agenda item": Editor("agenda_items", f"{url}/{{agendas}}", f"{url}/{{agendas}}/items/{{id}}", item),
        "further motion": Editor("agenda_item_motions", f"{url}/{{agendas}}", f"{url}/{{agendas}}/items/{{agenda_items}}/motions/{{id}}", ("motion", "minutes_action", "minutes_motion_by", "minutes_roll_call")),
        "ordinance": Editor("agenda_ordinances", f"{url}/ordinances?show=all", f"{url}/ordinances/{{id}}", ("title", "summary", "notes", "code_section")),
        "agenda paper": Editor("agenda_documents", f"{url}/{{agendas}}", f"{url}/{{agendas}}/items/{{agenda_items}}/documents/{{id}}", ("title", "alt_text")),
        "backlog item": Editor("backlog_items", f"{url}/backlog", f"{url}/backlog/{{id}}", ("title", "description", "recommended_motion")),
        "council proposal": Editor("council_submissions", f"{url}/council/submissions", f"{url}/council/submissions/{{id}}", ("title", "description", "recommended_motion")),
        "document template": Editor("document_templates", f"{url}/doc-templates", f"{url}/doc-templates/{{id}}", ("name", "description", "body_template")),
        "agenda preferences": Editor("agenda_preferences", f"{url}/preferences", f"{url}/preferences", ("meeting_location", "footer_disclosures"), "PUT"),
        "code chapter": Editor("code_chapters", "/api/codification/admin", "/api/codification/chapters/{id}", ("title",)),
        "code section": Editor("code_sections", "/api/codification/admin", "/api/codification/sections/{id}", ("title", "summary", "body")),
    }


def _permits() -> dict[str, Editor]:
    url = "/api/permits"
    permit = f"{url}/{{permits}}"
    return {
        "permit": Editor("permits", f"{url}/{{id}}", f"{url}/{{id}}", ("review_notes", "project_description", "owner_name", "property_address", "expires_at", "estimated_value")),
        "permit application": Editor("permits", f"{url}/{{id}}", f"{url}/{{id}}/draft", ("project_description", "owner_name")),
        "review step": Editor("permit_workflow_steps", permit, f"{permit}/workflow/{{id}}", ("notes",)),
        "agency approval": Editor("permit_agency_approvals", permit, f"{permit}/agency-approvals/{{id}}", ("agency", "approval_number", "expires_on")),
        "permit condition": Editor("permit_conditions", permit, f"{permit}/conditions/{{id}}", ("description", "document_number")),
        "inspection": Editor("permit_inspections", permit, f"{permit}/inspections/{{id}}", ("notes",)),
        "fee": Editor("permit_fee_entries", permit, f"{permit}/fees/{{id}}", ("description", "amount_cents")),
        "parcel": Editor("permit_parcels", f"{url}/parcels", f"{url}/parcels/{{id}}", ("owner_name", "notes")),
        "contractor": Editor("contractor_licenses", f"{url}/contractors", f"{url}/contractors/{{id}}", ("business_name", "address", "bond_expires_at", "bond_amount")),
        "compliance program": Editor("recurring_compliance_programs", f"{url}/compliance-programs", f"{url}/compliance-programs/{{id}}", ("owner_name", "notes", "next_inspection_date")),
        "permit type": Editor("permit_types", f"{url}/admin/catalog", f"{url}/admin/types/{{id}}", ("name", "description", "base_fee_cents")),
        "permit item": Editor("permit_uses", f"{url}/admin/catalog", f"{url}/admin/uses/{{id}}", ("name", "fee_amount", "fee_formula", "upfront_fee_cents")),
        "permit portal": Editor("permit_portal_settings", f"{url}/admin/catalog", f"{url}/admin/settings", ("general_instructions", "required_documents_note"), "PUT"),
    }


def _records() -> dict[str, Editor]:
    case = ("investigation_report", "internal_notes", "final_resolution", "citation_amount", "reinspection_date")
    return {
        "complaint": Editor("complaints", "/api/complaints/{id}", "/api/complaints/{id}", case),
        "work order": Editor("public_works_orders", "/api/complaints/work-orders", "/api/complaints/work-orders/{id}", ("completion_notes", "estimated_cost")),
        "asset": Editor("municipal_assets", "/api/complaints/assets", "/api/complaints/assets/{id}", ("name", "notes", "installed_date")),
        "complaint settings": Editor("complaint_settings", "/api/complaints/settings", "/api/complaints/settings", ("hearing_instructions",), "PUT"),
        "records request": Editor("public_records_requests", "/api/records/requests", "/api/records/requests/{id}", ("response_notes", "due_date", "fee_estimate")),
        "record": Editor("repository_documents", "/api/records", "/api/records/{id}", ("title", "notes", "tags", "expiration_date")),
        "event": Editor("calendar_events", "/api/calendar/events", "/api/calendar/events/{id}", ("title", "description", "event_date", "start_time")),
        "facility": Editor("reservable_facilities", "/api/calendar/facilities", "/api/calendar/facilities/{id}", ("name", "description", "rules", "agreement", "daily_fee", "deposit_amount")),
        "reservation": Editor("facility_reservations", "/api/calendar/reservations", "/api/calendar/reservations/{id}", ("staff_notes",)),
        "program": Editor("recreation_programs", "/api/calendar/programs", "/api/calendar/programs/{id}", ("title", "description", "registration_deadline", "capacity")),
        "registration for a program": Editor(
            "program_registrations", "/api/calendar/programs/{recreation_programs}/registrations", "/api/calendar/programs/registrations/{id}", ("staff_notes",)),
        "season": Editor("spot_periods", "/api/calendar/spots/periods", "/api/calendar/spots/periods/{id}", ("name", "waiver_text", "pay_later_instructions", "sales_close_at", "price_cents"), "PUT", {
            "name": "Season", "sales_open_at": "2020-01-01T00:00", "starts_at": "2040-05-31T19:00", "ends_at": "2040-06-30T19:00", "price_cents": 500, "household_limit": 0, "map_ids": ["spot_maps"],
            "renewals_until": "", "renewals_most_seasons": 0}),  # these two mean nothing without an earlier season
        "person on a waiting list": Editor("spot_waitlist", "/api/calendar/spots/maps/{spot_maps}/waitlist", "/api/calendar/spots/waitlist/{id}", ("name", "note", "staff_note")),
        "utility account": Editor("utility_accounts", "/api/utilities/accounts", "/api/utilities/accounts/{id}", ("notes",)),
        "spending approval": Editor("spending_approvals", "/api/spending/approvals/{id}", "/api/spending/approvals/{id}", ("purpose", "vendor", "account_code", "code", "ends_on")),
        "utility settings": Editor("utility_billing_settings", "/api/utilities/settings", "/api/utilities/settings", ("promo_notice", "water_min_charge"), "PUT"),
    }


EDITORS = _website() | _meetings() | _permits() | _records()

# Only one person has each of these forms: a contractor for their own registration, and whoever wrote a private note.
OWN_FORMS = {
    "own registration": Editor("contractor_licenses", "/api/permits/contractors/mine", "/api/permits/contractors/mine", ("address", "insurance_carrier")),
    "note on a meeting": Editor("agenda_member_notes", "/api/agendas/{agendas}/my-notes", "/api/agendas/{agendas}/my-note", ("note",), "PUT", key="agenda_id"),
    "note on an item": Editor(
        "agenda_member_notes", "/api/agendas/{agendas}/my-notes", "/api/agendas/{agendas}/items/{agenda_items}/my-note", ("note",), "PUT", key="agenda_item_id"),
}

# What each person makes of a text that is a list, or that must be an address.
LISTS = {
    "escalation_email": ("lee@example.test", "admin@example.test"),
    "minutes_roll_call": ([{"member": "Lee", "vote": "aye"}], [{"member": "Patel", "vote": "nay"}]),
}
_DAYS, _TIMES, _AMOUNTS = ("2040-05-01", "2040-06-01"), ("2040-03-01T15:00:00Z", "2040-04-01T15:00:00Z"), ("$75.00", "$80.00")
LISTS |= dict.fromkeys(("due_date", "expires_at", "expires_on", "bond_expires_at", "next_inspection_date", "expiration_date", "event_date", "registration_deadline", "reinspection_date", "compliance_date", "ends_on"), _DAYS)
LISTS |= dict.fromkeys(("scheduled_publish_at", "publish_at"), _TIMES)
LISTS |= dict.fromkeys(("amount_due", "amount_cents", "bond_amount", "fee_amount", "fee_formula", "estimated_cost", "estimated_value", "fee_estimate", "daily_fee", "deposit_amount", "citation_amount", "flat_fee"), _AMOUNTS)
LISTS |= dict.fromkeys(("base_fee_cents", "upfront_fee_cents", "price_cents"), (7500, 8000))
LISTS |= dict.fromkeys(("target_days", "grace_days", "capacity", "water_min_charge"), (17, 19))
LISTS |= {"installed_date": ("2019-05-01", "2019-06-01"), "start_time": ("17:00", "18:00"), "sales_close_at": ("2040-05-01T15:00", "2040-06-01T15:00")}

# How the question says the first of them, where that is not how it is sent.
SAID = {_DAYS[0]: "1 May 2040", _TIMES[0]: "1 Mar 2040", "2040-05-01T15:00": "1 May 2040, 3:00 PM", "17:00": "5:00 PM", "2019-05-01": "1 May 2019", 7500: "$75.00"}
# A form sends an amount in dollars, and gets it in cents.
_SENT_AS = {"amount_cents": "amount_dollars"}


# What a form holds after a save of its own, where that is not what it sent.
HELD = {"$75.00": 7500}


def sent_as(name: str) -> str:
    return _SENT_AS.get(name, name)


# Every list whose lines are changed one by one: the form, the field, and three lines of it.
_QUESTIONS = [{"key": name.lower(), "label": name, "type": "text"} for name in ("Roof", "Site", "Depth")]
LINES = {
    ("inspection", "checklist"): [{"item": name, "status": "pending", "note": ""} for name in ("Footing", "Año “Ties”", "Anchors")],
    ("permit type", "custom_fields"): _QUESTIONS,
    ("permit item", "custom_fields"): _QUESTIONS,
    ("permit type", "as_built_criteria"): ["Within 10 feet of a setback", "New foundation", "Over 1,000 square feet"],
    ("permit type", "workflow_template"): [{"step_name": name} for name in ("Zoning", "Fire", "Building")],
    ("permit type", "required_fields"): ["property_address", "owner_name", "estimated_value"],
    ("permit item", "extra_documents"): [{"name": name, "required": True} for name in ("Site plan", "Survey", "Photo")],
    ("form", "fields"): _QUESTIONS,
    ("season", "fields"): _QUESTIONS,
    ("blog post", "tags"): ["parks", "water", "roads"],
    ("agenda preferences", "bodies"): ["City Council", "Parks Board", "Planning"],
    ("agenda preferences", "proposal_bodies"): ["City Council", "Parks Committee", "Planning Commission"],
    ("agenda preferences", "sections"): ["Opening", "Consent", "Closing"],
    ("agenda preferences", "categories"): [{"name": name} for name in ("Drafts", "Ready", "In-Progress Agendas")],
    ("complaint settings", "ordinance_presets"): ["Noise", "Weeds", "Parking"],
    ("permit portal", "outside_agencies"): ["DNR", "Watershed", "County"],
    ("utility settings", "fixed_charges"): [{"label": name, "amount": 5} for name in ("Main", "Meter", "Storm")],
    ("city settings", "home_hidden_cards"): ["agendas", "calendar", "records"],
}


# Lists as they can be stored, each with something that is easily written in two ways: a whole amount with decimals,
# a missing name, a part that is not there, letters outside English.
AWKWARD = {
    "as_built_criteria": ["New foundation", "Año “Nuevo” wall"],
    "bodies": ["City Council", "Año “Nuevo” Committee"],
    "proposal_bodies": ["City Council", "Año “Nuevo” Committee"],
    "categories": [{"name": "In-Progress Agendas"}, {"name": "Finalized Agendas", "warn_on_leave": None}],
    "checklist": [{"item": "Footing", "status": "pass"}, {"item": "", "status": "na", "notes": None}],
    "custom_data": {"roof": "Metal", "size": 12.0, "Año": ""},
    "custom_fields": [{"key": "roof", "label": "Roof", "type": "text", "required": False}],
    "extra_documents": [{"name": "Plan of the site", "required": True}],
    "fields": [{"key": "size", "label": "Size", "type": "text", "required": False}],
    "fixed_charges": [{"label": "Water main", "amount": 5.0}, {"label": "Año", "amount": 2.35}],
    "home_hidden_cards": ["agendas"],
    "line_items": [{"label": "Water", "amount": 5.0}],
    "minutes_roll_call": [{"member": "Lee", "vote": "aye"}],
    "ordinance_presets": ["Noise", "Weeds"],
    "outside_rates": {"water_rate_per_unit": 12.0, "sewer_min_charge": 0.0, "water_tiers": [{"label": "", "up_to": 3000.0, "rate": 0.00005}], "fixed_charges": []},
    "outside_agencies": ["DNR", "Año “Nuevo” District"],
    "planning_data": {"zoning_district": "R-1", "decision_days": None, "abutting_owners": [{"name": "Lee", "address": "", "parcel_id": ""}]},
    "required_fields": ["property_address"],
    "review_notes": ["Page 2 has a table."],
    "sections": ["Opening", "Consent"],
    "tags": ["parks", "water, rates"],
    "valuation_brackets": [{"max_valuation": 2000.0, "base_fee": 50.0, "rate_per_unit": 0.0}, {"base_fee": 69.25, "excess_over": 2000.0, "rate_per_unit": 14.0}],
    "water_tiers": [{"label": "First", "up_to": 3000.0, "rate": 4.0}, {"label": "", "rate": 1.5}],
    "workflow_template": [{"step_name": "Zoning", "assigned_to": None}, {"step_name": "Fire", "department": "Fire"}],
}


def saved_by(editor: Editor):
    """The function of the server that this editor saves with. The first that fits is the one that answers."""
    from app.main import app
    from fastapi.routing import iter_route_contexts

    blank = re.compile(r"\{[^}]+\}")
    return next(
        route.endpoint for route in iter_route_contexts(app.routes)
        if editor.method in (getattr(route, "methods", None) or ()) and re.fullmatch(blank.sub("[^/]+", route.path), blank.sub("1", editor.save))
    )


def sent_models(endpoint) -> list[type[BaseModel]]:
    """What the body of a request to it is read with."""
    return [hint for hint in typing.get_type_hints(endpoint).values() if isinstance(hint, type) and issubclass(hint, BaseModel)]


def said(answer, record_id, name: str, key: str = "id") -> dict:
    """The record in an answer of the server, however deep: the one known by this, or the first that has the text."""
    waiting = [answer]
    while waiting:
        at = waiting.pop(0)
        if isinstance(at, dict) and name in at and (record_id is None or at.get(key) == record_id):
            return at
        waiting += at.values() if isinstance(at, dict) else at if isinstance(at, list) else []
    raise LookupError(f"no {name} of {record_id} in {str(answer)[:400]}")


def _from_the_browser(value):
    """The value as a browser holds it after it was sent: there, 5.0 is 5."""
    if isinstance(value, dict):
        return {name: _from_the_browser(part) for name, part in value.items()}
    if isinstance(value, list):
        return [_from_the_browser(part) for part in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def opened(record: dict) -> dict[str, str]:
    """The header that a form sends which was opened with this record. The same as in `web/src/core/openedText.ts`."""
    from urllib.parse import quote

    from app.saving.two_editors import HEADER, _crc, _lines, mark

    parts = {f"{whole}.{name}": part for whole, value in record.items() if isinstance(value, dict) for name, part in value.items()}
    parts |= {f"{name}#{_crc(line)}": part for name, value in (record | parts).items() if isinstance(value, list) for line, part in (_lines(value) or {}).items()}
    marks = {name: mark(_from_the_browser(value)) for name, value in (record | parts).items()}
    return {HEADER: ",".join(f"{quote(name)}:{made}" for name, made in marks.items() if made)}
