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

from dataclasses import dataclass, field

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
        "contact": ("city_directory_entries", "/api/directory/contacts", "name notes"),
        "question and answer": ("city_faqs", "/api/directory/faqs", "answer question"),
        "community resource": ("city_community_resources", "/api/directory/resources", "name description"),
        "board member": ("city_board_members", "/api/directory/boards", "member_name notes"),
        "location": ("city_locations", "/api/directory/locations", "name description amenities"),
        "notice": ("city_notices", "/api/notices", "title summary body"),
        "form": ("city_forms", "/api/forms", "title description"),
        "blog category": ("blog_categories", "/api/blog/categories", "name description header_text"),
        "blog post": ("blog_posts", "/api/blog/posts", "title lead_in body"),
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
            ("html_content",), "PUT", {"title": "Plan"}),
        "request for a readable file": Editor("pdf_remediation_requests", "/api/pdf/remediation-requests", "/api/pdf/remediation-requests/{id}", ("resolution_note",), also={"status": "in_progress"}),
    }


def _meetings() -> dict[str, Editor]:
    url = "/api/agendas"
    item = ("title", "description", "presenter", "recommended_motion", "fiscal_impact", "minutes_action", "minutes_motion_by", "minutes_notes", "minutes_roll_call")
    return {
        "meeting and minutes": Editor("agendas", f"{url}/{{id}}", f"{url}/{{id}}", ("title", "minutes_attendance", "minutes_notes", "media_transcript")),
        "agenda item": Editor("agenda_items", f"{url}/{{agendas}}", f"{url}/{{agendas}}/items/{{id}}", item),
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
        "permit": Editor("permits", f"{url}/{{id}}", f"{url}/{{id}}", ("review_notes", "project_description", "owner_name", "property_address")),
        "permit application": Editor("permits", f"{url}/{{id}}", f"{url}/{{id}}/draft", ("project_description", "owner_name")),
        "review step": Editor("permit_workflow_steps", permit, f"{permit}/workflow/{{id}}", ("notes",)),
        "inspection": Editor("permit_inspections", permit, f"{permit}/inspections/{{id}}", ("notes",)),
        "fee": Editor("permit_fee_entries", permit, f"{permit}/fees/{{id}}", ("description",)),
        "parcel": Editor("permit_parcels", f"{url}/parcels", f"{url}/parcels/{{id}}", ("owner_name", "notes")),
        "contractor": Editor("contractor_licenses", f"{url}/contractors", f"{url}/contractors/{{id}}", ("business_name", "address")),
        "compliance program": Editor("recurring_compliance_programs", f"{url}/compliance-programs", f"{url}/compliance-programs/{{id}}", ("owner_name", "notes")),
        "permit type": Editor("permit_types", f"{url}/admin/catalog", f"{url}/admin/types/{{id}}", ("name", "description")),
        "permit item": Editor("permit_uses", f"{url}/admin/catalog", f"{url}/admin/uses/{{id}}", ("name",)),
        "permit portal": Editor("permit_portal_settings", f"{url}/admin/catalog", f"{url}/admin/settings", ("general_instructions", "required_documents_note"), "PUT"),
    }


def _records() -> dict[str, Editor]:
    case = ("investigation_report", "internal_notes", "final_resolution")
    return {
        "complaint": Editor("complaints", "/api/complaints/{id}", "/api/complaints/{id}", case),
        "work order": Editor("public_works_orders", "/api/complaints/work-orders", "/api/complaints/work-orders/{id}", ("completion_notes",)),
        "asset": Editor("municipal_assets", "/api/complaints/assets", "/api/complaints/assets/{id}", ("name", "notes")),
        "complaint settings": Editor("complaint_settings", "/api/complaints/settings", "/api/complaints/settings", ("hearing_instructions", "ordinance_presets"), "PUT"),
        "records request": Editor("public_records_requests", "/api/records/requests", "/api/records/requests/{id}", ("response_notes",)),
        "record": Editor("repository_documents", "/api/records", "/api/records/{id}", ("title", "notes", "tags")),
        "event": Editor("calendar_events", "/api/calendar/events", "/api/calendar/events/{id}", ("title", "description")),
        "facility": Editor("reservable_facilities", "/api/calendar/facilities", "/api/calendar/facilities/{id}", ("name", "description", "rules")),
        "reservation": Editor("facility_reservations", "/api/calendar/reservations", "/api/calendar/reservations/{id}", ("staff_notes",)),
        "program": Editor("recreation_programs", "/api/calendar/programs", "/api/calendar/programs/{id}", ("title", "description")),
        "season": Editor("spot_periods", "/api/calendar/spots/periods", "/api/calendar/spots/periods/{id}", ("name", "waiver_text", "pay_later_instructions"), "PUT", {
            "name": "Season", "sales_open_at": "2020-01-01T00:00", "starts_at": "2040-05-31T19:00", "ends_at": "2040-06-30T19:00", "price_cents": 500, "map_ids": ["spot_maps"]}),
        "utility account": Editor("utility_accounts", "/api/utilities/accounts", "/api/utilities/accounts/{id}", ("notes",)),
        "utility settings": Editor("utility_billing_settings", "/api/utilities/settings", "/api/utilities/settings", ("promo_notice",), "PUT"),
    }


EDITORS = _website() | _meetings() | _permits() | _records()

# A text that is a list: what each person makes of it.
LISTS = {
    "minutes_roll_call": ([{"member": "Lee", "vote": "aye"}], [{"member": "Patel", "vote": "nay"}]),
    "ordinance_presets": (["Noise"], ["Parking", "Weeds"]),
}


def said(answer, record_id, name: str, key: str = "id") -> dict:
    """The record in an answer of the server, however deep: the one known by this, or the first that has the text."""
    waiting = [answer]
    while waiting:
        at = waiting.pop(0)
        if isinstance(at, dict) and name in at and (record_id is None or at.get(key) == record_id):
            return at
        waiting += at.values() if isinstance(at, dict) else at if isinstance(at, list) else []
    raise LookupError(f"no {name} of {record_id} in {str(answer)[:400]}")


def opened(record: dict) -> dict[str, str]:
    """The header that a form sends which was opened with this record. The same as in `web/src/core/openedText.ts`."""
    from urllib.parse import quote

    from app.two_editors import HEADER, mark

    marks = {name: mark(value) for name, value in record.items()}
    return {HEADER: ",".join(f"{quote(name)}:{made}" for name, made in marks.items() if made)}
